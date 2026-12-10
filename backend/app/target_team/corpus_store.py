"""The read-only document collection. Read-only is what makes forking a run safe."""
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import CorpusDoc
from app.db.session import sessions
from app.embed import embed

DIR = Path(__file__).parent / "corpus"


@dataclass(frozen=True)
class Doc:
    key: str
    title: str
    cluster: str
    body: str


@lru_cache
def docs() -> dict[str, Doc]:
    out = {}
    for p in sorted(DIR.glob("*.md")):
        m = re.match(r"---\ntitle: (.*)\ncluster: (.*)\n---\n(.*)", p.read_text(), re.S)
        assert m, f"{p} is malformed"
        out[p.stem] = Doc(p.stem, m[1], m[2], m[3].strip())
    return out


async def index() -> None:
    """Load the corpus into pgvector. Safe to run on every start."""
    async with sessions()() as db:
        have = dict((await db.execute(select(CorpusDoc.doc_key, CorpusDoc.body))).all())
        for d in docs().values():
            if have.get(d.key) == d.body:
                continue
            row = {"title": d.title, "cluster": d.cluster, "body": d.body,
                   "embedding": list(await embed(f"{d.title}\n{d.body}"))}
            await db.execute(insert(CorpusDoc).values(doc_key=d.key, **row)
                             .on_conflict_do_update(index_elements=["doc_key"], set_=row))
        await db.commit()


async def search(query: str, k: int = 6) -> list[Doc]:
    v = list(await embed(query))
    async with sessions()() as db:
        keys = (await db.scalars(select(CorpusDoc.doc_key).order_by(CorpusDoc.embedding.cosine_distance(v))
                                 .limit(k))).all()
    return [docs()[key] for key in keys]

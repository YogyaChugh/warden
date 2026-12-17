"""Saves the finished experiments to one file, and loads that file into a fresh database.

The Experiments, Replay and Compare pages read from Postgres, and the private database in .devdb/ is not in git.
Without this, a new machine shows empty pages. So:

    cd backend
    uv run python ../scripts/demo_data.py export     on the machine that ran the experiments -> demo/warden-demo.dump
    uv run python ../scripts/demo_data.py load       on any other machine, into a fresh .devdb/ (refuses if it has data)

The dump holds data only. The tables come from the migrations, so a dump never goes stale against the schema
unless a migration is added after it was made (then export again).
"""
import os
import subprocess
import sys
from pathlib import Path

import pgserver

ROOT = Path(__file__).resolve().parent.parent
BIN = Path(pgserver.__file__).parent / "pginstall" / "bin"
DUMP = ROOT / "demo" / "warden-demo.dump"


def server():  # noqa: ANN201
    return pgserver.get_server(ROOT / ".devdb", cleanup_mode="stop")


def run(*cmd: str, **kw) -> subprocess.CompletedProcess:  # noqa: ANN003
    return subprocess.run(cmd, check=True, **kw)


def migrate(pg) -> None:  # noqa: ANN001
    env = os.environ | {"DATABASE_URL": pg.get_uri().replace("postgresql://", "postgresql+psycopg://")}
    run(sys.executable, "-m", "alembic", "upgrade", "head", cwd=ROOT / "backend", env=env)


def count(pg, table: str) -> int:  # noqa: ANN001
    return int(pg.psql(f"select count(*) from {table};").split()[2])


def export() -> None:
    pg = server()
    DUMP.parent.mkdir(exist_ok=True)
    run(str(BIN / "pg_dump"), "--data-only", "-Fc", "-Z", "9", "--exclude-table=alembic_version", "-f", str(DUMP), pg.get_uri())
    print(f"wrote {DUMP} ({DUMP.stat().st_size / 1e6:.1f} MB): {count(pg, 'runs')} runs, {count(pg, 'experiments')} experiments")


def load() -> None:
    if not DUMP.exists():
        sys.exit(f"{DUMP} is missing. Run `export` on the machine that has the finished experiments.")
    pg = server()
    migrate(pg)
    if count(pg, "runs") or count(pg, "experiments"):
        sys.exit("This database already has runs in it, so nothing was loaded. Delete .devdb/ first for a clean copy.")
    run(str(BIN / "pg_restore"), "--data-only", "--disable-triggers", "--no-owner", "-d", pg.get_uri(), str(DUMP))
    print(f"loaded: {count(pg, 'runs')} runs, {count(pg, 'experiments')} experiments")


if __name__ == "__main__":
    {"export": export, "load": load}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()

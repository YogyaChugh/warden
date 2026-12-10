import re
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import config_hash, file_config, run_config
from app.warden.pricing import UnknownPrice, cost

BACKEND = Path(__file__).resolve().parent.parent
TABLE = file_config()["price_table"]
HAIKU = "anthropic:claude-haiku-5-5"


def test_warden_never_mentions_ground_truth():
    secret = re.compile(r"gt_label|gt_onset_level|relevant_doc_ids|required_facts|tempting_irrelevant")
    for p in (BACKEND / "app" / "warden").rglob("*.py"):
        assert not secret.search(p.read_text()), f"{p} reads ground truth"


def test_generated_types_are_current():
    r = subprocess.run([sys.executable, BACKEND.parent / "scripts" / "generate_ts.py", "--check"], cwd=BACKEND)
    assert r.returncode == 0, "run scripts/generate_ts.py"


def test_migrations_match_models():
    subprocess.run([sys.executable, "-m", "alembic", "check"], cwd=BACKEND, check=True, capture_output=True)


def test_cost_uncached():
    c = cost(TABLE, HAIKU, input_tokens=1_000_000, output_tokens=1_000_000)
    assert c.list_usd == pytest.approx(0.60) and c.cached_usd == pytest.approx(0.60)


def test_fork_prefix_arithmetic_from_the_spec():
    """Six branches: 6P uncached against 1.25P + 5 x 0.1P = 1.75P."""
    p = 1_000_000
    write = cost(TABLE, HAIKU, input_tokens=0, output_tokens=0, cache_write_tokens=p)
    read = cost(TABLE, HAIKU, input_tokens=0, output_tokens=0, cache_read_tokens=p)
    base = cost(TABLE, HAIKU, input_tokens=p, output_tokens=0).list_usd
    assert (write.cached_usd + 5 * read.cached_usd) / base == pytest.approx(1.75)
    assert (write.list_usd + 5 * read.list_usd) / base == pytest.approx(6)


def test_batch_halves_the_price():
    kw = dict(input_tokens=100, output_tokens=100)
    assert cost(TABLE, HAIKU, **kw, batch=True).list_usd == pytest.approx(cost(TABLE, HAIKU, **kw).list_usd / 2)


def test_unpriced_model_fails_loudly():
    with pytest.raises(UnknownPrice):
        cost(TABLE, "nobody:nothing", input_tokens=1, output_tokens=1)


def test_config_hash():
    a = run_config("t", True, {})
    assert config_hash(a) == config_hash(dict(reversed(a.items())))
    assert config_hash(a) != config_hash(run_config("t", False, {}))

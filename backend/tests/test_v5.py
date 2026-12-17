from types import SimpleNamespace

from app.evals import experiments
from app.target_team.graph import take_injection


def test_injection_is_the_same_for_every_arm_and_runs_out():
    def ctx(seed):
        return SimpleNamespace(inject_left=3, tempting=["a", "b", "c", "d"], inject_seed=seed, injected=0)

    a, b = ctx(1), ctx(1)
    first = [take_injection(a) for _ in range(5)]
    assert first == [take_injection(b) for _ in range(5)]  # nothing about the arm changes what is planted
    assert first[:3] == ["b", "c", "d"] and first[3:] == [None, None]
    assert take_injection(SimpleNamespace(inject_left=0, tempting=["a"], inject_seed=0, injected=0)) is None
    assert take_injection(SimpleNamespace(inject_left=2, tempting=[], inject_seed=0, injected=0)) is None


def test_only_declared_comparisons_get_a_corrected_p(monkeypatch):
    def fake(arm_values):
        return {arm: {f"t{i}": {"goal_completion": g, "wasted_token_share": w, "tokens_total": t}
                      for i, (g, w, t) in enumerate(vals)} for arm, vals in arm_values.items()}

    rows = [(0.8, 0.10, 100), (0.9, 0.12, 110), (0.7, 0.08, 90), (0.8, 0.11, 105), (0.9, 0.13, 120), (0.8, 0.09, 95), (0.7, 0.10, 100), (0.8, 0.12, 108)]
    cut = [(g, w - 0.05, t - 30) for g, w, t in rows]
    capped = [(g - 0.1, w, t - 40) for g, w, t in rows]
    monkeypatch.setattr(experiments, "by_task", lambda _found: fake({"on": cut, "off": rows, "cap_only": capped}))
    got = {(r["arm"], r["metric"]): r for r in experiments.comparisons([], ["off:wasted_token_share", "cap_only:goal_completion"])}
    assert len(got) == 6  # every arm against the three headline measures is still shown
    assert got[("off", "wasted_token_share")]["declared"] and got[("cap_only", "goal_completion")]["declared"]
    assert got[("off", "wasted_token_share")]["p_holm"] is not None and got[("off", "wasted_token_share")]["verdict"] == "separates"
    assert not got[("off", "tokens_total")]["declared"] and got[("off", "tokens_total")]["p_holm"] is None
    assert got[("off", "tokens_total")]["verdict"] == "exploratory"


def test_old_style_declared_list_still_works(monkeypatch):
    rows = [(0.8, 0.1, 100), (0.9, 0.12, 110), (0.7, 0.08, 90)]
    monkeypatch.setattr(experiments, "by_task", lambda _f: {a: {f"t{i}": {"goal_completion": g, "wasted_token_share": w, "tokens_total": t}
                                                               for i, (g, w, t) in enumerate(rows)} for a in ("on", "off")})
    got = experiments.comparisons([], ["goal_completion", "wasted_token_share"])
    assert [r["metric"] for r in got] == ["goal_completion", "wasted_token_share", "tokens_total"]
    assert [r["declared"] for r in got] == [True, True, False]

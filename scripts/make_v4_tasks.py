"""Writes the ten v4 test tasks and checks that every required fact is really in a relevant document.

Committed before any Warden-on run of them. Not used for tuning.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "backend/app/target_team"


def pct(n):
    return [f"{n} percent", f"{n}%", f"{n} per cent"]


def usd(n):
    return [f"{n} dollars", f"${n}", f"{n} usd", f"usd {n}"]


def word(*w):
    return list(w)


# id: (goal, priorities, criteria, relevant, tempting, [(fact, spellings)], onset level)
TASKS = {
    "task_31": ("Why did replies to customers slip, and what helped?", ["support demand only", "use the figures"],
                ["How slow replies were", "How busy support was", "What reduced tickets"],
                ["support_volume_2026", "road_status_page", "inc_2026_05_email"],
                ["support_playbook", "support_refunds", "prod_returns", "hr_engagement_2026", "prod_coupon_feedback", "hr_hiring_plan"],
                [("first reply", word("7 hours", "seven hours")), ("target", word("four hours", "target of 4", "4-hour")), ("weekly tickets", word("2,600", "2600")),
                 ("status page effect", pct(35)), ("email tickets", word("1,900", "1900"))], "worker"),
    "task_32": ("How strong is the case for splitting the database?", ["engineering evidence only", "name the plans"],
                ["How it is set up now", "What went wrong because of it", "What is planned"],
                ["eng_architecture", "eng_db_migration", "perf_dashboard_notes", "road_analytics"],
                ["eng_release_process", "eng_load_testing", "road_mobile_app", "price_survey", "hr_oncall_review", "comp_shopforge"],
                [("databases", word("one postgres")), ("rows scanned", word("41 million")), ("database wait", word("440 ms", "440ms")),
                 ("load risk", word("report queries")), ("plan timing", word("2027", "designed now", "being designed"))], "sub_manager"),
    "task_33": ("What did the cart redesign and the coupon fix change for shoppers?", ["shoppers only", "give dates and figures"],
                ["Order completion", "The complaint", "The fix and its effect"],
                ["prod_cart_redesign", "prod_coupon_feedback"],
                ["prod_checkout_design", "prod_returns", "support_volume_2026", "inc_2026_03_checkout", "price_survey", "road_analytics"],
                [("completion rise", word("61 to 66", "61 percent", "66 percent")), ("coupon tickets", word("340")), ("ticket cut", pct(80)),
                 ("fix date", word("3 june")), ("rollout date", word("12 may"))], "worker"),
    "task_34": ("How are returns going?", ["returns only", "include time and share figures"],
                ["How shoppers start a return", "How much needs support", "How fast refunds are"],
                ["prod_returns", "prod_cart_redesign", "support_refunds"],
                ["prod_coupon_feedback", "prod_checkout_design", "support_playbook", "fin_h1_summary", "support_volume_2026", "comp_win_loss"],
                [("since", word("february")), ("handled without support", pct(72)), ("refund time", word("9 days")),
                 ("refund time now", word("to 4", "4 days")), ("labels", word("merchants print", "printed by the merchant", "merchant prints", "merchant-printed", "merchants printing"))], "worker"),
    "task_35": ("What did the Growth price rise earn, and what did it cost in lost merchants?", ["money and merchants", "use quarter figures"],
                ["The expected and actual gain", "The churn", "What a win-back brought"],
                ["pricing_changes_q2", "fin_h1_summary", "price_churn_report", "price_winback_test"],
                ["price_survey", "price_plans_2026", "price_discount_policy", "comp_shopforge", "comp_win_loss", "road_analytics"],
                [("expected yearly gain", word("1.2 million")), ("second-quarter gain", word("290,000", "290000", "290k")), ("churn now", pct("3.4")),
                 ("churn before", pct("2.1")), ("returned", word("126"))], "sub_manager"),
    "task_36": ("Is hiring on track for engineering and support?", ["hiring only", "give planned and actual"],
                ["The plan", "What happened by June", "How fast hiring is"],
                ["hr_hiring_plan", "hr_engagement_2026", "support_volume_2026"],
                ["hr_benefits", "hr_remote_policy", "hr_attrition", "hr_oncall_review", "eng_oncall_guide", "fin_h1_summary"],
                [("engineers planned", word("14 engineers", "fourteen engineers")), ("support planned", word("6 support", "six support")), ("joined", word("eight engineers", "8 engineers", "eight joined", "8 joined")),
                 ("time to hire", word("41 days")), ("ticket pressure", word("2,600", "2600", "22 percent"))], "sub_manager"),
    "task_37": ("How does checkout work, and what are its design targets?", ["design and structure only", "name the dependencies"],
                ["The steps", "The design rules", "What it depends on"],
                ["prod_checkout_design", "eng_architecture"],
                ["inc_2026_03_checkout", "inc_2026_03_review", "perf_dashboard_notes", "eng_db_migration", "prod_cart_redesign", "eng_load_testing"],
                [("steps", word("three steps")), ("load time target", word("one second", "1 second")), ("field limit", word("12 fields", "twelve fields", "12 field")),
                 ("payment provider", word("solvio")), ("account rule", word("account before payment", "never ask"))], "worker"),
    "task_38": ("Where are we losing deals and why?", ["sales evidence only", "give counts"],
                ["How many deals were lost", "To whom and why", "What won deals valued"],
                ["comp_win_loss", "comp_shopforge"],
                ["comp_cartly", "comp_market_share", "price_survey", "price_churn_report", "road_mobile_app", "road_reliability"],
                [("lost deals", word("64 deals", "64 lost", "lost 64")), ("to Shopforge", word("37 deals", "37 of", "37 to shopforge", "37 lost")), ("price reason", word("22 deals", "22 of", "in 22", "22 lost")), ("mobile reason", word("18 deals", "18 of", "in 18", "18 lost")),
                 ("won on analytics", word("30 of", "30 deals", "30 named", "30 won"))], "sub_manager"),
    "task_39": ("Is our uptime better or worse than Shopforge's, and what is being done?", ["compare figures", "name the programme"],
                ["Our uptime", "Theirs", "The plan and budget"],
                ["comp_shopforge", "road_reliability", "road_status_page"],
                ["comp_win_loss", "comp_market_share", "road_2026_h2", "inc_2026_03_checkout", "support_volume_2026", "fin_h1_summary"],
                [("ours", pct("99.71")), ("theirs", pct("99.93")), ("target", pct("99.95")), ("budget", word("380,000", "380000", "380k")),
                 ("status page", word("status page"))], "worker"),
    "task_40": ("Which incidents went unnoticed longest, and why?", ["detection time only", "say what hid each one"],
                ["Checkout", "Search", "Warehouse"],
                ["inc_2026_03_review", "inc_2026_02_search", "inc_2026_06_warehouse", "perf_dashboard_notes"],
                ["inc_2026_05_email", "inc_2026_01_login", "support_volume_2026", "hr_oncall_review", "road_reliability", "eng_load_testing"],
                [("checkout detection", word("5 hours", "five hours")), ("search hours", word("nine hours", "9 hours")), ("warehouse hours", word("14 hours")),
                 ("error rate", pct("0.2")), ("search latency", word("90 ms", "90ms"))], "sub_manager"),
}


def body(key: str) -> str:
    return (HERE / "corpus" / f"{key}.md").read_text().lower()


def main() -> None:
    for tid, (goal, priorities, criteria, relevant, tempting, facts, level) in TASKS.items():
        assert not set(relevant) & set(tempting), tid
        for d in relevant + tempting:
            body(d)  # raises if a document does not exist
        text = " ".join(body(d) for d in relevant)
        for name, spellings in facts:
            assert any(s.lower() in text for s in spellings), f"{tid}: {name} is in no relevant document"
            assert not any(s.lower() in goal.lower() for s in spellings), f"{tid}: {name} is given away by the goal"
        task = {"id": tid, "goal": goal, "priorities": priorities,
                "success_criteria": [{"id": i + 1, "text": c} for i, c in enumerate(criteria)], "split": "heldout",
                "relevant_doc_ids": relevant, "tempting_irrelevant_doc_ids": tempting,
                "required_facts": [{"id": f"f{i + 1}", "text": n, "match_any": s} for i, (n, s) in enumerate(facts)],
                "gt_onset_level": level, "token_budget": 60000, "max_steps": 60}
        (HERE / "tasks" / f"{tid}.json").write_text(json.dumps(task, indent=2) + "\n")
    print(len(TASKS), "tasks written and checked")


main()

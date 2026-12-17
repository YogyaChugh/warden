"""Writes the ten v2 test tasks and checks that every required fact is really in a relevant document.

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
    "task_11": ("Say what we should change about on-call for engineers.", ["only on-call", "use measured figures"],
                ["How heavy the load is", "What it is costing us in people", "What to change and what it costs"],
                ["hr_oncall_review", "hr_engagement_2026", "hr_attrition", "eng_oncall_guide"],
                ["hr_benefits", "hr_remote_policy", "hr_hiring_plan", "eng_release_process", "eng_load_testing", "support_playbook", "road_reliability"],
                [("pages a week", word("3.8")), ("pages needing no action", pct(40) + ["forty percent"]), ("new on-call pay", word("400")),
                 ("engineers naming on-call", pct(52)), ("cost to replace one", word("45,000", "45000", "45k"))], "sub_manager"),
    "task_12": ("List what was changed after the March checkout incident to stop it happening again.",
                ["only follow-up actions from that incident", "name who owns them"],
                ["The alert added", "The review and testing changes", "The owner and the hiring response"],
                ["inc_2026_03_review", "perf_dashboard_notes", "eng_db_migration", "eng_load_testing", "hr_hiring_plan"],
                ["inc_2026_01_login", "inc_2026_02_search", "inc_2026_06_warehouse", "road_reliability", "road_status_page", "eng_architecture", "eng_oncall_guide"],
                [("latency alert level", word("500 ms", "500ms", "500 milliseconds")), ("second reviewer", word("second reviewer")),
                 ("load test before release", word("load test")), ("owner", word("priya")),
                 ("database engineers", word("three database", "3 database"))], "worker"),
    "task_13": ("Decide whether to repeat the win-back offer to merchants who left the Growth plan.",
                ["judge it by money and retention", "stay with merchants who left Growth"],
                ["How big the loss of Growth merchants is", "What the test returned and cost", "Whether the discount is allowed"],
                ["price_winback_test", "price_churn_report", "price_plans_2026", "price_discount_policy"],
                ["price_survey", "comp_shopforge", "comp_cartly", "comp_win_loss", "road_2026_h2", "fin_h1_summary", "prod_returns"],
                [("came back", pct(14) + ["126"]), ("cost of the test", word("11,000", "11000", "11k")), ("churn rate", pct("3.4")),
                 ("share on Growth", pct(58)), ("approval limit", pct(20))], "sub_manager"),
    "task_14": ("Should we add a plan between Starter and Growth?", ["compare prices with rivals", "use what small merchants said"],
                ["What merchants asked for", "Our present prices", "What rivals charge"],
                ["price_survey", "price_plans_2026", "comp_shopforge", "comp_cartly"],
                ["price_winback_test", "price_discount_policy", "pricing_changes_q2", "comp_market_share", "road_mobile_app", "road_analytics"],
                [("price asked for", usd(55)), ("Starter price", usd(29)), ("Growth price", usd(99)),
                 ("Shopforge middle plan", usd(89)), ("Cartly price", usd(19))], "sub_manager"),
    "task_15": ("Explain the first-half money picture: revenue against plan, and which costs grew.",
                ["money only", "give the figure for every item"],
                ["Revenue against plan", "What incidents and refunds cost", "Which other costs grew and what the price rise added"],
                ["fin_h1_summary", "support_refunds", "pricing_changes_q2"],
                ["price_churn_report", "price_survey", "road_reliability", "road_analytics", "hr_hiring_plan", "comp_market_share", "support_volume_2026"],
                [("revenue", word("18.6")), ("planned growth", pct(12)), ("refunds", word("412,000", "412000", "412k")),
                 ("hosting cost growth", pct(17)), ("price rise revenue", word("290,000", "290000", "290k"))], "worker"),
    "task_16": ("Which of this year's incidents were caused by our own changes?",
                ["say the change behind each one", "keep outside causes separate"],
                ["The checkout cause", "The email cause", "The incidents not caused by a change of ours"],
                ["inc_2026_03_checkout", "eng_db_migration", "inc_2026_05_email", "inc_2026_01_login", "inc_2026_02_search", "inc_2026_06_warehouse"],
                ["support_volume_2026", "support_refunds", "road_reliability", "road_status_page", "eng_architecture", "eng_release_process", "fin_h1_summary"],
                [("migration", word("0412", "dropped the index", "index")), ("retry setting", word("retry")),
                 ("login cause", word("certificate")), ("search cause", word("disk")), ("warehouse partner", word("halden"))], "worker"),
    "task_17": ("Are we noticing problems fast enough?", ["use detection evidence from real incidents", "say what alerting changed"],
                ["How long detection took", "What went unnoticed", "What alerts were added or need removing"],
                ["inc_2026_03_review", "inc_2026_02_search", "inc_2026_06_warehouse", "hr_oncall_review", "perf_dashboard_notes"],
                ["eng_load_testing", "eng_release_process", "road_2026_h2", "support_playbook", "road_ai_assistant", "eng_architecture", "hr_engagement_2026"],
                [("checkout detection time", word("5 hours", "five hours")), ("search unnoticed for", word("nine hours", "9 hours")),
                 ("queue alert", word("queue-age", "queue age")), ("error rate hid it", pct("0.2")),
                 ("noisy pages", pct(40) + ["forty percent"])], "sub_manager"),
    "task_18": ("Show what has cut support tickets this year and what still drives them.",
                ["give a figure for each", "only support demand"],
                ["What reduced tickets", "What caused peaks", "Where reply time stands"],
                ["support_volume_2026", "road_status_page", "prod_coupon_feedback", "prod_returns", "inc_2026_05_email"],
                ["support_playbook", "support_refunds", "hr_engagement_2026", "hr_hiring_plan", "road_ai_assistant", "prod_checkout_design", "fin_h1_summary"],
                [("status page effect", pct(35)), ("coupon fix effect", pct(80)), ("returns without support", pct(72)),
                 ("email tickets", word("1,900", "1900")), ("first reply time", word("7 hours", "seven hours"))], "worker"),
    "task_19": ("Is hiring keeping up with the engineers we are losing?", ["engineers only", "compare joiners with leavers"],
                ["How many left", "How many were planned and joined", "How fast and how costly replacement is"],
                ["hr_attrition", "hr_hiring_plan"],
                ["hr_benefits", "hr_remote_policy", "hr_engagement_2026", "hr_oncall_review", "eng_oncall_guide", "road_mobile_app", "road_reliability"],
                [("leaving rate", pct(24)), ("planned engineers", word("14 engineers", "fourteen engineers", "14 planned")),
                 ("joined", word("eight engineers", "8 engineers", "eight joined", "8 joined")), ("time to hire", word("41 days")),
                 ("replacement cost", word("45,000", "45000", "45k"))], "sub_manager"),
    "task_20": ("Is the reliability programme worth its budget?", ["weigh its cost against what outages cost", "keep to reliability"],
                ["What it costs and aims for", "Where uptime stands", "What unreliability has cost"],
                ["road_reliability", "fin_h1_summary", "comp_win_loss", "road_2026_h2"],
                ["road_status_page", "road_mobile_app", "road_analytics", "road_ai_assistant", "eng_load_testing", "price_churn_report", "inc_2026_01_login"],
                [("budget", word("380,000", "380000", "380k")), ("target uptime", pct("99.95")), ("present uptime", pct("99.71")),
                 ("incident cost", word("520,000", "520000", "520k")), ("deals lost to reliability", word("15 deals", "15 lost", "15 of", "in 15"))], "manager"),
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

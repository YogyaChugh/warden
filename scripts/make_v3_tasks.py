"""Writes the ten v3 test tasks and checks that every required fact is really in a relevant document.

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
    "task_21": ("Tell the story of the March checkout incident from first symptom to fix.", ["use dates and measured figures", "only this incident"],
                ["What users saw and when it began", "The cause", "How long it took to find and fix"],
                ["inc_2026_03_checkout", "eng_db_migration", "inc_2026_03_review", "perf_dashboard_notes"],
                ["inc_2026_01_login", "inc_2026_02_search", "eng_release_process", "eng_load_testing", "road_reliability", "support_volume_2026"],
                [("start date", word("4 march")), ("slowdown", word("780 ms", "780ms")), ("scan size", word("41 million")),
                 ("index rebuild time", word("52 minutes")), ("detection time", word("5 hours", "five hours"))], "worker"),
    "task_22": ("Explain the May email incident: what happened, who was hit and what was changed.", ["give figures", "only this incident"],
                ["The cause", "How many were affected", "What was changed"],
                ["inc_2026_05_email", "support_volume_2026", "hr_engagement_2026"],
                ["inc_2026_06_warehouse", "inc_2026_02_search", "support_playbook", "support_refunds", "prod_coupon_feedback", "road_status_page"],
                [("customers hit", word("48,000", "48000")), ("tickets in a day", word("1,900", "1900")), ("old and new retry setting", word("four times", "from one to four", "1 to 4")),
                 ("fix", word("deduplication", "dedupe", "key for every message", "stores a key"))], "sub_manager"),
    "task_23": ("Compare our plan prices and discount rules with rivals.", ["prices in dollars", "include what sales may offer"],
                ["Our plan prices", "What rivals charge", "What discounts sales may give"],
                ["price_plans_2026", "price_discount_policy", "comp_shopforge", "comp_cartly"],
                ["price_churn_report", "price_survey", "price_winback_test", "comp_win_loss", "comp_market_share", "pricing_changes_q2"],
                [("Growth", usd(99)), ("Shopforge middle plan", usd(89)), ("Cartly", usd(19)), ("no-approval discount", pct(10)),
                 ("Scale", usd(349))], "sub_manager"),
    "task_24": ("Describe how merchants reacted to the Growth price rise.", ["merchants only", "use the survey and churn figures"],
                ["Who left", "What merchants said", "Whether offers brought them back"],
                ["price_churn_report", "price_survey", "price_winback_test", "pricing_changes_q2"],
                ["fin_h1_summary", "comp_shopforge", "comp_win_loss", "price_plans_2026", "price_discount_policy", "road_analytics"],
                [("second-quarter churn", pct("3.4")), ("left from Growth", pct(58)), ("value rating after", pct(44)),
                 ("win-back return rate", pct(14)), ("old price", word("79 dollar", "$79", "79 to 99", "from 79"))], "worker"),
    "task_25": ("What risk does Analytics 2.0 put on the database, and what is planned about it?", ["database risk only", "name the plans"],
                ["The risk", "How the database is set up", "What is planned"],
                ["road_analytics", "eng_architecture", "road_2026_h2", "eng_db_migration"],
                ["price_survey", "comp_win_loss", "road_mobile_app", "road_ai_assistant", "inc_2026_02_search", "support_volume_2026"],
                [("risk", word("report queries")), ("how many databases", word("one postgres")), ("read replicas", word("two read replicas", "2 read replicas")),
                 ("release date", word("14 october")), ("database split timing", word("2027", "designed now", "being designed"))], "sub_manager"),
    "task_26": ("How do releases work, and what stops a bad one reaching customers?", ["releases only", "give the numbers"],
                ["How often and who approves", "What tests apply", "How fast a bad one is undone"],
                ["eng_release_process", "eng_load_testing"],
                ["eng_architecture", "eng_db_migration", "eng_oncall_guide", "road_reliability", "inc_2026_03_checkout", "hr_oncall_review"],
                [("releases in a year", word("47")), ("rollbacks", word("five rollbacks", "5 rollbacks", "five")), ("rollback time", word("6 minutes", "six minutes")),
                 ("latency limit", word("400 ms", "400ms")), ("test length", word("45 minutes"))], "worker"),
    "task_27": ("How many orders did each incident affect?", ["orders and carts, not money", "cover every incident that touched orders"],
                ["Checkout", "Search", "Warehouse and email"],
                ["inc_2026_03_review", "inc_2026_02_search", "inc_2026_06_warehouse", "inc_2026_05_email"],
                ["support_refunds", "fin_h1_summary", "support_volume_2026", "road_reliability", "inc_2026_01_login", "road_status_page"],
                [("abandoned carts", word("2,300", "2300")), ("cancelled orders", word("600")), ("late orders", word("3,150", "3150")),
                 ("customers with duplicate emails", word("48,000", "48000"))], "sub_manager"),
    "task_28": ("Summarise how support deals with refunds and incidents.", ["rules and figures", "support only"],
                ["Refund rules", "What to do in an incident", "What refunds cost"],
                ["support_playbook", "support_refunds"],
                ["support_volume_2026", "prod_returns", "prod_coupon_feedback", "inc_2026_05_email", "road_status_page", "hr_engagement_2026"],
                [("no-approval refund limit", usd(50)), ("incident text", word("status page")), ("payment problems", word("checkout team")),
                 ("goodwill credits", word("22,000", "22000")), ("total refunds", word("412,000", "412000"))], "worker"),
    "task_29": ("What do we offer staff in time off, pay extras and equipment?", ["benefits and policy only", "include the amounts"],
                ["Time off and leave", "Pension and learning", "Remote and equipment rules"],
                ["hr_benefits", "hr_remote_policy"],
                ["hr_attrition", "hr_engagement_2026", "hr_hiring_plan", "hr_oncall_review", "eng_oncall_guide", "fin_h1_summary"],
                [("holiday", word("27 days")), ("pension", pct(6)), ("parental leave", word("20 weeks")), ("learning budget", word("1,000", "1000")),
                 ("home office payment", usd(600))], "worker"),
    "task_30": ("What does the second-half roadmap promise, and what did it push back?", ["dates and reasons", "roadmap only"],
                ["The themes and order", "What ships and when", "What moved and why"],
                ["road_2026_h2", "road_analytics", "road_mobile_app", "road_reliability"],
                ["road_ai_assistant", "road_status_page", "comp_shopforge", "comp_win_loss", "price_survey", "eng_architecture"],
                [("first priority", word("reliability comes first", "reliability first")), ("Analytics release", word("14 october", "october")),
                 ("mobile app moved to", word("2027")), ("engineers moved", word("four engineers", "4 engineers")), ("uptime goal", pct("99.95"))], "manager"),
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

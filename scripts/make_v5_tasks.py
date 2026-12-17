"""Writes the ten v5 stress-test tasks (41 to 50) and checks that every required fact is really in a relevant document.

New goals, new fact sets, none of tasks 1 to 40 reused. Committed before any run of them. Not used for tuning.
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
    "task_41": ("How heavy is the on-call burden on engineers, and what is being proposed?", ["engineering staff only", "use the figures"],
                ["How often engineers are paged", "Why it matters for staff", "What is proposed"],
                ["hr_oncall_review", "hr_attrition"],
                ["eng_release_process", "price_plans_2026", "fin_h1_summary", "hr_benefits", "comp_cartly", "road_ai_assistant"],
                [("pages per week", word("3.8")), ("pages needing no action", ["forty percent", "40 percent", "40%"]), ("proposed pay", word("400 dollars", "$400")),
                 ("decision month", word("october")), ("leavers citing it", word("six cases", "in six", "six of", "6 of"))], "worker"),
    "task_42": ("How much did refunds grow, and which incidents drove them?", ["money only", "name the incidents"],
                ["The size of the rise", "What the search fault cost", "What the warehouse fault cost"],
                ["support_refunds", "inc_2026_02_search", "inc_2026_06_warehouse"],
                ["price_discount_policy", "comp_cartly", "hr_benefits", "road_ai_assistant", "eng_release_process", "hr_remote_policy"],
                [("refunds now", word("412,000", "412000", "412k")), ("refunds before", word("260,000", "260000", "260k")), ("search share", word("38,000", "38000", "38k")),
                 ("warehouse share", word("71,000", "71000", "71k")), ("partner", word("halden"))], "sub_manager"),
    "task_43": ("What do merchants think of our pricing, and what do they ask for?", ["merchant voice", "give before and after"],
                ["How many were asked", "How value ratings moved", "What they want added"],
                ["price_survey", "price_plans_2026"],
                ["eng_architecture", "hr_attrition", "inc_2026_01_login", "road_mobile_app", "eng_load_testing", "support_playbook"],
                [("merchants surveyed", word("412")), ("value before", pct(63)), ("value after", pct(44)),
                 ("requested price point", word("55 dollars", "$55")), ("growth price", word("99 dollars", "$99"))], "worker"),
    "task_44": ("What does a release look like here, and how safe is it?", ["process only", "give counts"],
                ["When and how releases go out", "How often they fail", "How fast a mistake can be undone"],
                ["eng_release_process", "eng_load_testing"],
                ["price_discount_policy", "comp_cartly", "hr_benefits", "road_ai_assistant", "support_refunds", "price_winback_test"],
                [("release day", word("tuesday")), ("approvals", word("two approvals")), ("rollback time", word("6 minutes", "six minutes")),
                 ("releases in a year", word("47")), ("rollbacks", word("five rollbacks", "5 rollbacks"))], "sub_manager"),
    "task_45": ("How are the rival shops doing in the market?", ["market view only", "name the rivals"],
                ["The small rival", "The mid-sized rival", "What analysts say"],
                ["comp_cartly", "comp_market_share"],
                ["hr_hiring_plan", "eng_db_migration", "inc_2026_05_email", "support_playbook", "fin_h1_summary", "prod_returns"],
                [("small rival price", word("19 dollars", "$19")), ("small rival fee", pct("2.9")), ("small rival growth", pct(40)),
                 ("mid rival share", pct(18)), ("mid rival fall", word("one point", "1 point"))], "worker"),
    "task_46": ("How did the login and the email incidents start, and what was changed?", ["causes and fixes only", "give durations or counts"],
                ["The login fault", "The email fault", "The fixes"],
                ["inc_2026_01_login", "inc_2026_05_email"],
                ["hr_benefits", "price_plans_2026", "road_analytics", "comp_shopforge", "prod_cart_redesign", "hr_remote_policy"],
                [("login outage length", word("70 minutes")), ("login share failing", word("a third", "one third", "third of")), ("renewal lead", word("30 days")),
                 ("customers emailed", word("48,000", "48000")), ("repeat count", word("four times"))], "sub_manager"),
    "task_47": ("What can sales staff offer on price, and what are the limits?", ["policy only", "give the numbers"],
                ["Who may approve what", "How long a discount lasts", "What it cannot be combined with"],
                ["price_discount_policy", "price_plans_2026"],
                ["hr_attrition", "inc_2026_06_warehouse", "road_reliability", "eng_release_process", "support_volume_2026", "comp_win_loss"],
                [("no approval needed", pct(10)), ("manager approval", pct(20)), ("duration", word("12 months", "twelve months")),
                 ("average given", pct(7)), ("billing rule", word("yearly billing"))], "worker"),
    "task_48": ("Is the AI shopping assistant worth pursuing?", ["trial evidence only", "state what is still unknown"],
                ["How well it answered", "What it did for sales", "What it costs and what comes next"],
                ["road_ai_assistant", "road_mobile_app"],
                ["hr_attrition", "inc_2026_02_search", "price_survey", "eng_db_migration", "support_refunds", "comp_win_loss"],
                [("answered unaided", pct(64)), ("sales effect", pct(2)), ("cost per chat", word("3 cents", "three cents")),
                 ("stores", word("five stores", "5 stores")), ("next test", word("november"))], "sub_manager"),
    "task_49": ("How much does analytics matter, and when does the new version arrive?", ["product evidence", "name the risk"],
                ["Who is testing it", "When it ships", "Why customers care"],
                ["road_analytics", "comp_win_loss"],
                ["hr_hiring_plan", "inc_2026_06_warehouse", "support_refunds", "price_discount_policy", "eng_release_process", "hr_benefits"],
                [("early testers", word("60 merchants")), ("usage", word("4 days", "four days")), ("release date", word("14 october")),
                 ("risk", word("report queries")), ("deals won on it", word("30 of", "30 deals", "30 named"))], "worker"),
    "task_50": ("Should we build a mobile app?", ["evidence for and against", "give effort and demand"],
                ["Merchant demand", "Cost and timing", "What rivals and lost deals show"],
                ["road_mobile_app", "comp_win_loss", "comp_shopforge"],
                ["hr_benefits", "price_discount_policy", "support_refunds", "inc_2026_01_login", "eng_oncall_guide", "fin_h1_summary"],
                [("daily phone use", pct(71)), ("engineers needed", word("five engineers", "5 engineers")), ("months", word("seven months", "7 months")),
                 ("deals lost over it", word("18 deals", "in 18", "18 lost", "18 of")), ("new date", word("2027"))], "sub_manager"),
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

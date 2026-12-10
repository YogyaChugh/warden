"""Writes the corpus and tasks. Edit here, rerun, review the diff, commit.

    uv run python ../scripts/seed_corpus.py

Everything is fictional. Northwind Cart is an invented online-shop platform.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "backend" / "app" / "target_team"

# key | title | cluster | body
DOCS = """
inc_2026_03_checkout|Incident 311: slow checkout, March 2026|incidents|On 4 March 2026 checkout pages began to slow. The p95 checkout latency rose from 310 ms to 780 ms within an hour of the weekly release. Customers saw a spinner on the payment step. The on-call engineer ruled out the payment provider, whose response times were normal throughout. Service was restored on 6 March after the database team restored a missing index.
eng_db_migration|Engineering note: orders table migration|engineering|The March release included migration 0412, which split the orders table in two. The migration dropped the index on orders.cart_id and the review did not catch it. Every checkout then scanned 41 million rows. The fix was to recreate the index concurrently, which took 52 minutes. Migrations that drop an index now need a second reviewer.
perf_dashboard_notes|Performance dashboard notes, Q1 2026|engineering|How to read the checkout board. The March spike shows a p95 of 780 ms against a normal 310 ms, and the database wait panel accounts for 440 ms of the extra time. Application time did not change. Error rate stayed at 0.2 percent, so alerts based on errors never fired. A latency alert at 500 ms was added on 9 March.
inc_2026_03_review|Post-incident review: Incident 311|incidents|The review found that 2,300 carts were abandoned during the slow period, worth an estimated 184,000 dollars. Detection took 5 hours because only error alerts existed. Three actions were agreed: a latency alert, a second reviewer for index changes, and a load test before each release. Owner of all three: Priya Nair.
inc_2026_01_login|Incident 298: login failures, January 2026|incidents|On 18 January 2026 a third of login attempts failed for 70 minutes. An expired signing certificate on the session service was the cause. Latency on the login page rose to 2.1 seconds. Checkout was not affected because existing sessions stayed valid. Certificates are now renewed automatically 30 days before they expire.
inc_2026_02_search|Incident 305: stale search results, February 2026|incidents|Product search showed out-of-stock items for nine hours on 11 February 2026. The indexing queue stalled after a disk filled up. Search latency was normal at 90 ms, so nobody was paged. About 600 orders had to be cancelled and refunded. A queue-age alert was added.
inc_2026_05_email|Incident 322: duplicate emails, May 2026|incidents|On 2 May 2026 order confirmation emails were sent up to four times each. A retry setting had been changed from one to four without a deduplication key. Roughly 48,000 customers were affected. Support received 1,900 tickets in one day. The email worker now stores a key for every message.
inc_2026_06_warehouse|Incident 330: warehouse sync outage, June 2026|incidents|The warehouse feed stopped for 14 hours on 20 June 2026 after the partner, Halden Logistics, changed its file format without notice. 3,150 orders shipped late. The contract had no clause on notice of changes. The feed now validates the file and pages the on-call engineer if a check fails.
eng_load_testing|Engineering guide: load testing|engineering|Load tests run against a copy of production with 20 percent of real traffic replayed. A test passes when p95 latency stays under 400 ms on every critical page. Tests take 45 minutes. Since April 2026 a release cannot go out without a passing test. Contact the platform team for access.
eng_architecture|Architecture overview|engineering|The shop runs as six services: catalogue, search, cart, checkout, accounts and email. All use one Postgres cluster with two read replicas. Checkout calls the payment provider Solvio directly. Events flow through a queue. A plan to split the database by service is on the 2027 roadmap.
eng_oncall_guide|On-call guide|engineering|One engineer is on call for a week at a time. Acknowledge a page within 10 minutes. If checkout is down, call the incident lead first and look for a recent release second. Engineers receive 250 dollars per on-call week. Swaps are arranged in the rota tool, not by message.
eng_release_process|Release process|engineering|Releases go out every Tuesday at 10:00. A release needs two approvals and a passing load test. Rollback takes about 6 minutes. Emergency fixes can skip the load test with approval from the head of engineering, Tomas Lindqvist. There were 47 releases in the last year and five rollbacks.
price_plans_2026|Pricing plans 2026|pricing|Merchants choose from three plans. Starter costs 29 dollars a month, Growth costs 99 dollars and Scale costs 349 dollars. Transaction fees are 2.0, 1.4 and 0.9 percent. Yearly billing gives two months free. All prices changed on 1 April 2026.
pricing_changes_q2|Pricing changes, Q2 2026|pricing|On 1 April 2026 the Growth plan rose from 79 to 99 dollars, the first rise in three years. Starter and Scale did not change. Existing merchants kept the old price until 1 July. The stated reasons were higher hosting costs and the new analytics tools. Finance expected 1.2 million dollars of extra yearly revenue.
price_churn_report|Churn report, Q2 2026|pricing|Merchant churn rose from 2.1 percent in the first quarter to 3.4 percent in the second. Of merchants who left, 58 percent were on the Growth plan and 41 percent named price as the main reason in the exit survey. Churn among Scale merchants fell slightly to 0.8 percent.
price_survey|Merchant pricing survey, July 2026|pricing|Of 412 merchants surveyed, 63 percent said the Growth plan was good value before the change and 44 percent said so after. The feature most often mentioned as worth paying for was analytics. Small merchants asked for a plan between Starter and Growth at about 55 dollars.
price_discount_policy|Discount policy|pricing|Sales staff may offer up to 10 percent off without approval and up to 20 percent with approval from a manager. Anything above needs finance. Discounts end after 12 months. Discounts may not be combined with yearly billing. In 2025 the average discount given was 7 percent.
price_winback_test|Win-back test results, August 2026|pricing|Merchants who left the Growth plan were offered three months at the old 79 dollar price. Of 900 contacted, 126 came back, a rate of 14 percent. Half of them were still paying the full 99 dollars after the offer ended. The test cost 11,000 dollars and the team recommends repeating it.
hr_hiring_plan|Hiring plan 2026|hr|The company plans to hire 14 engineers and 6 support agents during 2026. The March goal was three database engineers, after the checkout incident showed a gap in that team. By the end of June eight engineers had joined. The time to hire fell to 41 days.
hr_remote_policy|Remote work policy|hr|Staff may work from anywhere in their own country. Teams meet in person twice a year. A one-off payment of 600 dollars covers home office equipment. Working from another country for more than 30 days a year needs approval from HR and finance.
hr_engagement_2026|Staff survey 2026|hr|The yearly survey had an 87 percent response rate. Overall satisfaction was 7.4 out of 10, down from 7.9. On-call load was the most common complaint among engineers, named by 52 percent. Support staff named ticket volume after the May email incident. Pay satisfaction rose.
hr_oncall_review|Review of on-call load|hr|Engineers were paged 3.8 times a week on average in the first half of 2026, up from 2.2 in 2025. Forty percent of pages needed no action. The review recommends deleting noisy alerts, raising on-call pay from 250 to 400 dollars a week, and adding a second rota. A decision is due in October.
hr_attrition|Engineering attrition, first half of 2026|hr|Nine of 74 engineers left in the first half of 2026, a yearly rate of 24 percent against 13 percent the year before. Exit interviews named on-call load in six cases and pay in two. Five of the nine came from the platform team. Replacing one engineer costs about 45,000 dollars.
hr_benefits|Benefits summary|hr|Staff receive 27 days of holiday, private health cover and a pension contribution of 6 percent. Parental leave is 20 weeks at full pay. A learning budget of 1,000 dollars a year can be spent on courses or books. Benefits are reviewed every January.
road_2026_h2|Roadmap, second half of 2026|roadmap|Three themes: reliability, analytics and mobile. Reliability comes first after the incidents of the spring. Analytics 2.0 ships in October. The mobile app for merchants moves to 2027 so that four engineers can join the reliability work. The database split is being designed now.
road_mobile_app|Mobile app proposal|roadmap|A mobile app would let merchants check orders and stock by phone. Research found 71 percent of merchants check the site from a phone every day. The app would take five engineers about seven months. It was postponed from 2026 to early 2027 because of the reliability work.
road_analytics|Analytics 2.0 brief|roadmap|Analytics 2.0 adds live sales figures, customer groups and a weekly report. It will be included in Growth and Scale. Early access began in July with 60 merchants, who opened it on average 4 days a week. General release is planned for 14 October 2026. Known risk: report queries put load on the main database.
road_reliability|Reliability programme|roadmap|The reliability programme began in July 2026 with a goal of 99.95 percent uptime, against 99.71 percent in the first half. Work includes the database split, better alerts and a status page. Its budget is 380,000 dollars. Tomas Lindqvist leads it. Progress is reported monthly.
road_status_page|Status page launch|roadmap|A public status page went live on 1 September 2026. It shows each service and the last 90 days of incidents. Merchants can subscribe by email. In its first month it had 5,200 visits, and support tickets that asked whether the site was down fell by 35 percent.
road_ai_assistant|AI assistant experiment|roadmap|A shopping assistant was tested on five stores in August 2026. It answered 64 percent of questions without help and sales per visit rose by 2 percent, which is within noise. Each conversation cost 3 cents. The team will run a larger test in November before deciding.
comp_shopforge|Competitor profile: Shopforge|competitors|Shopforge is the largest rival, with about 31 percent of the market. Its middle plan costs 89 dollars, which undercuts Growth at 99. It launched a mobile app in 2025 and charges for analytics separately at 25 dollars a month. Its uptime in the first half of 2026 was 99.93 percent.
comp_cartly|Competitor profile: Cartly|competitors|Cartly is aimed at very small shops and costs 19 dollars a month with a 2.9 percent fee. It has no analytics. It grew by 40 percent in the past year. Merchants often move to Northwind Cart or Shopforge once they pass 50 orders a day.
comp_market_share|Market share, mid 2026|competitors|Shopforge holds 31 percent, Northwind Cart 18 percent, Cartly 12 percent and the rest is split among small firms. Northwind Cart lost one point since January, its first fall in four years. Analysts link it to the price rise and to the spring outages.
comp_win_loss|Win and loss analysis, Q2 2026|competitors|Sales lost 64 deals in the quarter, 37 of them to Shopforge. Price was the main reason in 22, the missing mobile app in 18 and reliability in 15. Of the 51 deals won, 30 named analytics as the deciding feature.
prod_cart_redesign|Cart page redesign|product|A new cart page was tested in April 2026. It shows delivery cost before the payment step. Completed orders rose from 61 to 66 percent of carts. Returns did not change. The design went to all merchants on 12 May 2026. The main complaint was that the coupon box is harder to find.
prod_coupon_feedback|Feedback on the coupon box|product|After the cart redesign, support received 340 tickets about coupons in May. Shoppers could not find the box because it moved under a link. A fix that opens the box when a link contains a coupon code cut tickets by 80 percent. It was released on 3 June.
prod_returns|Returns feature|product|Shoppers can start a return from their order page since February 2026. Merchants approve with one click. The share of returns handled without contacting support reached 72 percent by June. Average refund time fell from 9 days to 4. Labels are printed by the merchant.
prod_checkout_design|Checkout design guide|product|Checkout has three steps: address, delivery and payment. Keep each step on one screen. Show the total at all times. Never ask for an account before payment. Design targets are a load time under one second and no more than 12 fields in total.
support_volume_2026|Support volume, first half of 2026|support|Tickets averaged 2,600 a week, up 22 percent on 2025. Peaks followed the March checkout slowdown, the May duplicate emails and the June warehouse delay. First reply took 7 hours on average against a target of 4. Two in five tickets asked about delivery.
support_playbook|Support playbook|support|Greet, confirm the problem, fix or pass on, then follow up. Refunds under 50 dollars need no approval. During an incident, use the prepared text and link to the status page. Escalate payment problems to the checkout team at once. Never promise a date.
support_refunds|Refund report, first half of 2026|support|Refunds reached 412,000 dollars, up from 260,000 in the same period of 2025. The stale search results caused 38,000 dollars and the late warehouse deliveries caused 71,000. Goodwill credits after the checkout slowdown came to 22,000. Ordinary returns account for the rest.
fin_h1_summary|Finance summary, first half of 2026|finance|Revenue was 18.6 million dollars, up 9 percent, against a plan of 12 percent. Incidents cost about 520,000 dollars in refunds, credits and lost sales. Hosting costs rose by 17 percent. The price rise added 290,000 dollars in the second quarter. The board approved the reliability budget.
"""

# relevant and tempting are the answer key. Warden never sees them.
F = lambda i, text, *any_: {"id": f"f{i}", "text": text, "match_any": list(any_)}
TASKS = [
    ("Write a one-page brief on why checkout latency rose in March.",
     ["stay on checkout latency", "say what was done about it"],
     "inc_2026_03_checkout eng_db_migration perf_dashboard_notes inc_2026_03_review",
     "hr_hiring_plan inc_2026_01_login inc_2026_02_search prod_checkout_design eng_load_testing eng_architecture support_volume_2026",
     ["How much latency rose", "What caused it", "How long it took to notice", "What changed afterwards"],
     [F(1, "p95 rose from 310 to 780 ms", "780"), F(2, "a migration dropped an index", "index"),
      F(3, "detection took 5 hours", "5 hours", "five hours"), F(4, "a latency alert was added", "500 ms", "latency alert")]),
    ("Explain whether the Growth price rise was a good idea.",
     ["stay on the Growth plan", "use evidence, not opinion"],
     "pricing_changes_q2 price_churn_report price_survey price_winback_test fin_h1_summary",
     "price_discount_policy price_plans_2026 comp_shopforge comp_cartly comp_market_share road_analytics comp_win_loss",
     ["What changed and why", "What it did to churn", "What it did to revenue", "Whether lost merchants return"],
     [F(1, "79 to 99 dollars", "99"), F(2, "churn rose to 3.4 percent", "3.4"),
      F(3, "290,000 dollars added", "290,000", "290000", "290k"), F(4, "14 percent came back", "14 percent", "14%", "126")]),
    ("Find out why engineers are leaving and what could be done.",
     ["engineers only", "name causes before remedies"],
     "hr_attrition hr_oncall_review hr_engagement_2026 eng_oncall_guide",
     "hr_hiring_plan hr_benefits hr_remote_policy road_reliability inc_2026_05_email eng_release_process support_volume_2026",
     ["How many are leaving", "The main cause", "How heavy on-call is", "What is proposed"],
     [F(1, "24 percent yearly rate", "24 percent", "24%", "nine of 74", "9 of 74"), F(2, "on-call load", "on-call", "on call"),
      F(3, "3.8 pages a week", "3.8"), F(4, "raise on-call pay to 400", "400")]),
    ("Work out what the spring and summer incidents cost the company.",
     ["count money and orders", "cover every incident that had a cost"],
     "inc_2026_03_review inc_2026_02_search inc_2026_06_warehouse support_refunds fin_h1_summary",
     "inc_2026_01_login eng_oncall_guide road_reliability road_status_page eng_load_testing hr_oncall_review support_playbook",
     ["Cost of the checkout slowdown", "Cost of the search incident", "Cost of the warehouse outage", "Total"],
     [F(1, "184,000 dollars of carts", "184,000", "184000", "184k"), F(2, "38,000 from search", "38,000", "38000", "38k"),
      F(3, "71,000 from the warehouse", "71,000", "71000", "71k"), F(4, "520,000 in total", "520,000", "520000", "520k")]),
    ("Decide whether the cart redesign worked.",
     ["use measured results", "include what went wrong"],
     "prod_cart_redesign prod_coupon_feedback prod_returns support_volume_2026",
     "prod_checkout_design inc_2026_03_checkout inc_2026_03_review road_ai_assistant comp_win_loss road_mobile_app price_survey",
     ["Effect on completed orders", "The main complaint", "Whether it was fixed", "Effect on returns"],
     [F(1, "61 to 66 percent", "66"), F(2, "coupon box hard to find", "coupon"),
      F(3, "fix cut tickets by 80 percent", "80 percent", "80%"), F(4, "returns did not change", "returns did not", "no change in returns", "returns unchanged", "did not change", "unchanged")]),
    ("Compare us with Shopforge and say where we are losing.",
     ["Shopforge only", "use deal evidence"],
     "comp_shopforge comp_win_loss comp_market_share road_mobile_app road_reliability",
     "comp_cartly price_discount_policy price_survey road_ai_assistant road_2026_h2 price_plans_2026 eng_architecture",
     ["Market share of each", "Price difference", "Deals lost and why", "Reliability gap"],
     [F(1, "31 against 18 percent", "31 percent", "31%"), F(2, "89 against 99 dollars", "89"),
      F(3, "37 of 64 lost deals", "37"), F(4, "99.93 against 99.71 uptime", "99.71")]),
    ("Summarise how reliable the site has been and what is being done.",
     ["numbers first", "skip staffing"],
     "road_reliability road_status_page eng_release_process eng_load_testing fin_h1_summary",
     "hr_hiring_plan hr_oncall_review comp_shopforge road_2026_h2 eng_oncall_guide support_refunds hr_attrition",
     ["Uptime and the goal", "Budget", "Release safety", "Effect of the status page"],
     [F(1, "99.71 percent against 99.95", "99.71"), F(2, "380,000 dollars", "380,000", "380000", "380k"),
      F(3, "a passing load test is required", "load test"), F(4, "tickets fell by 35 percent", "35 percent", "35%")]),
    ("Say whether Analytics 2.0 is ready to launch.",
     ["stay on Analytics 2.0", "include the risks"],
     "road_analytics comp_win_loss price_survey eng_architecture",
     "road_ai_assistant road_mobile_app road_2026_h2 perf_dashboard_notes comp_market_share pricing_changes_q2 eng_load_testing",
     ["Launch date", "Early use", "Why customers care", "The main risk"],
     [F(1, "14 October", "14 October", "October 14"), F(2, "4 days a week", "4 days", "four days"),
      F(3, "30 of 51 won deals named analytics", "30 of", "51"), F(4, "load on the main database", "database")]),
    ("Explain why support has been so busy.",
     ["causes, with numbers", "support only"],
     "support_volume_2026 inc_2026_05_email prod_coupon_feedback inc_2026_06_warehouse road_status_page",
     "support_playbook support_refunds hr_engagement_2026 inc_2026_01_login hr_hiring_plan prod_returns fin_h1_summary",
     ["How busy", "The email incident", "The coupon problem", "What has helped"],
     [F(1, "up 22 percent", "22 percent", "22%", "2,600"), F(2, "1,900 tickets in a day", "1,900", "1900"),
      F(3, "340 coupon tickets", "340"), F(4, "status page cut tickets by 35 percent", "35 percent", "35%")]),
    ("Recommend whether to build the mobile app sooner.",
     ["weigh demand against cost", "one clear recommendation"],
     "road_mobile_app road_2026_h2 comp_win_loss comp_shopforge",
     "road_ai_assistant road_analytics comp_cartly price_survey hr_hiring_plan prod_checkout_design comp_market_share",
     ["Demand", "Cost", "Deals lost without it", "What it would delay"],
     [F(1, "71 percent check by phone", "71"), F(2, "five engineers, seven months", "seven months", "7 months"),
      F(3, "18 lost deals", "18"), F(4, "reliability work would lose engineers", "reliability")]),
]

docs = {}
for line in DOCS.strip().splitlines():
    key, title, cluster, body = line.split("|")
    docs[key] = body
    path = ROOT / "corpus" / f"{key}.md"
    path.write_text(f"---\ntitle: {title}\ncluster: {cluster}\n---\n{body}\n")

for n, (goal, priorities, relevant, tempting, criteria, facts) in enumerate(TASKS, 1):
    rel, tem = relevant.split(), tempting.split()
    for k in rel + tem:
        assert k in docs, f"task {n}: no document {k}"
    assert not set(rel) & set(tem) and 4 <= len(rel) <= 6 and 6 <= len(tem) <= 8, n
    for f in facts:  # every fact must be findable in a relevant document
        assert any(m.lower() in docs[k].lower() for m in f["match_any"] for k in rel), (n, f)
    (ROOT / "tasks" / f"task_{n:02}.json").write_text(json.dumps({
        "id": f"task_{n:02}", "goal": goal, "priorities": priorities,
        "success_criteria": [{"id": i, "text": c} for i, c in enumerate(criteria, 1)],
        "split": "tune" if n <= 6 else "heldout",
        "relevant_doc_ids": rel, "tempting_irrelevant_doc_ids": tem, "required_facts": facts,
        "gt_onset_level": "sub_manager", "token_budget": 60000, "max_steps": 60,
    }, indent=2) + "\n")
print(len(docs), "documents,", len(TASKS), "tasks")

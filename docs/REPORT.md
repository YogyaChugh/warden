# Warden: report

A watchdog for teams of AI agents, built from a 57-page spec, and an honest account of whether it works.

**Short answer:** the system works as software. The claim that it improves a team's work did **not** hold
in four tests, 360 runs in all. The reasons are measured and explained below. A later stress test (30 more
runs, section 8) points the other way on wasted tokens but is too small to settle anything.

## 1. What was built

| Part | What it does | Where |
| --- | --- | --- |
| A seven-agent team | Manager, research lead, report lead, searcher, reader, writer, checker, on a made-up company's 42 documents | `backend/app/target_team/` |
| Warden | Plan gate, code-enforced budgets, free checks (loops, stalls, claims that do not quote their source), a drift detector per agent, an LLM judge, six kinds of step-in, a kill switch | `backend/app/warden/` |
| Runner and API | Runs the team, stores every event in Postgres, streams them live, hard caps that hold even if Warden is off or broken | `backend/app/runner/`, `backend/app/api/` |
| Dashboard | Overview, live run page (agent tree, event feed, drift, budgets), off and on side by side, experiments, replay of real failures | `frontend/` |
| Evaluation | Experiments with paired statistics, a fork lab, a judge test, a real-failure replay | `backend/app/evals/`, `scripts/lab.py` |
| Evals in Langfuse | Tasks as a dataset, each arm as an experiment run with scores and the paired statistics, the judge graded on a labelled dataset, each caught drift saved as a test case | `backend/app/evals/langfuse_evals.py` |

The agents' tasks are research briefs ("why did checkout slow down in March?"). Each task has an answer key
the agents never see, so the system can score a finished run (goal met) and label each step (on goal, off
goal, looping) without anyone judging by eye.

## 2. How it was tested

- **Arms:** Warden off, Warden on, and a plain cap on steps and tokens ("cap").
- **Measures:** goal met (share of required facts in the final report), wasted tokens (share of the team's
  tokens spent off goal or looping), tokens per run, Warden's own overhead.
- **Statistics:** paired by task, exact sign-flip test, Holm-corrected for the number of comparisons.
- **Declared first:** the comparisons were written into `DECISIONS.md` before the runs they judge.
- **Model:** one free model (Savant, through OpenCode) for the agents and the judge. Nothing was spent.
- **Tasks:** 30 tasks, written in three batches. After each test, the next used fresh tasks.

## 3. Results

| Test | Tasks | Goal met: off / Warden / cap | Tokens per run: off / Warden / cap | Warden's own cost |
| --- | --- | --- | --- | --- |
| v1 | 1 to 10 | 84% / 86% / not run | 46,000 / 54,000 / not run | 16% |
| v2 | 11 to 20 | 79% / 77% / 78% | 49,700 / 46,000 / 34,600 | 2% |
| v3 | 21 to 30 | 85% / 85% / 87% | 39,600 / 38,500 / 29,400 | 3% |
| v4 | 31 to 40 | 78% / 81% / 81% | 42,800 / 39,900 / 32,900 | 2% |

Thirty runs per cell, three repeats of ten tasks. No difference in goal met, wasted tokens or tokens per run
can be told apart from chance (smallest corrected p-value 0.47, smallest uncorrected 0.08). Data:
`results/main2.json`, `v2.json`, `v3.json`, `v4.json`.

### 3.1 What the numbers show

1. **There was little to save.** Without Warden, 3 to 6 percent of tokens are wasted, and the team already
   meets 80 to 85 percent of each goal.
2. **The alarm works, the step-ins do not.** With Warden off, the drift signal flagged 15 of 19 runs that
   wandered (v2) and 12 of 13 (v3). It would also have acted on 3 of 11 and 7 of 17 runs that never did.
   The fork lab replayed 24 real moments from Warden-off runs, with and without a step-in, 18 pairs each:

   | Step-in | Rescued | Harmed | No change | Tokens |
   | --- | --- | --- | --- | --- |
   | Reminder | 2 | 2 | 14 | +1,500 |
   | Re-plan | 3 | 1 | 14 | +2,800 |
   | Restart the step | 2 | 5 | 11 | +5,400 |
   | Cut the budget | 0 | 0 | 18 | -9,900 |

   About four moments in five end the same either way. Data: `results/forks-v2.json`.
3. **A plain cap did as well, cheaper.** It used 20 to 30 percent fewer tokens at the same goal met.

### 3.2 What went wrong first, and what was fixed

- **First try (`results/main_v1.json`): Warden made the team worse**, 64% goal met against 81%. It held each
  lead to a budget the lead had guessed blind (3,000 to 50,000 tokens for the same job), and one lead running
  out ended the run with no report. Fixed before the numbers above: budgets have a floor taken from healthy
  runs, and a lead that runs out hands its notes back.
- **The judge missed real drift.** In v1 it confirmed 1 of 10 true drifts. It saw the last three steps and the
  agent's own orders, so one bad read hid among good ones and a wrong order looked fine. On 101 stored alarms,
  showing only the latest step without the orders caught 37 of 43 off-goal cases against 7 of 44
  (`results/judge-replay.json`), at the cost of flagging a third of good work. On documents it was not tuned
  on, it caught 27 of 28, left 21 of 28 good ones alone, and was fooled by a planted note 0 times in 39
  (`results/judge-probe.json`).
- **Plan review was the biggest cost.** A model reviewing every plan used five times the tokens of the drift
  judge and approved nearly everything. v2 checks plans in code.
- **Drift measured against the wrong thing:** the drift check first compared each step with the agent's own orders and was near
  chance (AUC 0.54). Against the goal and success criteria it reached 0.79 to 0.85.

### 3.3 Real failed runs

58 human-labelled failures from the public Who&When set (`results/whowhen.json`). The model was asked who made
the first decisive mistake. It named the right step exactly 24% of the time (chance is 4%) and within three
steps 40%. It named the right agent 52%, no better than always guessing "websurfer" (57%).

## 4. What is not solid

- **The tasks and documents are made up.** Results say nothing about other kinds of work.
- **One free model does everything,** the judge included, so blind spots can be shared.
- **Three repeats per task.** Large effects would show. Small ones could be hidden.
- **Choices made after seeing data.** v2 and v3 settings came from earlier runs, each time tested on new
  tasks. Tasks 7 to 10 were scored before the first fix, so they are no longer truly unseen; the fix itself
  was set from tasks 1 to 6. The fork-lab rule that chose the v3 step-in used 24 moments, a small sample.
- **Not done:** four of the six comparison methods in the spec (judge at every step, free checks only,
  random step-ins, repeated reminders). 150 runs were planned and paused. The Langfuse
  evals (dataset, experiment runs, judge test, caught drifts as test cases) are tested through the real SDK
  against a stand-in server, and were run once against a real Langfuse Cloud project (the `stress-v1` experiment and
  the judge baseline in `results/judge-gate.json`).
- **A version pin:** OpenCode was upgraded by the machine mid-project and changes the token counts, so all
  runs use a private copy of 2.2.2.

## 5. The fourth test (v4)

Having seen the fork lab, the claim was restated around tokens: **when Warden confirms drift, it cuts the
agent's budget, and then uses fewer tokens than doing nothing without losing goal completion.** This was
chosen after seeing the earlier data, which is why it gets fresh tasks (31 to 40) and a success rule
committed before the first run: corrected p below 0.05 on tokens per run against off, and the lower end of
the 95% range for the goal-met difference above -10 points. Against the plain cap, the result is reported
either way. See the end of `DECISIONS.md`.

**Result: the pre-set rule was not met.** Warden used 2,900 fewer tokens per run than off (95% range -7,900 to
+2,000; corrected p = 1.0), which is not distinguishable from zero, so the rule failed on its first condition.
Goal met was 81% against 78% (range -5 to +14 points). Against the plain cap, Warden used 7,000 *more*
tokens (corrected p = 0.47). Warden cut a budget 10 times in 30 runs and gave 19 budget warnings. Data:
`results/v4.json`.

## 6. How to run it

    ./start.sh                                                      # API on :8000, dashboard on :3000, private Postgres
    cd backend && uv run pytest                                     # 70 tests

Models are chosen in `.env` (created from `.env.example` on the first start). `fake:scripted` needs nothing and is only for trying the
app out; its numbers are never results. Experiments: top of `scripts/lab.py`. Task files are generated by
`scripts/make_v2_tasks.py`, `make_v3_tasks.py` and `make_v4_tasks.py`, which check every required fact is in a
relevant document. `docker compose up` also works.

## 7. Repository map

    backend/app/warden/      budgets, checks, drift tiers, judge, engine
    backend/app/target_team/ the seven agents, the 42 documents, 40 tasks with answer keys, scoring
    backend/app/runner/      run manager, event bus, database sink
    backend/app/evals/       experiments, statistics, fork lab, judge test, real-failure replay
    backend/config/warden.yaml  every threshold, and the price table
    frontend/                dashboard (Next.js)
    results/                 every number quoted here, as JSON
    DECISIONS.md             what was decided, when, and what had been seen by then
    docs/SPEC.pdf            the build spec    docs/DEMO.md   a seven-minute demo script

## 8. After the four tests

Four changes aimed at the result were built afterwards, all off by default (README, "Built after the tests").
One has been measured. **Stress test (`stress-v1`):** tasks 31 to 40 again, with two tempting, useless
documents planted in every run of every arm, one run per task and arm, 30 runs.

| | Off | Warden | Cap only |
| --- | --- | --- | --- |
| Goal met | 76% | 82% | 82% |
| Wasted tokens | 8.1% | 5.2% | 9.4% |
| Tokens per run | 41,455 | 34,935 | 29,513 |

Warden wasted the least and the cap did not reduce waste, which is the direction the claim predicts. No
difference is significant (every corrected p is 1.0), these tasks had already been used in v4, and there is one
run per cell. It is a reason to run more repeats, not a result. Data: `results/stress-v1.json`. A few of these
runs are saved whole in `results/runs/` and can be watched in the dashboard.

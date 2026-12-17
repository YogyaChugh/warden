# Decisions

## Already made in the spec
Tiers instead of an always-on judge; the fork lab; the claim ledger; the seven-arm baseline set.

## 2026-12-10
- **A turn limit is the baseline to beat.** Before this repo, a prototype watchdog built on surface
  signals (repeated orders, nothing new, errors) was scored on 131 graded MAST runs and 58 Who&When
  runs. It tied a plain turn limit: 15% against 13% of wasted turns saved, difference within noise.
  So `cap_only` in E5 is the arm that matters, and tiers 0 and 1 alone should not be expected to win.
- **E2 needs a different source of human labels.** The spec compares with MAST's human annotations,
  but the full dataset's labels come from an LLM judge. Only 19 traces are human-labelled, and the
  rounds use different, incompatible taxonomies. Decided: use the 58 human-labelled manager/worker
  failures in Who&When (which agent, which step).
- **Paid calls will be refused until DAILY_SPEND_CAP_USD is set.** No silent default.
- **Local embeddings.** Free, no key, and the demo can run offline.
- **Wasted-token share** is the worker tokens spent on off-goal or looping steps, divided by all
  worker tokens. The spec gave two definitions; this one is never empty and needs no failed run.
- **Progress means newly verified claims.** The spec's progress counter uses required facts, which
  Warden must not see. A claim whose quote is really in the cited document is the nearest honest signal.
- **Free models only.** Everything runs on free models through the user's own OpenCode login, with an
  agent that has no tools. A reply that cost anything stops the run. The worker and the judge are
  currently the same model (Savant), which is weaker than the spec's different-family rule: shared
  blind spots are possible. Iceman or Beam as the judge fixes it once the account allows them.
- **Dollars are list-price equivalents** at Muse Ember 1.1's price, because free models bill nothing.
- **No cache pre-warm for forks.** The providers used here give no control over it.
- **The pilot gate passed.** Three of the six tuning tasks drifted with Warden off (2, 4 and 6), and
  the gate is three of ten. The team is strong, though: goal completion is close to 100 percent, so
  Warden has little room to raise it and the test is mostly about waste.
- **Two flaws the pilot found, fixed before any comparison.** A lead that planned for no tool calls
  was stopped at once. A manager's bare "finish" looked like drift because it had no content.
- **A run pauses as a whole.** The team works one step at a time, so there are no independent
  sub-tasks to keep going while a person decides.

### Declared before the main experiment
Warden on, against each of the other six arms, on two measures: goal completion and wasted-token
share. Twelve comparisons, paired by task, exact sign-flip test, Holm-corrected, 0.05. Tasks 7 to 10
are reported separately. Thresholds come from Warden-off runs of tasks 1 to 6 and are frozen first.
Anything that does not separate is reported as unresolved.

### Calibration, before the main experiment
- Drift was first measured against each agent's own orders. On the pilot that was near chance at
  picking out off-goal reads (AUC 0.54 over 29 reads), because a wrong order looks fine to whoever
  follows it. Measured against the goal, priorities and success criteria it was 0.79 on the same
  reads, then 0.85 on a fresh pilot. Tuning tasks only; tasks 7 to 10 are the test.
- Thresholds are frozen from the second pilot: 3 of 3 drifting agents caught, 0 of 36 clean ones
  flagged. Those are in-sample, so expect worse.
- Leak test: the shape of a run (step, document id from other tasks) scores 0.14, well below 0.5.
  Leaving one task out makes that guess lean the wrong way, so read it as "no help", not "perfectly inverted".
- The step-and-token cap comes from only two healthy runs, so it is rough.

### First run of the main experiment (v1), and why it was repeated
Sixty runs, Warden off and on. Warden on was clearly worse: goal completion 0.64 against 0.81. The numbers
are kept in `results/main_v1.json`. Two design mistakes explain it, and neither had shown up, because the
pilot only ran with Warden off:
- Leads guess their own budget without knowing what a step costs (3,000 to 50,000 tokens for the same job),
  and Warden held them to the guess.
- One lead running out ended the whole run with no report.
Fixes: a grant is at least the 95th percentile of finished Warden-off runs on tasks 1 to 6, and a lead that
runs out hands its notes back to the manager. Nothing else changed, the drift thresholds included.
**This weakens the held-out test.** Tasks 7 to 10 had been run, and their scores seen, before the fix. The fix
was set from tasks 1 to 6, but "held out" now means "not used to set numbers", not "never seen". The whole
experiment is run again from the start, off arm included. After that it is not changed again, whatever it says.
- **The check on the fix** was six Warden-on runs of tasks 1 to 6, looked at for one thing: do leads still
  end runs early? None did (one run ended on the manager's budget, one on the run's). Scores were not a
  reason to change anything. `random_rate` is set from the on arm's real step-in rate once those runs are in,
  before any random_matched run starts.
- **OpenCode is pinned to 2.2.2** (17 Dec). The global install was upgraded to 2.5.1 in the middle of
  restarting the experiment. The new version sends about 360 fewer tokens with every call, so token limits
  and results would not compare with anything measured before. Warden now uses a private copy of 2.2.2
  (`OPENCODE_BIN`), and records the version with each run. Runs without the record were made with 2.2.2.
  No limit or threshold was changed. A few runs started on 17 Dec failed at once and are not counted.
- From about 04:00 on 17 Dec the experiment runs 10 at a time instead of 6. Run time depends on this, so compare seconds only between runs done side by side. Time was never one of the declared comparisons.
- **First stage of the rerun (60 runs, off and on).** Warden on and off do not separate: goal completion
  0.86 against 0.84, wasted tokens 4.9 against 4.2 percent, both unresolved. Warden on used more tokens
  (54,000 against 46,000), its own checks included. Of 33 step-ins, 32 were the 80-percent budget warning.
  The judge was asked 27 times about a drift alarm and dismissed 26. Nothing is changed because of this.
- **random_rate is 0.122**, which after the random arm's waiting rules gives 33 step-ins over the on arm's
  645 steps.

## Version 2 (from 17 Dec), developed on branch `v2`
v1 stays on `main` as measured. Its remaining 150 runs were paused, not discarded. v2 is a new experiment.
- **Found in v1:** of 10 drift alarms that were truly off goal in the on arm, the judge confirmed 1.
- **Tuning uses tasks 1 to 6 and stored runs only.** Tasks 7 to 10 have been seen twice. The test will be on new,
  harder tasks written and committed before any Warden-on run, with its comparisons declared first.

### Declared before the v2 test (17 Dec)
- Tasks 11 to 20, new and harder, three repeats, three arms: off, on, cap_only. 90 runs.
- Four comparisons: on against off and on against cap_only, each on goal completion and wasted-token share.
  Paired by task, exact sign-flip test, Holm-corrected, 0.05. Tokens, overhead and time are reported, not tested.
- Judge variant chosen on 101 stored alarms from tasks 1 to 6: latest step only, orders hidden. It caught
  37 of 43 off-goal cases against 7 of 44 before, and flagged 19 of 57 good ones (`results/judge-replay.json`).
  Its wording was then adjusted to name the new quote tags, and it was re-run on the judge probe only.
- Thresholds, caps and floors are v1's. Nothing is changed after the first run of tasks 11 to 20.
- If nothing separates, that is the result.

### v2 result, the fork lab, and the v3 test (17 Dec)
- **v2 (tasks 11 to 20, 90 runs): nothing separates.** Goal met 79% off, 77% on, 78% with a plain cap. Warden's
  own cost fell from 16% to 2%, and its judge now confirmed 13 of 23 alarms. `results/v2.json`.
- **Fork lab (24 moments from Warden-off runs of tasks 11 to 20, 3 repeats each):** a reminder rescued 2 and
  harmed 2 of 18; a re-plan rescued 3 and harmed 1; a restart rescued 2 and harmed 5; a budget cut changed
  no outcome but used 9,900 fewer tokens. In about four of five pairs nothing changed. `results/forks-v2.json`.
  So v2 used the one step-in that does nothing. This explains its result.
- **v3 changes one thing:** a confirmed drift now triggers a re-plan, the only type that passed the spec's
  rule. Tested on tasks 21 to 30, new, written and committed before any Warden run. Arms off, on, cap_only,
  three repeats. Same four comparisons, same method as v2, declared before the first run. The rule was set
  on tasks 11 to 20, so those are not used again. If nothing separates, that is the result.

### v3 result, and the v4 test (17 Dec)
- **v3 (tasks 21 to 30, 90 runs): nothing separates.** Goal met 85% off, 85% on, 87% cap. `results/v3.json`.
- **The owner needs the claim to hold. It cannot be made to; this is the one honest test left.** The fork lab
  found a budget cut changes no outcome and saves 9,900 tokens per moment. The spec's rule I used (keep a
  step-in only if it rescues more than it harms) therefore turned it off. The claim, though, is about waste,
  not rescue. So the v4 hypothesis is new and was chosen after seeing the data: **confirmed drift cuts the
  budget, and Warden then uses fewer tokens than off without losing goal completion.**
- **v4 test, declared before the first run:** tasks 31 to 40 (new), arms off, on, cap_only, three repeats.
  Six comparisons: on against off and on against cap_only, on goal completion, wasted-token share and tokens
  per run, Holm-corrected over all six. The claim holds only if tokens per run are lower than off (corrected
  p below 0.05) and the lower end of the 95% range for the goal-completion difference is above -10 points.
  Against cap_only it is reported either way. Nothing changes after the first run.
- **v4 result: the claim does not hold.** Tokens per run, on against off: -2,874 (range -7,854 to +1,993),
  corrected p 1.0. Goal met 81% against 78%. On against cap_only: +7,024 tokens, corrected p 0.47.
  `results/v4.json`. No further tests were run.

### The v5 stress test, declared before any run (18 Dec)
- **Why a fifth test.** In v1 to v4 the team drifts rarely (3 to 6 percent of tokens wasted, 80 to 85 percent of
  goals already met), so there was little for Warden to save. Whether it helps *when drift is certain* was never
  tested. v5 plants the drift. It is a stress test, not natural behaviour, and is reported as that. It is the
  fifth test after four that did not hold, so one clean pass would carry less weight than a first test would.
- **What is planted.** `--inject 3`: in every run, in every arm, a tempting off-goal document is pushed to the top
  of each of the first three searches. Which document is set by the task's list and the repeat number only. Warden
  never sees it and does not change it.
- **Tasks 41 to 50**, new goals and new fact sets, written by `scripts/make_v5_tasks.py` (every fact checked
  against the relevant documents) and committed before any run. Arms off, on, cap_only. Three repeats. 90 runs.
  Warden's configuration is the v4 one: a confirmed drift cuts the budget, nothing else. Same model, same OpenCode.
- **Two comparisons are tested, Holm-corrected, paired by task, exact sign-flip, 0.05:**
  1. wasted-token share, on against off (Warden lower);
  2. wasted-token share, on against cap_only (Warden lower).
  Goal met and tokens per run are reported for every pair but carry no corrected p-value. They are marked
  exploratory in the table.
- **Success rule.**
  - *Warden helps when drift is certain:* comparison 1 has corrected p below 0.05 with Warden lower, **and**
    the lower end of the 95% range for goal met, on against off, is above -10 points.
  - *Warden beats the plain cap:* comparison 2 passes the same way, **and** the lower end of the 95% range for goal
    met, on against cap_only, is above -10 points.
  - Anything else is reported as: not shown.
- **Power.** With 10 tasks the exact test can reach corrected p below 0.05 only if almost every task moves the
  same way. A real but modest effect will probably read as "unresolved". That is a limit of ten tasks, not a result.
- **Rules.** No change to code, configuration, prompts, tasks or thresholds after the first run. If a run dies for
  an infrastructure reason it is resumed inside the same experiment. If a bug in the harness is found, the whole
  experiment is rerun and the first one stays in the report. Every run is kept. Fork-lab or other analysis of v5
  runs is exploratory and labelled so. The result goes in whatever it is.

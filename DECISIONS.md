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
- **One honest test is left.** A positive result would be welcome; the numbers cannot be bent to give one. The fork lab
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

### Langfuse evals, added after the tests (17 Dec)
No result above changes; this only shows them somewhere else.
- **Postgres stays the truth.** Langfuse is sent copies. A run never waits for it, and a failure there is logged and ignored.
- **One Langfuse experiment run per arm**, one item per task, each item the mean of its repeats. That matches
  the statistics, which are paired by task. The paired p-values are attached to the Warden run as run-level scores.
- **Old runs are replayed as traces** from the stored events, so their times in Langfuse are the time of the
  copy, not of the run. Tokens, costs and order are the real ones.
- **A caught drift becomes a test case, labelled by the judge itself.** That makes it a check that a later judge
  still catches what this one caught, not proof the catch was right. The item says so until a person reviews it.
- **Tested against a stand-in server**, through the real SDK. On 18 Dec it was run against a real Langfuse Cloud
  project. That found one fault the stand-in could not: copying 30 runs at once overflowed the SDK's span queue and
  dropped spans. Each run is now sent before the next is replayed.
- **A new database shows the saved summaries in `results/`**, marked as saved, so the dashboard is not empty on
  a fresh copy. Their individual runs cannot be opened there.
- **The judge gate fails on rates, not on single cases.** The judge agreed with itself on 48 of 55 repeated
  items, so failing on any one changed answer would fail at random. A measure may fall 5 points below the
  accepted baseline; cases that flipped from right to wrong are listed for a person to read. The baseline in `results/judge-gate.json` is the real judge on
  18 Dec: 78 of 80 off-goal steps caught, 59 of 80 on-goal steps left alone.

### Four changes aimed at the result, built but not measured (17 Dec)
All four are off by default. The v1 to v4 numbers were produced without them and still stand.
- **Stress experiments plant the same bait in every arm.** The bait is the task's own list of tempting, useless
  documents, so it is not chosen to suit Warden. A stress result is a claim about runs under pressure only and
  must be reported next to the normal one, never in place of it.
- **`refocus` re-orders, it never deletes.** The fork lab showed every existing step-in harms about as often as
  it rescues. The cheapest thing left to try is one that cannot throw work away. It replaces only the first
  rung of the ladder; a second confirmed drift climbs as before. Whether it helps is unknown until forks are run.
- **Judge votes must be unanimous to confirm drift.** This trades missed drift for fewer false alarms, which is
  the side the probe says is broken. Each vote is a full judge call, so overhead rises with the count.
- **The drop-in only watches and stops.** Stepping in needs to know the graph's state; guessing would be worse
  than the step-ins already shown not to help.
- **Not run with a real model or the real embedding model here.** The tests use the simulated models.

### Real runs shipped with the repo (18 Dec)
- **A few real runs are saved whole in `results/runs/` and loaded into a new database at start.** A reader
  without a model login would otherwise only see simulated runs. They are marked as saved, can be opened and
  played back, and cannot be forked, because LangGraph checkpoints are not saved with them.
- **The answer-key labels on events are left out of the files.** Nothing shown needs them, and they stay out
  of anything Warden could read.
- **Which runs:** tasks 31, 32 and 36 of `stress-v1`, every arm. Task 31 is the pair where Warden helped most.
  Task 32 is one where it did worse than leaving the team alone. Showing only the first would mislead.

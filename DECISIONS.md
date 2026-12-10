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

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
  rounds use different, incompatible taxonomies. Who&When has 58 human-labelled manager/worker
  failures. Open.
- **Paid calls will be refused until DAILY_SPEND_CAP_USD is set.** No silent default.
- **Local embeddings.** Free, no key, and the demo can run offline.

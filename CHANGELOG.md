# Contract changes

- `events.agent` may be null, for run-level events such as `run_status`.
- `runs.config_hash` is 16 hex characters of a SHA-256.
- `corpus_docs.embedding` has 384 dimensions (bge-small, run locally).
- Added `GET /experiments`, `GET /runs/{id}/forks`, `GET /replay` and `GET /results`.
- `GET /runs` also returns `arm`, `worker_model`, `fork_branch` and `drift_peak`, and not `config`.
- `POST /replay` takes `whowhen` instead of `mast` (see DECISIONS.md), and reports per agent and step.
- `POST /runs/{id}/chaos` defaults `doc_key` to the task's first tempting document.
- The `finding` event and table exist but nothing writes them: the failure classifier was replaced by E2.

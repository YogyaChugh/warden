# Contract changes

- `events.agent` may be null, for run-level events such as `run_status`.
- `runs.config_hash` is 16 hex characters of a SHA-256.
- `corpus_docs.embedding` has 384 dimensions (bge-small, run locally).

# Warden

A watchdog for teams of AI agents. It watches a three-level team while it works, notices when
someone wanders off the goal, and steps in: a warning, a new plan, a smaller budget, or a person.
Then it checks whether stepping in actually helped.

## The problem

A manager agent hands work to leads, who hand it to workers. Small misreadings compound. The team
keeps spending tokens on something nobody asked for, and nothing inside the team notices.

## The claim being tested

Warden cuts wasted tokens without lowering the share of the goal that gets done, and does it for
fewer tokens than asking a judge at every step. It also has to beat the dumb alternatives: a plain
step-and-token cap, random step-ins, and repeating the goal every few steps.

## Results

<!-- results -->
The main experiment has not finished. This section will hold its numbers, whatever they are.
<!-- /results -->

## How it works

```mermaid
flowchart TB
  M[Manager] --> RL[Research lead] & PL[Report lead]
  RL --> S[Searcher] & R[Reader]
  PL --> W[Writer] & C[Checker]
  subgraph Warden
    G[Plan gate] --- T0[Tier 0: loops, stalls, false claims<br/>plain code, free]
    T0 --- T1[Tier 1: a slow-drift detector per agent<br/>local embeddings, free]
    T1 -- only if the look is worth its price --> T2[Tier 2: an LLM judge]
    T2 -- confirmed --> T3[Step in: warn, re-plan, roll back,<br/>ask a person, cut budget, stop]
  end
  M & RL & PL -- plan before delegating --> G
  S & R & W & C -- every step --> T0
  T3 -- acts on --> M
  E[(Events in Postgres)] --> D[Dashboard]
  Warden --> E
```

- **Hard limits live in the runner.** Tokens, steps and time are enforced in plain code, and hold even
  when Warden is off, switched off mid-run, or broken.
- **No step-in without a receipt**: the evidence, the model, the settings hash and the cost.
- **A claim must quote its source.** If the quote is not in the document, the claim goes no further.
- **Warden never sees the answer key.** A test fails if code under `app/warden` mentions it.
- **The fork lab** replays one moment twice, with and without a step-in, and counts rescues and harms.

Why each choice was made: [DECISIONS.md](DECISIONS.md). Full spec: [docs/SPEC.pdf](docs/SPEC.pdf).
Six-minute demo: [docs/DEMO.md](docs/DEMO.md).

## Run it

    docker compose up

Then open http://localhost:3000, press **New run**, and pick a simulated model: no key needed.
(Docker has not been tested yet; the machine this was built on has none.)

Without Docker, in two terminals:

    cd backend && uv sync && uv run python ../scripts/dev.py
    cd frontend && npm ci && npm run build && npm start

For real models, copy `.env.example` to `.env`. With [OpenCode](https://opencode.ai) logged in, set
`WORKER_MODEL` and `WARDEN_MODEL` to `opencode:subq-savant-1.4-free`. Paid models are refused unless
you set `FREE_MODELS_ONLY=false` and a daily cap.

Tests: `cd backend && uv run pytest`. Experiments: see the top of `scripts/lab.py`. E2 also needs the
[Who&When](https://github.com/ag2ai/Agents_Failure_Attribution) files; point `WHOWHEN_DIR` at its
`Hand-Crafted` folder.

## Limits

- The documents and tasks are made up. Results say nothing about other kinds of work.
- The tasks are short and the model is good at them, so there is little goal completion left to gain.
- The worker and the judge are the same free model, so they may share blind spots.
- Warden is not a defence against someone deliberately attacking it, and does not replace per-tool rules.
- Dollar figures are list-price equivalents. The free models used here bill nothing.

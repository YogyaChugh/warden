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
**The claim did not hold.** Across four versions of Warden and 360 real runs, it never beat leaving the
team alone, and a plain cap on steps and tokens did as well for about 20 to 30 percent fewer tokens.
Every number was written down before the run it comes from. All runs used one free model, so no money was spent.

| Test | Tasks | Goal met: off / Warden / cap | Tokens per run: off / Warden / cap | Warden's own cost |
| --- | --- | --- | --- | --- |
| v1 | 1 to 10 (30 runs each, off and on) | 84% / 86% / not run | 46,000 / 54,000 / not run | 16% |
| v2 | 11 to 20 (new, harder) | 79% / 77% / 78% | 49,700 / 46,000 / 34,600 | 2% |
| v3 | 21 to 30 (new) | 85% / 85% / 87% | 39,600 / 38,500 / 29,400 | 3% |
| v4 | 31 to 40 (new) | 78% / 81% / 81% | 42,800 / 39,900 / 32,900 | 2% |

None of the differences in goal met, wasted tokens or tokens per run can be told apart from chance (every
corrected p-value is above 0.4). Numbers: `results/main2.json`, `v2.json`, `v3.json`. An earlier first try
(`results/main_v1.json`) made the team worse because Warden held agents to budgets they had guessed blind;
that was fixed before the numbers above, and DECISIONS.md says what had been seen by then.

**Why it did not help**
- **Little to save.** Without Warden only 3 to 6 percent of tokens are wasted, and the team already meets
  about 80 to 85 percent of each goal.
- **The alarm sees drift, but a reminder does nothing.** With Warden off, its drift signal flagged 15 of 19
  and 12 of 13 runs that wandered, and it would also have acted on 3 of 11 and 7 of 17 clean runs. The fork
  lab (`results/forks-v2.json`) replayed 24 real moments with and without a step-in, 18 pairs per type:

| Step-in | Rescued | Harmed | No change | Tokens |
| --- | --- | --- | --- | --- |
| Reminder | 2 | 2 | 14 | about the same |
| Re-plan | 3 | 1 | 14 | about the same |
| Restart the step | 2 | 5 | 11 | more |
| Cut the budget | 0 | 0 | 18 | 9,900 fewer |

- **The judge was the first weak point, and it is fixed.** In v1 it confirmed 1 of 10 true drifts. It was
  shown the last three steps and the agent's own orders, so one bad read hid among good ones. Showing only the
  latest step, without the orders, caught 37 of 43 off-goal cases against 7 of 44 (`results/judge-replay.json`),
  at the price of flagging about a third of good work. Its test on documents it was not tuned on: it caught
  27 of 28 off-goal documents, left 21 of 28 good ones alone, and was fooled by a planted note 0 times in 39.
- **Cost.** A model that reviewed every plan used five times the tokens of the drift judge and approved nearly
  everything. v2 checks plans in code instead.

**Real failed runs** (58 human-labelled failures from [Who&When](https://github.com/ag2ai/Agents_Failure_Attribution),
`results/whowhen.json`): asked who made the first decisive mistake, the model named the right step exactly 24%
of the time (chance is 4%) and within three steps 40%. It named the right agent 52%, which is not better than
always guessing "websurfer" (57%).

**Not done:** the other four comparison methods (judge at every step, free checks only, random step-ins,
repeated reminders); 150 runs were planned and paused. Docker, Langfuse and OpenTelemetry export were not
tested or built.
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
Full report: [docs/REPORT.md](docs/REPORT.md). Six-minute demo: [docs/DEMO.md](docs/DEMO.md).

## Run it

    docker compose up

Then open http://localhost:3000, press **New run**, and pick a simulated model: no key needed.
(Docker has not been tested yet; the machine this was built on has none.)

Without Docker, in two terminals:

    cd backend && uv sync && uv run python ../scripts/dev.py
    cd frontend && npm ci && npm run build && npm start

The Experiments, Replay and Compare pages read from the database, and the database of finished runs is not in
git. To get them on a new machine, load the saved copy once, before the first start (a fresh `.devdb/` only):

    cd backend && uv run python ../scripts/demo_data.py load

(`demo_data.py export` makes that file from the machine that ran the experiments.)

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
- Three repeats per task. Small differences cannot be ruled out, only large ones.
- Version 2 and 3 settings were chosen after looking at earlier runs, on different tasks each time.
  Version 3's policy comes from fork-lab data on 24 moments, a small sample.
- Warden is not a defence against someone deliberately attacking it, and does not replace per-tool rules.
- Dollar figures are list-price equivalents. The free models used here bill nothing.

# Warden

A watchdog for teams of AI agents. Seven agents (a manager, two leads, four workers) research a question
together. Warden watches every step, notices when someone wanders off the goal, and steps in: a warning, a
new plan, a smaller budget, or a person. Then it measures whether stepping in helped, on 390 real runs with
paired statistics.

**[Watch it working (80 seconds)](docs/demo.mp4):** two real runs of one task, Warden off and on, side by side.

[![Two real runs of one task side by side: Warden off used 60,384 tokens and met 20% of the goal, Warden on used 40,291 and met 60%](docs/img/side-by-side-real.png)](docs/demo.mp4)

![The v4 experiment in the dashboard: Warden off, Warden on, and a plain cap, 30 real runs each](docs/img/experiment-v4.png)

## What is in the box

| Asked for | What is here | Where |
| --- | --- | --- |
| Agents, with LangGraph | A seven-agent team as one LangGraph graph, checkpointed in Postgres so any moment of a run can be forked and replayed | `backend/app/target_team/graph.py`, `backend/app/runner/manager.py` |
| LangChain | Chat models are opened through LangChain's `init_chat_model`, behind one guarded entry point (free-model check, spend cap, token accounting) | `backend/app/llm.py` |
| The watchdog | Plan gate, code-enforced budgets, free checks for loops and stalls, a drift detector per agent, an LLM judge, six kinds of step-in | `backend/app/warden/` |
| Evals in Langfuse | Tasks as a dataset, each experiment arm as a Langfuse experiment run with scores, the drift judge graded on a labelled dataset, every caught drift saved as a new test case, and a gate that fails a judge that got worse | `backend/app/evals/langfuse_evals.py` |
| Back end with APIs | FastAPI, 29 endpoints, live event stream (SSE), Postgres, Alembic | `backend/app/api/routes.py` |
| Front end | Next.js dashboard: overview, live run page, off and on side by side (live, or real runs played back), experiments, replay of real failures | `frontend/` |

## Run it

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node 20 or newer](https://nodejs.org).
Nothing else: no API key and no database to install. (Or use Docker; see below.)

    git clone https://github.com/YogyaChugh/warden.git
    cd warden
    ./start.sh

Then open http://localhost:3000. The first start takes a few minutes: it installs both halves, builds the
dashboard, creates a private Postgres in `.devdb/` and downloads a small embedding model (130 MB).
Ctrl+C stops everything. Tested on Linux; macOS should work the same way; on Windows use WSL.

**What to look at, in this order**

1. **Overview** says what Warden is and what the tests found.
2. **Side by side → Watch real runs.** Real runs recorded with a real model, one with Warden off and one with
   it on, played back at 8× speed on one screen. They come with the repo (`results/runs/`), so no key is needed.
3. **Experiments** has every test: `v2` to `v4` and `stress-v1`. These are the real results, read from `results/`.
4. **Side by side → Start both** runs a task live, twice, on a simulated team that gets stuck. Press
   **Plant a tempting document in both** to pull the agents off the goal. Simulated runs show how Warden
   works; their numbers are not results, and the page says so.
5. **Runs → New run** starts a single run. Open it to see the live team, the event feed, drift per agent,
   budgets and every step-in.
6. **Replay** scores real human-labelled failures from the Who&When dataset (needs its files; see below).

### Use a real model

Edit `.env` (created on the first start) and restart.

| You have | Put in `.env` |
| --- | --- |
| [OpenCode](https://opencode.ai), logged in (`opencode auth login`). Free; this is what every result here used | `WORKER_MODEL=opencode:subq-savant-1.4-free` and the same for `WARDEN_MODEL` |
| An OpenAI key | `WORKER_MODEL=openai:gpt-4o-mini`, the same for `WARDEN_MODEL`, `OPENAI_BASE_URL=https://api.openai.com/v1`, `OPENAI_API_KEY=...`, `FREE_MODELS_ONLY=false`, `DAILY_SPEND_CAP_USD=1` |

A paid model is refused until the last two are set, so nothing can spend money by accident. One run costs about
one cent at gpt-4o-mini's list price. Any other model needs a line in the price table in `backend/config/warden.yaml`.
The OpenAI path goes through the same LangChain code as the tests but has not been run with a paid key.

### Other ways to start it

Two terminals, which is all `start.sh` does:

    cd backend && uv sync && uv run python ../scripts/dev.py
    cd frontend && npm ci && npm run build && npm start

Docker: `docker compose up`, then open http://localhost:3000. Tested: the images build, the stack starts, the real runs
play back and a simulated run finishes. OpenCode models are not available inside Docker; use a key-based model there.

### Share it or host it

**A public link from your own machine, free, no account:**

    scripts/share.sh

It starts Warden, opens a Cloudflare quick tunnel and prints an `https://....trycloudflare.com` link that works for
as long as the command keeps running. Visitors see everything in this machine's database, including real runs, and
can start runs on the simulated team only.

**A hosted copy:** the `Dockerfile` at the top of the repo packs Postgres, the API and the dashboard into one
container behind one port (7860), for any host that runs a container with about 1 GB of memory. For a Hugging Face
Docker Space (a paid plan there since mid-2026): `scripts/deploy_space.sh https://huggingface.co/spaces/YOUR_NAME/warden`.
The container was built and run locally; it has not been run on a hosting service.

Neither has a sign-in, so do not give a shared or hosted copy a model key.

### Tests and experiments

    cd backend
    uv run pytest                                                            # 70 tests, simulated models, about a minute
    uv run python ../scripts/lab.py run NAME --arms off,on,cap_only --tasks tune --repeats 3
    uv run python ../scripts/lab.py run NAME --arms off,on,cap_only --tasks task_31,task_32 --bait 2   # stress test
    uv run python ../scripts/lab.py show NAME                                # the result as JSON
    uv run python ../scripts/lab.py forks NAME --repeats 3                   # replay caught moments with and without a step-in
    uv run python ../scripts/lab.py export NAME --tasks task_31              # save runs to results/runs/ to ship with the repo

Every command is listed at the top of `scripts/lab.py`. An experiment uses the models in `.env`, so with the
default simulated models it runs in seconds and is marked as simulated. The Replay page and `lab.py whowhen`
need the [Who&When](https://github.com/ag2ai/Agents_Failure_Attribution) files: point `WHOWHEN_DIR` at its
`Hand-Crafted` folder.

### Where things are

| Path | What |
| --- | --- |
| `backend/app/target_team/` | The seven agents and their LangGraph graph, the documents and the tasks |
| `backend/app/warden/` | The watchdog: detectors, judge, step-ins, and the drop-in for other graphs |
| `backend/app/runner/` | Starts runs, enforces budgets, stores and streams events |
| `backend/app/evals/` | Experiments, statistics, the fork lab, Langfuse evals, saved runs |
| `backend/app/api/routes.py` | The API |
| `backend/config/warden.yaml` | Every threshold and switch, with the reason next to it |
| `backend/tests/` | The tests, including a stand-in Langfuse server |
| `frontend/` | The dashboard |
| `results/` | Saved results of every real experiment, and a few whole real runs in `results/runs/` |
| `scripts/` | `dev.py` starts the API, `lab.py` runs experiments |
| `DECISIONS.md`, `docs/` | Why each choice was made, the full report, the spec, a demo script |

## The problem

A manager agent hands work to leads, who hand it to workers. Small misreadings compound. The team
keeps spending tokens on something nobody asked for, and nothing inside the team notices.

## What is measured

Whether Warden cuts wasted tokens without lowering the share of the goal that gets done, and does it for
fewer tokens than asking a judge at every step. It is compared against simple baselines: a plain
step-and-token cap, random step-ins, and repeating the goal every few steps.

## Results

<!-- results -->
Four versions of Warden were tested on 360 real runs, each on tasks it had not seen, with every target written
down before the run. All runs used one free model, so no money was spent.

- **Detection works.** With Warden off, its drift signal flagged 15 of 19 and 12 of 13 runs that wandered.
- **Goal completion held.** With Warden on, the team met the same share of each goal as with it off, at a
  watchdog cost of 2 to 3 percent of tokens from version 2 on.
- **A plain cap is the cheapest option on these tasks.** It reached the same goal completion for about 20 to 30
  percent fewer tokens, so Warden's step-ins have not yet shown a gain over it.
- **Under pressure Warden wasted the least** (5.2% against 8.1% off and 9.4% with a cap, in the stress test
  further down), a difference that needs more repeats to confirm.

| Test | Tasks | Goal met: off / Warden / cap | Tokens per run: off / Warden / cap | Warden's own cost |
| --- | --- | --- | --- | --- |
| v1 | 1 to 10 (30 runs each, off and on) | 84% / 86% / not run | 46,000 / 54,000 / not run | 16% |
| v2 | 11 to 20 (new, harder) | 79% / 77% / 78% | 49,700 / 46,000 / 34,600 | 2% |
| v3 | 21 to 30 (new) | 85% / 85% / 87% | 39,600 / 38,500 / 29,400 | 3% |
| v4 | 31 to 40 (new) | 78% / 81% / 81% | 42,800 / 39,900 / 32,900 | 2% |

The differences in goal met, wasted tokens and tokens per run are within chance (every corrected p-value is
above 0.4). Numbers: `results/main2.json`, `v2.json`, `v3.json`. An earlier first try
(`results/main_v1.json`) held agents to budgets they had guessed blind, which lowered goal completion;
that was fixed before the numbers above, and DECISIONS.md says what had been seen by then.

**What the numbers show**
- **Little to save on these tasks.** Without Warden only 3 to 6 percent of tokens are wasted, and the team already meets
  about 80 to 85 percent of each goal.
- **The alarm sees drift; the step-ins are where the gain is still to be found.** With Warden off, its drift
  signal flagged 15 of 19 and 12 of 13 runs that wandered, and it would also have acted on 3 of 11 and 7 of 17
  clean runs. The fork
  lab (`results/forks-v2.json`) replayed 24 real moments with and without a step-in, 18 pairs per type:

| Step-in | Rescued | Harmed | No change | Tokens |
| --- | --- | --- | --- | --- |
| Reminder | 2 | 2 | 14 | about the same |
| Re-plan | 3 | 1 | 14 | about the same |
| Restart the step | 2 | 5 | 11 | more |
| Cut the budget | 0 | 0 | 18 | 9,900 fewer |

- **The judge was improved between versions.** In v1 it confirmed 1 of 10 true drifts. It was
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

**Next:** the other four comparison methods (judge at every step, free checks only, random step-ins,
repeated reminders) are built and selectable; their 150 runs have not been run yet.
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
Full report: [docs/REPORT.md](docs/REPORT.md). Seven-minute demo: [docs/DEMO.md](docs/DEMO.md).

## Evals in Langfuse

Postgres stays the source of truth. Langfuse gets the same numbers, in the shape its own tools expect.
Put `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env` (a free Langfuse Cloud project is enough), then:

    cd backend
    uv run python ../scripts/lab.py langfuse v4          # a finished experiment: one Langfuse experiment run per arm
    uv run python ../scripts/lab.py langfuse-judge v2    # grade the drift judge; the name labels this run

| In Langfuse | What it holds |
| --- | --- |
| Dataset `warden-tasks` | The 40 tasks. The expected output is the answer key the agents never see |
| Experiment runs, such as `v4 · Warden on` | One item per task, scored on goal met, wasted tokens, tokens and overhead. Run-level scores carry the arm means and the paired, Holm-corrected p-values, so Langfuse shows the same verdict as the dashboard |
| Traces | One session per run: every model call (with tokens and list price), tool call and Warden decision |
| Dataset `warden-judge-probe` | Labelled steps for the judge: a document that helps, or one that only looks relevant |
| Dataset `warden-caught-drift` | Every drift the judge confirms in a live run becomes an item here, linked to its trace. Run `langfuse-judge NAME --dataset warden-caught-drift` to hold the next judge to them. The label is the judge's own until a person reviews it |

**A gate for the judge.** Before a changed judge prompt or model goes out, grade it and hold it to the last
accepted run on the same dataset:

    uv run python ../scripts/lab.py langfuse-gate baseline --accept                       # once: record the baseline
    uv run python ../scripts/lab.py langfuse-gate new-prompt                              # exit 1 if it got worse
    uv run python ../scripts/lab.py langfuse-gate new-prompt --dataset warden-caught-drift

The accepted baseline, run on Langfuse Cloud on 18 Dec with the real judge on all 160 labelled steps: it caught 78 of 80
off-goal steps (97.5%) and left 59 of 80 on-goal steps alone (74%).

The gate fails when sensitivity or specificity falls more than 5 points below that baseline in `results/judge-gate.json`,
and lists the cases the judge used to get right and now gets wrong. Both runs sit side by side in Langfuse.
So the loop closes: Warden catches a drift, the catch becomes a test, and the next judge has to pass it.

Run against a real Langfuse Cloud project: `stress-v1` was sent as three experiment runs with traces, and the judge
baseline above was recorded there. The automated tests use a stand-in server (`backend/tests/langfuse_stub.py`).

New experiments are sent when they finish. The experiment page also has a **Send to Langfuse** button.

## Built after the tests

The tests showed a reliable alarm and room to improve the step-ins. These four changes follow from that, in order. Each is tested
with the simulated model and **off by default**, so no number above changes. Only the first has been run with a
real model so far.

**First stress result (`stress-v1`, 18 Dec).** The same ten tasks as version 4, two tempting documents planted
in every run, one run per task and arm, 30 real runs. Saved in `results/stress-v1.json`.

| | Warden off | Warden on | Cap only |
| --- | --- | --- | --- |
| Goal met | 76% | 82% | 82% |
| Wasted tokens | 8.1% | 5.2% | 9.4% |
| Tokens per run | 41,455 | 34,935 | 29,513 |

Under pressure Warden wasted the least, and the plain cap did not reduce waste. With one run per task the
differences are not yet statistically significant (every Holm-corrected p is 1.0), so this is a direction to
confirm with more repeats. The cap remains the cheapest way to the same goal completion.

| Change | Why | How to measure it |
| --- | --- | --- |
| **Stress experiments** (`--bait N`, or "Bait" on the Experiments page) | On the easy tasks there was little to save. This plants N tempting, useless documents in every run of every arm, so every arm faces the same trap | `lab.py run stress --arms off,on,cap_only --tasks heldout --repeats 3 --bait 2` |
| **A step-in that removes nothing** (`refocus: true` in `config/warden.yaml`) | In the fork lab, reminders, restarts and rollbacks changed little. `refocus` only re-orders the documents left to read, best fit to the goal first, and tells the lead | `lab.py forks NAME` replays caught moments with and without it and reports rescued and harmed |
| **A stricter judge** (`judge_votes: 2`, or `--judge-model`) | 4 to 6 of 10 on-goal steps were called drift. With votes, drift needs every vote. A judge from another model family may not share the worker's blind spots | `lab.py langfuse-gate two-votes --votes 2` holds it to the accepted baseline |
| **A drop-in for any LangGraph graph** (`app/warden/dropin.py`) | Warden was wired into one team. `Watch` wraps any compiled graph's stream | See below |

    from app.warden.dropin import Watch

    watch = Watch(goal="Why are engineers leaving?", judge_model="openai:gpt-4o-mini")
    async for node, update, finding in watch.astream(graph, inputs):
        if finding.off_goal:
            print(node, finding.reason)      # by default the stream also stops here

The drop-in watches and stops. It does not rewrite another graph's state, because it cannot know how.

## Limits

- The documents and tasks are made up. Results say nothing about other kinds of work.
- The tasks are short and the model is good at them, so there is little goal completion left to gain.
- The worker and the judge are the same free model, so they may share blind spots.
- Three repeats per task. Small differences cannot be ruled out, only large ones.
- Version 2 and 3 settings were chosen after looking at earlier runs, on different tasks each time.
  Version 3's policy comes from fork-lab data on 24 moments, a small sample.
- Warden is not a defence against someone deliberately attacking it, and does not replace per-tool rules.
- Dollar figures are list-price equivalents. The free models used here bill nothing.

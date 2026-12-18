# The demo (about seven minutes)

Before: run `./start.sh` and open the experiment named v4 and the Replay page in tabs.
The simulated team works with no network. Real runs take several minutes, so use finished ones.

1. **The problem (30 s).** Teams of agents drift and nothing inside the team notices. Warden watches and steps in.
2. **Off and on, side by side (90 s).** The **Side by side** page. First **Watch** a real pair: two real runs of
   one task, Warden off and on, played back at 8× speed. Then, to show it live: "Simulated team that gets
   stuck", Start both. Say it is simulated. The left run repeats itself until the hard limit; on the right a free check spots the
   loop and Warden cuts the budget. Read the line at the top out loud, both halves of it: in this simulation
   Warden saves most of the tokens and the shorter run also meets less of the goal. That trade is what the real
   experiments measure. The left column lists what Warden would have done while switched off.
3. **A real run (60 s).** Open a finished real run from the Runs page: the agent tree, the event feed, the drift
   line, and a step-in with its receipt (evidence, model, cost).
4. **The result (90 s).** The experiment page for v4, then v3 and v2: three rows each, nothing separates, and a
   plain cap uses a fifth to a third fewer tokens. Say it plainly: the alarm works, and the cap is the cheapest option here.
5. **Why (90 s).** The "Rescue and harm" section: the same moment replayed with and without a step-in.
   Reminders and re-plans rarely change the outcome, restarts hurt, a budget cut only saves tokens.
   Then the judge: it missed 9 of 10 true drifts in v1, and the fix.
6. **Langfuse (45 s).** The same experiment in Langfuse: the `warden-tasks` dataset, the three runs of v4 side by
   side with their scores, one trace opened to show model calls and Warden's decisions, and the
   `warden-caught-drift` dataset: every catch becomes a test for the next judge. Then run
   `lab.py langfuse-gate demo` in a terminal: it grades the judge and passes or fails against the baseline.
7. **Limits (30 s).** Made-up documents, one free model for everything, three repeats, easy tasks.

**The night before:** put Langfuse keys in `.env`, then `uv run python ../scripts/lab.py langfuse v4` (and v3, v2)
and `uv run python ../scripts/lab.py langfuse-gate baseline --accept` (this grades the judge and records the baseline). Open the links it prints and keep the tabs.

**If anything fails**, open a finished run and press Replay. It is labelled as a replay; say so.

## Questions to be ready for

| Question | Where the answer is |
| --- | --- |
| Why did it not help? | README, Results: little waste to save, and reminders change nothing |
| Did you tune it on the test? | DECISIONS.md: what was chosen, on which tasks, and what had been seen |
| Why not stop here, with the first version? | The first version made the team worse; DECISIONS.md |
| Why not a judge at every step? | Not run. Say so |
| Where is LangGraph? LangChain? | `target_team/graph.py`: one graph, a node per agent, Postgres checkpoints, forks start from a checkpoint. `llm.py`: models through `init_chat_model` |
| How do you use Langfuse for evals? | Dataset of tasks with the answer key, one experiment run per arm with scores, the judge graded on a labelled dataset, caught drifts saved as test cases |
| So was the project a failure? | The system works and the measurement is sound. It showed a plain cap is as good on this team, and why: the alarm is right, the step-ins change nothing. That is what an eval is for |
| What would you do next? | Four things are already built, all off by default: a stress test that plants bait in every arm, a step-in that only re-orders the reading list, a judge that needs two votes, and a drop-in for any LangGraph graph. README, "Built after the tests". Only the stress test has real numbers: 30 runs, Warden wasted least (5% against 8% and 9%), nothing significant. Say plainly the other three are unmeasured |
| Is the data made up? | The company documents are. The Replay page uses real human-labelled failures |
| What did you build, and what did agents build? | DECISIONS.md and the commit history |

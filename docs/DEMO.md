# The six-minute demo

Before: start both servers, run one simulated stuck run (New run, "Simulated team that gets stuck"), and
open the main experiment in a second tab. Everything below works with no network.

1. **The problem (30 s).** Teams of agents drift, and nothing inside the team notices.
2. **Off and on, side by side (90 s).** The simulated stuck team, Warden off and then on. Say it is
   simulated. Off runs into the hard limit. On, a free check spots the loop.
3. **Chaos (90 s).** Start a real run and press Chaos before the first search. A real run takes several
   minutes, so talk over it or open a finished one. If nothing catches the bait, say so.
4. **The result (90 s).** The experiment page and the table in the README: no clear gain.
5. **Why (60 s).** The alarm saw the drift; the judge dismissed 9 of 10 true cases. That is the finding.
6. **Limits (30 s).** Made-up documents, one model, a small sample, tasks already hard to improve on.

**If anything fails**, open a finished run and press Replay. It is labelled as a replay; say so.

## Questions to be ready for

| Question | Where the answer is |
| --- | --- |
| Why did it not help? | README, Results, and DECISIONS.md |
| Did you tune it on the test? | DECISIONS.md: what was fixed, when, and what had been seen by then |
| Is the data made up? | Yes, the company documents are written for this project |
| What did you build, and what did agents build? | DECISIONS.md and the commit history |

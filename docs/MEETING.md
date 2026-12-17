# For the meeting: what to say whichever way v5 goes

## The one-minute version
I built Warden, a watchdog for a manager, two leads and four workers, with free checks first, a cheap statistical
alarm second, an LLM judge third and step-ins last. I then tested it as hard as I could: 360 real runs over four
versions, comparisons written down before each run, and a plain budget cap as the control. Across v1 to v4 Warden
did not beat the cap. The cap used 20 to 30 percent fewer tokens at the same goal-met rate. The alarm itself
works: it flags drift in 15 of 19 and 12 of 13 drifting runs. Step-ins rarely change the outcome. The honest
reason is that this team seldom drifts (3 to 6 percent of tokens), so there was little to save. v5 plants the drift
to ask: when drift is certain, does Warden help?

## If v5 passes
"With drift planted in every run, Warden cut wasted tokens by X (corrected p = P) and goal met moved by Y points.
This is a stress test, not natural behaviour, and it is the fifth test, so I would repeat it on tasks I have not
seen before relying on it." Do not say it "works". Say what was measured.

## If v5 does not pass
"Even with drift certain, Warden did not beat the plain cap. Here is the table. The step-ins are the weak part:
the fork lab showed a reminder rescues 2 and harms 2 of 18 runs. The most useful thing the project produced is
the harness that shows this cheaply. Next I would test the step-ins on a team that drifts more, with a worker
model that is not the same as the judge."

## Likely questions
- **Why does the judge catch drift but the outcome does not change?** By the time the alarm fires the right
  documents are mostly already read, and the cheapest action (cut the budget) saves tokens but cannot add facts.
- **Why a plain cap as the control?** It is the cheapest thing a team would do anyway. A watchdog has to beat it.
- **Why not tune until it wins?** Four earlier tests changed one thing at a time and every change was declared
  before the run. A result tuned afterwards would not be a result.
- **Is the made-up corpus a problem?** Yes, see Limits in the README. It makes the facts checkable.
- **Same model for worker and judge?** A known limit. The judge audit (27 of 28 off-goal documents caught, fooled
  0 of 39) was done on this model only.
- **What would you do with another week?** A team that drifts naturally, a different judge model, more tasks so
  that modest effects can be told from noise (ten tasks can only show large ones).

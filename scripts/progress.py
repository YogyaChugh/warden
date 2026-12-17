"""Prints how an experiment is going:  python scripts/progress.py NAME  (needs the dev database to be up)."""
import sys

import pgserver
import psycopg

pg = pgserver.get_server(__file__.rsplit("/", 2)[0] + "/.devdb", cleanup_mode=None)
with psycopg.connect(pg.get_uri()) as c:
    q = "from experiment_runs x join runs r on r.id=x.run_id join experiments e on e.id=x.experiment_id where e.name=%s"
    for r in c.execute("select x.arm, r.status, count(*), round(avg(r.goal_completion)::numeric, 3) " + q + " group by 1, 2 order by 1, 2", (sys.argv[1],)):
        print(*r)
    print("events in the last minute:", c.execute("select count(*) from events where ts > now() - interval '1 minute'").fetchone()[0])

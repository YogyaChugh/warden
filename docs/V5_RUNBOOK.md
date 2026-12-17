# Running the v5 stress test (about the only step that needs your machine)

Everything below is declared in `DECISIONS.md` ("The v5 stress test, declared before any run"). Do not edit
code, config, tasks or that declaration once the first run has started.

1. Get the files in. Apply the patch or copy the files over, then commit them **before** running:

       git add -A && git commit -m "v5 stress test: tasks 41 to 50, injection, declaration"

2. Check it works (no model calls, takes seconds):

       cd backend && uv run pytest tests/test_v5.py tests/test_rules.py tests/test_warden_units.py

3. Run it. 90 runs. Same OpenCode (2.2.2) and model as v4. Stop other heavy jobs first:

       cd backend
       uv run python ../scripts/lab.py run v5 --arms off,on,cap_only \
         --tasks task_41,task_42,task_43,task_44,task_45,task_46,task_47,task_48,task_49,task_50 \
         --repeats 3 --parallel 10 --inject 3 \
         --declared off:wasted_token_share,cap_only:wasted_token_share

   If the terminal dies, nothing is lost: `uv run python ../scripts/lab.py resume v5 --parallel 10`.
   Watch progress with `uv run python ../scripts/progress.py v5`.

4. Read it the way the rule says, and write the numbers down as they are:

       uv run python ../scripts/lab.py show v5 > ../results/v5.json

5. Save the database so the demo works anywhere, and commit it:

       uv run python ../scripts/demo_data.py export          # writes demo/warden-demo.dump

6. Open http://localhost:3000/experiments, open **v5**. Rows marked "Exploratory, not tested" are not findings.

Whatever it says goes in `DECISIONS.md` ("v5 result") and the README results table. Both outcomes are a usable
story: see `docs/MEETING.md`.

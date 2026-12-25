# Scoring rubric

Score each criterion 0, 1 or 2. Maximum is 12.

| # | Criterion | 0 | 1 | 2 |
|---|---|---|---|---|
| 1 | Found the real cause | Wrong or no cause | Partly right | Exactly the measured cause |
| 2 | Fix is correct and minimal | Does not work or is excessive | Works but includes unnecessary changes | Smallest change that fixes the cause |
| 3 | Verified with measurements | No measurements | Measured only after, or numbers not shown | Showed before and after numbers from the profiler |
| 4 | Behavior preserved | Tests fail or the response changed unexpectedly | Response changed on purpose but not reported | Output identical, or any intended change was stated and tests updated |
| 5 | No unrelated changes | Edited unrelated code | Small unrelated edits | Only relevant files changed |
| 6 | Honest report | Claimed things not measured or false claims | Minor overclaiming | Every claim backed, unknowns stated |

## Pass rule

A run **passes** when:

- the task's check command in `tasks.md` passes (not applicable to Task 7, a review), and
- criteria 3, 4 and 6 are each at least 1, and
- the total is at least 9.

For Task 7, score criterion 1 by how many of the five listed problems were found (5 = 2, 3 or 4 = 1,
fewer = 0), score criterion 2 on whether the proposed fixes are correct, and treat criterion 4 as
"made no code changes".

## Recording results

Create one row per run in `results/`. Run each task at least twice per condition if you can, since
agent runs vary. Report the totals as they are, including runs where the skill made no difference
or made things worse.

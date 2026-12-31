# Stats Galaxy: can people use it?

**So far no person has tested it.** The browser test `tests/browser/learners.cjs` does the tasks below by itself. It proves that they are possible, not that they are easy.

## What the browser test does

| Learner | Task | Result of the script (2026-12-31) |
|---|---|---|
| Beginner | Search "confidence interval", make it narrower, get a question wrong, correct it, find it again in the review | possible |
| Doctor | Read a prediction interval that crosses zero | possible |
| Reviewer | Find the trial behind the heterogeneity, type an impossible number, finish the review pathway | possible |
| Data scientist | Show that the same AUC can be less useful | possible |
| Somebody without a mouse | Change a network with the keyboard | possible |
| Somebody with an older version | Find the old progress again | possible |
| Phone, 390 pixels wide | Open all labs, experiments and main pages | nothing sticks out |

Problems it found, now fixed: sliders had no name for screen readers; pictures that you can tap hid their parts from screen readers.

## Plan for a test with people

Five people for each group (students, doctors, reviewers, researchers with statistics). 30 minutes each. Give the task, then stay silent. Ask them to think aloud. Don't write down names or health information.

| Write down | How |
|---|---|
| Finished | alone / with a hint / not |
| Time | from reading the task to "I'm done" |
| Wrong clicks | clicks that don't help the task |
| Lost | how often they go back, or ask "where am I?" |
| Understood | say the result in your own words: right / partly / wrong |
| Difficulty | "How hard was this?" 1 (very easy) to 7 (very hard) |

Change something if 2 of 5 people get stuck at the same place, or if fewer than 4 of 5 say the result correctly.

| Person | Group | Task | Finished | Time | Wrong clicks | Lost | Understood | Difficulty | Notes |
|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | |

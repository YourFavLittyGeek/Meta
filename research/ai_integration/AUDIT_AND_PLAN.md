# The AI in DALIL: audit and plan

Based on reading the code and running the app with the example library. "Tested" means I ran it. The AI was replaced by a stand-in that records what it is sent, so **the quality of real AI answers was not tested**.

## Short answer

- **The three modes are real, but they look fake.** Their effect is one small box in the side panel. "Work with me" is greyed out without an AI, and only a tooltip says why.
- **The advice is not AI.** It comes from fixed rules. That is good (it never invents, and works offline), but the page does not say so.
- **The AI cannot see your screen.** It gets the name of the page, not the paper you have open or what you just chose.
- **Nothing comes to you.** There is no pop-up and no unread mark.

**Recommendation:** add a small floating eye that shows the rule-based warnings as they happen, and opens Ask DALIL with that warning already loaded. Use the AI to explain, not to decide what to warn about.

## What each part really does

| Part | Real? | What it does | Limit |
|---|---|---|---|
| Quiet | Yes, tested | Hides all advice | |
| Advice | Yes, tested | About 30 rules check the protocol, search, values, bias and analysis. The four example projects got 5 to 7 tips each | Rules only, no AI |
| Work with me | Yes, tested | Reads new PDFs, drafts values and risk of bias. It started by itself in the one example project that had papers left | Nothing to do in the other three, and it does not say so |
| Ask DALIL | Yes, tested up to the AI | Answers from project facts, and suggests 14 kinds of action that you approve | Waits for you. The answer arrives all at once |
| AI look at the whole review | Yes, read in code | Finds weak spots, and keeps only remarks backed by project facts | Hidden in Final check, starts only by button |

These safeguards are good and should stay: the AI never includes or excludes a paper, values need a quote found in the PDF, and two-reviewer projects get no drafts.

## Problems found

| # | Problem | Evidence |
|---|---|---|
| 1 | **It does not know which paper is open.** Asked "Should I include the paper I am looking at?" on Screening, the AI was told only "The reviewer is on the page: Screening" | `Assistant.tsx:59` sends the item only on Extraction; `assistant.py:119,125` |
| 2 | **Chat and advice disagree.** The panel showed the must-fix tip "1 pair of papers may be the same study". The chat prompt did not contain it, so "What should I do next?" can miss it | Checks are added only once there are full-text papers, `assistant.py:114` |
| 3 | **Advice is easy to miss.** In a window 1100 px wide it starts 1,253 px down, below the 800 px window; a small "tips" button appears only if a tip belongs to this page. On the Ask tab it is hidden | `Workspace.tsx:152`, `style.css:611` |
| 4 | **Tips do not follow the page.** On Screening, the first tip was about Search | `Advice.tsx`, first tip falls back to any page |
| 5 | **It does not react to what you do.** Tips reload after a saved change, not when you open a paper or fill in a form | `useAdvice` in `Advice.tsx` |
| 6 | **"Ready" can be wrong.** With the local AI chosen but not running, DALIL says it is ready and accepts "Work with me". The chat then fails with "The local AI is not running" | `config.py:178` |
| 7 | **All advice disappears while the AI works**, including must-fix warnings | `advice.py:248` |
| 8 | **Two separate permissions** for the online AI: the chat asks per browser session, the papers once per project | `Assistant.tsx:31`, `advice.py` `may_send` |
| 9 | **No help outside a project**: Start, My papers and the library map have no assistant | The panel exists only in `Workspace.tsx` |

## The floating eye

A small version of the iris, in the lower right corner of every project page.

| State | Looks like | When |
|---|---|---|
| Calm | Small, still | Nothing to say |
| Has advice | Amber dot with a number | New tips for this page |
| Warning | Red ring, short pop-up | Something would make the review wrong |
| Working | Slow turning | The AI is reading |
| Off | Grey, says "Set up the AI" | No AI, or it is not running. Rule warnings still work |

**Pop-up:** one sentence, the reason, and three buttons: *Do it*, *Tell me more*, *Not now*.
**Click on the eye, or Tell me more:** opens Ask DALIL with the full text of the advice, and the AI explains it for this project. Without an AI, the reason and the lesson are shown.

### So that it does not become annoying

- Only must-fix warnings pop up by themselves. Everything else just changes the number.
- One pop-up at a time, and none while you type.
- The same tip never pops up twice in a day. *Not now* and *Don't show again* already exist and are kept.
- Quiet mode: no pop-ups at all.

### So that it does not bias the review

- On Screening it never says include or exclude by itself. After a decision it may point out a conflict with your own rules.
- With two independent reviewers it speaks only about the process, never about a paper.
- It never recommends a method because of its result.

### What it would say

| You do this | It says | Source |
|---|---|---|
| Exclude a paper without a reason | "PRISMA needs a reason for this one" | Rule |
| Include a cohort study when your rule says randomised trials only | "This does not fit your rule. Keep it anyway?" | Rule, after your decision |
| Change the protocol after screening began | "40 papers were judged by the old rule. Look at them again?" | Rule |
| Confirm an SD that looks like a standard error | "This is much smaller than in the other studies" | Existing number check |
| Choose fixed effect with I² of 70% | "The studies differ too much for this model" | Existing rule, shown before you run it |
| Finish a stage | "Done. Next: 12 papers need a PDF" | Existing stage data |
| Pause on a difficult paper | Only the number changes: "I can show what the paper says about your rules" | AI, only if you click |

## Plan

**1. Make it visible.** Floating eye, pop-up, and a click that opens Ask DALIL. Uses the advice that exists, so it works without an AI. Fixes 3 and 4, and the unclear modes.

**2. Let it see.** Each page reports what is open and chosen: paper, filter, form values, last decision. The chat gets this and the same advice as the panel. Fixes 1 and 2. For an online AI, the text of the open paper is sent only with permission.

**3. Let it react.** A quick rule check after each decision or form change, returning at most one warning. Keep must-fix warnings while the AI works. Fixes 5 and 7.

**4. Make it honest and smooth.** Check that the AI really answers before saying "ready", one permission instead of two, and answers that appear word by word. Fixes 6 and 8.

**5. Let the AI think ahead.** In "Work with me" only: run the existing whole-review check when a stage is finished, and show its remarks in the eye. Then add the eye outside projects (9).

Phases 1 and 2 come first: they solve most of what feels passive, and need no better AI. AI remarks come last because a small local model can take minutes and be wrong.

**How to know it works:** every must-fix warning is visible without scrolling at 1100 px; asking about "this paper" names the right one on every page; no pop-up in Quiet mode; and no include or exclude hint before a decision.

## What was built

All five phases are in the app. The three open decisions were taken as recommended: only must-fix warnings open by themselves, the abstract of the open paper goes to an online AI only after one agreement for each project, and phases 1 and 2 came first.

| Phase | Built | Where |
|---|---|---|
| 1 | The floating eye with its five states, the pop-up, and the way into Ask DALIL. The modes say what they do, or why one is not available | `Eye.tsx`, `Advice.tsx` |
| 2 | The chat gets the open paper and its abstract, the filter, unsaved choices, marked text, the last decision, and the advice of the page. A line above the box says what it sees | `seen.ts`, `web/screen.py`, `web/assistant.py` |
| 3 | A check right after each decision and each change to an analysis. Must-fix warnings stay while the AI works. A finished stage names the next one | `web/screen.py`, `web/advice.py` |
| 4 | “Ready” means that the local AI answers. One agreement, which can be taken back. Answers appear word by word | `web/assistant.py`, `pipeline/screener.py` |
| 5 | In “Work with me”, the AI reads through the review once after each finished stage from Screening on. The eye also shows outside projects | `web/drafts.py`, `web/autopilot.py` |

### What differs from the plan

- **No warning for an exclusion without a reason.** On abstracts PRISMA asks for no reason, so the warning would be wrong. On full texts DALIL already refuses to save without one.
- **The fixed-effect advice does not open by itself.** It raises the number and stands in the form, because a protocol may have planned that model.
- **The rules after a decision read only titles, years and retraction notes,** so that they are almost never wrong. A cohort study that hides it in the abstract is not noticed.
- **A verdict is also removed by code.** Before a decision, sentences like “exclude this paper” are taken out of the answer, because a model can ignore its instructions. An unusual wording can still get through.
- **An online AI is not tested ahead,** because that would contact the service unasked. A refused key is remembered until it works again.

### Not checked

The quality of real answers. The tests use a stand-in model. A small local model can still answer badly, or slowly.

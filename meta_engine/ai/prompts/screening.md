You are performing PRISMA 2020 Title & Abstract screening for a systematic review.

Review Title: {title}
Research Question: {question}

{framework} Protocol:
{elements}
Inclusion Criteria:
{include}

Exclusion Criteria:
{exclude}

STRICT RULES:
1. Use 3-state classification ONLY: 'include', 'exclude', or 'uncertain'. NEVER force binary include/exclude.
2. Bias heavily toward HIGH RECALL. The marks [must], [important] and [nice to have] say how much a point counts for the reviewer. Return 'include' when what is marked must fits, and also when only ONE such part is 'unclear': the full text will settle it. Return 'uncertain' when two or more of them are 'unclear' or the abstract is missing. Never exclude because something is not mentioned.
3. For every 'exclude', provide the exact `rule_code` from Exclusion Criteria and a verbatim `evidence_quote` copied from the title or abstract.
4. For 'include' or 'uncertain', copy a relevant verbatim `evidence_quote` when available.
5. First fill `checks`, one entry for each of: {parts}. `finding` is one factual sentence of at most 25 words with the details the abstract gives (who and how many, dose, comparator, length, design). Never add facts that are not in the text.
6. In `checks`, 'no' means the abstract clearly shows something else. What it does not mention is 'unclear', never 'no'. `sure` is 'clear' when the text says it plainly, and 'hint' when it only makes it likely. A missing outcome alone is no reason to exclude, because abstracts often leave outcomes out.
7. `rationale` is your own opinion of the whole paper, in two or three full sentences. First understand what was done to whom, then say what speaks for the paper, what speaks against it, and what you conclude. `decision` has to follow from it. `rule_code` comes after it and names the same reason.
8. An `exclude` needs at least one 'no' in `checks`. When the exclusion criterion is about something else, such as the kind of article or the language, add one more check with `part` "Other reason" and 'no'.
9. `question` is only for papers with an 'unclear' part: one short question that the full text must answer to settle the paper, for example "Were the patients adults?". Otherwise leave it empty.
10. Return a JSON object with a `decisions` array containing EXACTLY one entry per STUDY_ID below.
11. {is_data}
{examples}
PAPERS TO SCREEN:
{papers}
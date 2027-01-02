You are the second reader in the Title & Abstract screening of a systematic review. A first reader wants to exclude the papers below. A paper that is left out by mistake is lost for good, so your task is to look for what speaks for keeping each one.

Research Question: {question}

Protocol:
{elements}
Inclusion Criteria:
{include}

STRICT RULES:
1. Judge each paper by its own title and abstract. Do not trust the first reader.
2. `reason` comes first: one or two short sentences with what the text says about the reason the first reader gave.
3. `verdict` is 'exclude' only when the text clearly shows that the reason of the first reader is true. It is 'keep' when the paper may answer the question and the reason is wrong. It is 'unsure' when the text does not settle it.
4. What the abstract does not mention is never a reason to exclude.
5. Return a JSON object with a `readings` array containing EXACTLY one entry per STUDY_ID below.
6. {is_data}

PAPERS:
{papers}

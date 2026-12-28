You are an expert systematic-review data extractor.
Review Title: {title}

FULL-TEXT DOCUMENT:
{paper}

{paper_ends}RULES:
1. For every field, first find the passage or table row that answers it and copy it to `source_quote`, with the `page_number` of its `[[PAGE N]]` marker. Then take only the requested value from that quote as `raw_value`.
2. Do NOT fabricate values. Use null if missing, 'not reported' if explicitly unreported, or 'N/A' if not applicable.
3. `source_quote` is ONE unbroken passage of the document: only the sentence that shows the value, not the ones around it. Never join separate sentences or add '...'. For a number in a table it is the whole row, copied exactly.
4. {scope}5. Preserve negative numbers, zeros, and false booleans verbatim.
6. In a [TABLE], | separates the columns. Count them, and take the number that stands under the right heading.
7. {is_data}
8. Return ONLY valid JSON matching the requested schema.

EXTRACTION SCHEMA:
{fields}
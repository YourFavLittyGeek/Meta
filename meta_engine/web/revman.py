"""RevMan 5 review files (.rm5), read and written, so that a Cochrane review made in RevMan can go on in Murph and back.

A .rm5 file is XML. What Murph reads from it: the included, excluded, awaiting and ongoing studies with their main
reference, the reasons for exclusion, and the data of every outcome in Analyses: events and totals (DICH_DATA), means,
SDs and totals (CONT_DATA), and estimates with their SE (IV_DATA, generic inverse variance). Each outcome becomes a table
that the import reads like a spreadsheet. RevMan's risk of bias tables use its first tool (RoB 1), which Murph does not
have, so they are left out and said.

What Murph writes: the included studies with their reference, and one comparison with an outcome for the newest analysis
of each outcome, with the numbers it used. It follows the layout of RevMan 5.4's files. It has not been opened in RevMan itself here,
so the app says to check it there.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any
from xml.etree import ElementTree as ET

from meta_engine import __version__
from meta_engine.analysis.forest_table import side_words
from meta_engine.analysis.models import EffectMeasure, MetaAnalysisResult, OutcomeType

_MOST = 30_000_000  # bytes


def _text(node: ET.Element | None) -> str:
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def _number(value: str | None) -> str:
    if value is None or value.strip() == "":
        return ""
    try:
        x = float(value)
    except ValueError:
        return ""
    return (str(int(x)) if x.is_integer() and abs(x) < 1e15 else repr(x)) if math.isfinite(x) else ""


def parse(body: bytes) -> ET.Element:
    if len(body) > _MOST:
        raise ValueError("This RevMan file is too large to read here.")
    if body[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in body[:200]:  # UTF-16, whose parts the check below could not see
        raise ValueError("Save this RevMan file again as UTF-8, the way RevMan 5 saves it.")
    if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
        raise ValueError("This RevMan file holds parts that Murph does not open. Save it again from RevMan.")
    root = ET.fromstring(body)
    if root.tag != "COCHRANE_REVIEW":
        raise ValueError("This is not a RevMan 5 review file.")
    return root


def tables(body: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """The studies, and the data of each outcome, as tables of rows. Also what was left out, in words."""
    root = parse(body)
    names: dict[str, str] = {}
    studies: list[list[str]] = []
    reasons = {e.get("STUDY_ID", ""): _text(e.find("REASON_FOR_EXCLUSION")) for e in root.iter("EXCLUDED_CHAR")}
    for group, decision in (("INCLUDED_STUDIES", "Included"), ("EXCLUDED_STUDIES", "Excluded"), ("AWAITING_STUDIES", "Not decided yet"), ("ONGOING_STUDIES", "Not decided yet")):
        for part in root.iter(group):
            for study in part.iter("STUDY"):
                sid, name = study.get("ID", ""), (study.get("NAME") or "").strip()
                names[sid] = name or sid
                ref = next((r for r in study.iter("REFERENCE") if r.get("PRIMARY") == "YES"), None)
                ref = ref if ref is not None else study.find("REFERENCE")
                ids = {i.get("TYPE", "").upper(): i.get("VALUE", "") for i in (ref.iter("IDENTIFIER") if ref is not None else [])}
                studies.append([
                    names[sid], study.get("YEAR") or _text(ref.find("YR") if ref is not None else None), _text(ref.find("TI") if ref is not None else None),
                    _text(ref.find("AU") if ref is not None else None), _text(ref.find("SO") if ref is not None else None), ids.get("DOI", ""), ids.get("PUBMED", ""),
                    decision, reasons.get(sid, "") if decision == "Excluded" else "",
                ])
    found: list[dict[str, Any]] = []
    if studies:
        found.append({"name": "Studies", "rows": [["Study", "Year", "Title", "Authors", "Journal", "DOI", "PMID", "Full-text decision", "Reason for exclusion"], *studies]})
    left: list[str] = []
    # an outcome of the same name in two comparisons is two outcomes: otherwise their studies would be pooled together
    titles = [_text(o.find("NAME")) or "Outcome" for c in root.iter("COMPARISON") for o in c if o.tag in ("DICH_OUTCOME", "CONT_OUTCOME", "IV_OUTCOME")]
    shared = {t.lower() for t in titles if sum(x.lower() == t.lower() for x in titles) > 1}
    kinds = {"O": "O − E and variance data", "IPD": "individual patient data", "OTHER": "other data"}
    for number, comparison in enumerate(root.iter("COMPARISON"), start=1):
        compared = _text(comparison.find("NAME"))
        for outcome in comparison:
            kind = outcome.tag
            if kind not in ("DICH_OUTCOME", "CONT_OUTCOME", "IV_OUTCOME"):
                if kind.endswith("_OUTCOME"):
                    left.append(f"{_text(outcome.find('NAME')) or 'An outcome'} ({kinds.get(kind.split('_')[0], 'data of a kind')}, which Murph does not read from RevMan)")
                continue
            title = _text(outcome.find("NAME")) or "Outcome"
            # the words of a comparison name the groups, which the import would take for groups: its number, and its name on the table
            label = re.sub(r"[:;]", " ", f"{title}, set {number}" if title.lower() in shared else title)
            rows: list[list[str]] = []
            for subgroup in [outcome, *outcome.findall("./*")]:
                if subgroup is not outcome and not subgroup.tag.endswith("_SUBGROUP"):
                    continue
                sub_name = _text(subgroup.find("NAME")) if subgroup is not outcome else ""
                for data in subgroup.findall(kind.replace("OUTCOME", "DATA")):
                    who = names.get(data.get("STUDY_ID", ""), data.get("STUDY_ID", ""))
                    if kind == "DICH_OUTCOME":
                        values = [data.get(k) for k in ("EVENTS_1", "TOTAL_1", "EVENTS_2", "TOTAL_2")]
                    elif kind == "CONT_OUTCOME":
                        values = [data.get(k) for k in ("MEAN_1", "SD_1", "TOTAL_1", "MEAN_2", "SD_2", "TOTAL_2")]
                    else:
                        size, se = data.get("EFFECT_SIZE"), data.get("SE")
                        log = outcome.get("LOG_DATA", "").upper() == "YES" or outcome.get("EFFECT_MEASURE", "").upper() in ("OR", "RR", "HR", "PETO_OR")
                        if log and _number(size) and abs(float(size)) > 700:
                            left.append(f"the result of {who} in {title}, which is too large to be a log ratio")
                            continue
                        values = [repr(math.exp(float(size))) if log and _number(size) else size, se]
                    rows.append([who, sub_name, *(_number(v) for v in values)])
            if not rows:
                continue
            if subgrouped := any(r[1] for r in rows):
                left.append(f"the subgroups of {title}, which are in their own column: give them to the studies in extraction to use them")
            heads = {
                "DICH_OUTCOME": [f"{label}: events, treatment", f"{label}: total, treatment", f"{label}: events, control", f"{label}: total, control"],
                "CONT_OUTCOME": [f"{label}: mean, treatment", f"{label}: SD, treatment", f"{label}: N, treatment", f"{label}: mean, control", f"{label}: SD, control", f"{label}: N, control"],
                "IV_OUTCOME": [f"{label}: estimate", f"{label}: SE"],
            }[kind]
            if not subgrouped:
                rows = [[r[0], *r[2:]] for r in rows]
            found.append({"name": f"{compared}: {title}"[:80] or title, "rows": [["Study", *(["Subgroup"] if subgrouped else []), *heads], *rows]})
    if any(True for _ in root.iter("QUALITY_ITEM")):
        left.append("the risk of bias tables, which RevMan 5 keeps for its first tool (RoB 1). Murph has RoB 2 and other tools: judge the studies again there")
    return found, left


# --- Writing ------------------------------------------------------------------------------------

_KIND = {OutcomeType.BINARY: "DICH", OutcomeType.CONTINUOUS: "CONT"}
_MEASURES = {EffectMeasure.OR: "OR", EffectMeasure.RR: "RR", EffectMeasure.RD: "RD", EffectMeasure.MD: "MD", EffectMeasure.SMD: "SMD", EffectMeasure.HEDGES_G: "SMD", EffectMeasure.HR: "HR"}


def _sid(label: str, used: set[str]) -> str:
    base = "STD-" + (re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-") or "study")
    sid, n = base, 1
    while sid in used:
        n += 1
        sid = f"{base}-{n}"
    used.add(sid)
    return sid


def write(title: str, results: list[MetaAnalysisResult], references: dict[str, dict[str, str]], better: dict[str, str | None] | None = None) -> bytes:
    """A RevMan 5 file with the included studies and the newest analysis of each outcome. `references`: by label, title, authors, journal, year and DOI. `better`: by analysis id, whether more of the outcome is good."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S +0000")
    root = ET.Element("COCHRANE_REVIEW", {
        "DESCRIPTION": f"Made with Murph {__version__}", "DOI": "", "GROUP_ID": "", "ID": "", "MERGED_FROM": "", "MODIFIED": now, "MODIFIED_BY": "Murph",
        "NOTES": "", "NOTES_MODIFIED": "", "REVIEW_NO": "", "REVMAN_SUB_VERSION": "5.4.1", "REVMAN_VERSION": "5", "SPLIT_FROM": "", "STAGE": "R", "STATUS": "A",
        "TYPE": "INTERVENTION", "VERSION_NO": "1.0",
    })
    cover = ET.SubElement(root, "COVER_SHEET", {"MODIFIED": now})
    ET.SubElement(cover, "TITLE", {"MODIFIED": now}).text = title
    sar = ET.SubElement(root, "STUDIES_AND_REFERENCES", {"MODIFIED": now})
    studies = ET.SubElement(sar, "STUDIES", {"MODIFIED": now})
    included = ET.SubElement(studies, "INCLUDED_STUDIES", {"MODIFIED": now})
    for group in ("EXCLUDED_STUDIES", "AWAITING_STUDIES", "ONGOING_STUDIES"):
        ET.SubElement(studies, group, {"MODIFIED": now})
    used: set[str] = set()
    ids: dict[str, str] = {}
    labels = list(dict.fromkeys(e.label for r in results for e in r.included_studies))
    for label in labels:
        ids[label] = _sid(label, used)
        ref = references.get(label, {})
        year = ref.get("year") or (m[0] if (m := re.search(r"\b(?:19|20)\d\d\b", label)) else "")
        study = ET.SubElement(included, "STUDY", {"DATA_SOURCE": "PUB", "ID": ids[label], "MODIFIED": now, "NAME": label, "YEAR": year})
        r = ET.SubElement(study, "REFERENCE", {"ID": f"REF-{ids[label][4:]}", "MODIFIED": now, "NOTES": "", "PRIMARY": "YES", "TYPE": "JOURNAL_ARTICLE"})
        for tag, key in (("AU", "authors"), ("TI", "title"), ("SO", "journal"), ("YR", "year")):
            ET.SubElement(r, tag).text = ref.get(key, "") if key != "year" else year
        if ref.get("doi"):
            ET.SubElement(ET.SubElement(r, "IDENTIFIERS", {"MODIFIED": now}), "IDENTIFIER", {"MODIFIED": now, "TYPE": "DOI", "VALUE": ref["doi"]})
    data = ET.SubElement(root, "ANALYSES_AND_DATA", {"CALCULATED_DATA": "YES", "MODIFIED": now})
    for n, result in enumerate(results, start=1):
        c = result.config
        comparison = ET.SubElement(data, "COMPARISON", {"ID": f"CMP-{n:03d}", "MODIFIED": now, "NO": str(n)})
        ET.SubElement(comparison, "NAME").text = c.outcome_name
        kind = _KIND.get(c.outcome_type, "IV")
        log = kind == "IV" and c.effect_measure in (EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.HR)
        fixed = c.estimator.value == "FE"
        method = "MH" if fixed and kind == "DICH" and c.fixed_method.value == "MH" else "PETO" if fixed and kind == "DICH" and c.fixed_method.value == "PETO" else "IV"
        pooled = result.pooled_fixed if fixed else result.pooled_random
        h = pooled.heterogeneity
        attrs = {  # the totals as Murph found them. RevMan works them out again when the file is opened
            "CHI2": f"{h.q:.6g}", "CI_END": f"{pooled.display_ci_upper:.6g}", "CI_START": f"{pooled.display_ci_lower:.6g}", "CI_STUDY": "95", "CI_TOTAL": "95", "DF": str(h.q_df),
            "EFFECT_MEASURE": _MEASURES.get(c.effect_measure, "MD"), "EFFECT_SIZE": f"{pooled.display_estimate:.6g}", "ESTIMABLE": "YES", "I2": f"{h.i2:.4g}", "ID": f"CMP-{n:03d}.01",
            "LOG_DATA": "YES" if log else "NO", "METHOD": method, "MODIFIED": now, "NO": "1", "P_CHI2": f"{h.q_pvalue:.4g}", "P_Z": f"{pooled.p_value if pooled.p_value is not None else 1:.4g}",
            "RANDOM": "NO" if fixed else "YES", "SCALE": "100", "SORT_BY": "STUDY", "STUDIES": str(result.k_included),
            "SUBGROUPS": "NO", "SWAP_EVENTS": "NO", "TAU2": f"{0 if fixed else h.tau2:.6g}", "TOTALS": "YES", "Z": f"{abs(pooled.z_value or 0):.6g}",
        }
        if method == "PETO":
            attrs["EFFECT_MEASURE"] = "PETO_OR"
        outcome = ET.SubElement(comparison, f"{kind}_OUTCOME", attrs)
        ET.SubElement(outcome, "NAME").text = c.outcome_name
        ET.SubElement(outcome, "GROUP_LABEL_1").text = "Treatment"
        ET.SubElement(outcome, "GROUP_LABEL_2").text = "Control"
        left, right = side_words((better or {}).get(result.analysis_id), "treatment", "control")
        ET.SubElement(outcome, "GRAPH_LABEL_1").text = left
        ET.SubElement(outcome, "GRAPH_LABEL_2").text = right
        for e in result.included_studies:
            raw, row = e.raw_inputs, {"STUDY_ID": ids[e.label], "ESTIMABLE": "YES", "MODIFIED": now, "ORDER": "0", "WEIGHT": f"{(e.weight_fixed if fixed else e.weight_random):.6g}"}
            if kind == "DICH":
                row |= {k: _number(str(raw[s])) for k, s in (("EVENTS_1", "events_treat"), ("TOTAL_1", "total_treat"), ("EVENTS_2", "events_ctrl"), ("TOTAL_2", "total_ctrl"))}
            elif kind == "CONT":
                row |= {k: _number(str(raw[s])) for k, s in (("MEAN_1", "mean_treat"), ("SD_1", "sd_treat"), ("TOTAL_1", "n_treat"), ("MEAN_2", "mean_ctrl"), ("SD_2", "sd_ctrl"), ("TOTAL_2", "n_ctrl"))}
            else:  # the effect of each study as Murph calculated it, on the log scale for ratios as RevMan wants it
                row |= {"EFFECT_SIZE": repr(e.estimate), "SE": repr(e.se)}
            ET.SubElement(outcome, f"{kind}_DATA", row)
    ET.indent(root)
    return b'<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n' + ET.tostring(root, encoding="utf-8")

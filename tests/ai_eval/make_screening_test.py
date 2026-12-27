"""Makes `meta_engine/ai/screening_test.json`: which papers of three published reviews the screening test uses.

    git clone --depth 1 https://github.com/asreview/synergy-dataset FOLDER
    python -m tests.ai_eval.make_screening_test FOLDER

SYNERGY+ holds what the authors of each review decided about each paper (CC0 1.0). The rules below are in our own words, after
the criteria that the authors published. Nobody picks papers by hand: they are drawn with a fixed seed from those that have an
abstract and an English title in PubMed, because without an abstract there is nothing to judge.
Papers that the authors kept after the abstract and excluded after the full text are left out: neither answer would be wrong.
"""

from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path
from typing import Any

from meta_engine.connectors.pubmed import PubMedClient

OUT = Path(__file__).parents[2] / "meta_engine/ai/screening_test.json"
SEED, RIGHT, WRONG = 2026, 24, 20
REVIEWS: dict[str, dict[str, Any]] = {
    "Appenzeller-Herzog_2019": {
        "name": "Medicines for Wilson disease", "cite": "Appenzeller-Herzog and others, 2019", "doi": "10.1111/liv.14179", "pmid": "31206982",
        "question": "In people with Wilson disease, how do the common medicines compare with each other, with placebo or with no treatment?",
        "pico": {
            "framework": "pico", "population": "People with Wilson disease, at any age and stage", "intervention": "D-penicillamine, trientine, tetrathiomolybdate or zinc",
            "comparison": "Placebo, no treatment or another treatment", "outcome": "Death, liver transplantation, symptoms of the liver or the nervous system, side effects, or stopping the treatment",
        },
        "include": ["Trials and observational studies, prospective or retrospective, that compare groups of patients"],
        "exclude": ["Not about people with Wilson disease", "Animal or laboratory study", "Case report or case series without a comparison group", "Review, letter or editorial", "Study of a diagnostic test, not of treatment"],
    },
    "Boersma-van_Dam_2024": {
        "name": "Post-traumatic stress after burns", "cite": "Boersma-van Dam and others, 2024", "doi": "10.1080/17437199.2024.2423725", "pmid": "39511919",
        "question": "How common is post-traumatic stress disorder in adults who survived a burn?",
        "pico": {
            "framework": "cocopop", "condition": "Post-traumatic stress disorder or its symptoms, measured with an interview or a tested questionnaire",
            "context": "Treated for the burn at a health care facility, as an inpatient or outpatient", "population": "Adults who survived a burn of any severity",
        },
        "include": ["Original study in people with burns that measured post-traumatic stress"],
        "exclude": ["Only children", "Not about people with burns, or burns are not reported apart from other injuries", "Review, case report or qualitative study", "Randomised trial or study of the effect of a treatment", "Fewer than ten participants", "Only people injured in combat"],
    },
    "Chou_2003": {
        "name": "Long-acting opioids for chronic pain", "cite": "Chou and others, 2003", "doi": "10.1016/j.jpainsymman.2003.03.003", "pmid": "14585554",
        "question": "In adults with chronic pain that is not caused by cancer, how well do long-acting opioids work and how safe are they?",
        "pico": {
            "framework": "pico", "population": "Adults with chronic pain that is not caused by cancer", "intervention": "Long-acting opioids, such as methadone, fentanyl patches, or slow-release morphine, oxycodone or codeine",
            "comparison": "Another opioid, another pain medicine or placebo", "outcome": "Pain relief or side effects",
        },
        "include": ["Randomised trials and systematic reviews of long-acting opioids", "Observational studies that report side effects of long-acting opioids"],
        "exclude": ["Not about a long-acting opioid", "Pain during or after an operation, in labour, or another short-lasting pain", "Only pain caused by cancer", "Animal or laboratory study", "Opinion, letter or a review that is not systematic"],
    },
}


def main(folder: Path) -> None:
    made = []
    with PubMedClient() as pubmed:
        for key, review in REVIEWS.items():
            with open(folder / "datasets" / key / f"{key}_ids.csv", encoding="utf-8") as file:
                rows = [(r["pmid"].rstrip("/").rsplit("/", 1)[-1], r["label_included"][:1], r["label_abstract_included"][:1]) for r in csv.DictReader(file) if r["pmid"]]
            right = {p for p, included, _ in rows if included == "1"} - {review["pmid"]}
            wrong = {p for p, included, kept in rows if included == "0" and kept == "0"} - right - {review["pmid"]}
            draw = random.Random(f"{SEED}:{key}")
            queues = [draw.sample(sorted(ids, key=int), len(ids)) for ids in (right, wrong)]
            queues[1] = queues[1][: WRONG * 4]
            usable = {
                r.pmid for r in pubmed.efetch([p for q in queues for p in q], run_id="", project_id="")
                if len(r.abstract or "") >= 200 and not r.title.startswith("[")
            }
            chosen = [[p for p in q if p in usable][:most] for q, most in zip(queues, (RIGHT, WRONG))]
            print(key, "included", len(right), "with abstract", len([p for p in queues[0] if p in usable]), "taken", *map(len, chosen))
            made.append({"key": key, **review, "right": chosen[0], "wrong": chosen[1]})
    OUT.write_text(json.dumps({"version": 1, "source": "https://github.com/asreview/synergy-dataset", "reviews": made}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

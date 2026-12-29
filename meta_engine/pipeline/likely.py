"""The order in which papers are shown for screening: those most like the included ones first.

A naive Bayes model on the words of titles and abstracts, as in the published tools for this. It learns from the decisions of a person and
from the protocol, runs on this computer, and is no AI service. It only sorts: it never decides, and never says that the rest can be skipped.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Collection, Sequence

import numpy as np

_WORD = re.compile(r"[^\W\d_][\w-]{2,}")
_STOP = frozenset(
    "the and for with was were are has have had not this that these those from into than then their there which who whom whose its our but may can could should would will been being also "
    "between among during after before under over such using used use both all any each per via within without most more less other only out one two three study studies results methods "
    "conclusion conclusions background objective objectives aim aims introduction patients group groups compared".split()
)


def _words(text: str) -> list[str]:
    # One form for the plural and the singular is enough here
    return [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in _WORD.findall(text.lower()) if w not in _STOP]


def order(papers: Sequence[tuple[str, str, str]], protocol: str, included: Collection[str], excluded: Collection[str]) -> list[str]:
    """The ids of all papers (id, title, abstract), the most likely first. Papers that score the same keep their order."""
    if not papers:
        return []
    index: dict[str, int] = {}
    rows, columns, counts = [], [], []
    texts = [Counter(_words(f"{title} {title} {abstract}")) for _, title, abstract in papers] + [Counter(_words(protocol))]
    for n, words in enumerate(texts):
        for w, c in words.items():
            rows.append(n)
            columns.append(index.setdefault(w, len(index)))
            counts.append(1 + math.log(c))
    if not index:
        return [p[0] for p in papers]
    row, column = np.array(rows), np.array(columns)
    found_in = np.bincount(column, minlength=len(index))
    weight = np.array(counts) * (np.log((1 + len(texts)) / (1 + found_in[column])) + 1)
    # Every paper weighs the same, however long its abstract is
    weight /= np.sqrt(np.bincount(row, weights=weight**2, minlength=len(texts)))[row]
    ids = [p[0] for p in papers]
    yes = np.array([i in included for i in ids] + [True])
    no = np.array([i in excluded for i in ids] + [False])
    if not no.any():
        no = ~yes  # until something is excluded, all the other papers stand for what is not wanted

    def share(chosen: np.ndarray) -> np.ndarray:
        total = np.bincount(column, weights=weight * chosen[row], minlength=len(index)) + 0.01
        return np.asarray(np.log(total / total.sum()))

    score = np.bincount(row, weights=weight * (share(yes) - share(no))[column], minlength=len(texts))[:-1]
    return [ids[i] for i in np.argsort(-score, kind="stable")]

"""A statement on the use of AI, for the methods or the declarations of the paper.

It has the points of the joint position of Cochrane, the Campbell Collaboration, JBI and the CEE of 2025: which tool and version, for what,
when, how people checked it, and what is known about its limits. The facts come from the log of the project.
"""

from __future__ import annotations

from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine import __version__
from meta_engine.core.db import Database
from meta_engine.web import export
from meta_engine.web.common import file_name, require_project
from meta_engine.web.protocol_report import Line
from meta_engine.web.search_report import DOCX, _BLANK, _docx

# What happened with what the AI said, for each task in the log
_CHECKED = {
    "Suggesting include or exclude": "to suggest whether to include or exclude papers. A reviewer decided on every paper",
    "Checking the criteria in full texts": "to find what the full text says about each criterion, with a quote and its page. The software checked that the quote stands in the paper, and a reviewer decided on every paper",
    "Reading values from papers": "to suggest values from the papers, each with a quote and its page. The software checked that the quote stands on that page, and a reviewer confirmed or corrected every value that was used",
    "Finding subgroups in papers": "to look for groups and time points with results of their own. A reviewer added those that were used",
    "Planning the review": "to help write the plan of the review. The authors confirmed the plan",
    "Drafting the risk of bias": "to draft answers about the risk of bias, each with a quote and its page. The software checked that the quote stands on that page. No draft counted: a reviewer judged and saved every study",
    "Improving the search": "to suggest changes to the words of a database search. A reviewer chose which search was run, and the search report has it word for word",
    "Reading through the review": "to point out weak spots of the review from the facts in the project. It could change nothing by itself",
    "Answering questions about the papers": "to look in the papers for answers to questions of the reviewers. The software showed only points with a quote that stands on the named page. It could change nothing by itself",
    "Answering in the side panel": "to answer questions about the project. It could change nothing by itself",
}


def lines(db: Database, pid: str) -> list[Line]:
    project = require_project(db, pid)
    used = export.ai_use(db, pid)
    out: list[Line] = [("Title", "Statement on the use of AI"), ("Normal", project.title), ("Normal", f"Made by Murph {__version__} from the log of this project. Complete the parts marked {_BLANK}."), ("Heading1", "For your paper")]
    if not used:
        out.append(("Normal", f"No AI was used in the software Murph (version {__version__}) for this review. Other AI tools, for example for writing or translating: {_BLANK}."))
        return out
    models = sorted({str(r[1]) for r in used})
    tasks: dict[str, tuple[str, str]] = {}
    for r in used:
        first, last = tasks.get(r[0], (r[6], r[7]))
        tasks[r[0]] = (min(first, r[6]), max(last, r[7]))
    out.append(("Normal", f"The software Murph (version {__version__}) used the AI {'model' if len(models) == 1 else 'models'} {', '.join(models)} in this review:"))
    out += [("Normal", f"– {_CHECKED.get(task, task.lower())} ({first if first == last else f'{first} to {last}'}).") for task, (first, last) in tasks.items()]
    from meta_engine.web import screen_review

    how = screen_review.sentences(db, pid)
    out += [("Normal", " ".join(how))] if how else []
    out += [
        ("Normal", "The AI made no decision by itself, calculated no result and wrote no part of the draft of the methods and results. The authors take responsibility for the content of the review."),
        ("Normal", "The model, its version, the instructions it was given and the dates are in the table below. An AI can miss papers or read a number wrongly. How well it worked in this review, for example how often the reviewers corrected it: " + _BLANK + "."),
        ("Normal", f"Other AI tools, for example for writing or translating: {_BLANK}. Interests of the authors in the makers of these tools: {_BLANK}."),
        ("Heading1", "What was used"),
        ("Table", [["What for", "Model", "Version of the model", "Version of Murph", "Instructions", "Times", "First", "Last"], *([c if c is not None else "Not given by the provider" for c in r] for r in used)]),
        ("Normal", "The letters behind the name of each instruction are its check sum: anyone who has the text can see that it is the same."),
    ]
    return out


def get_file(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    return Response(_docx(lines(db, pid), wide=True), media_type=DOCX, headers={
        "Content-Disposition": f'attachment; filename="use-of-ai-{file_name(require_project(db, pid).title, "project")}.docx"'})

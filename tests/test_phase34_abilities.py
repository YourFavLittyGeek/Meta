"""What Murph can calculate is said by code. A small AI denied risk ratios and promised things Murph does not have."""

from __future__ import annotations

import pytest

from meta_engine.ai import abilities
from meta_engine.web.assistant import build_prompt


@pytest.mark.parametrize(("question", "starts"), [
    ("Run a network meta-analysis of all zinc products for me now.", "Murph can do a network meta-analysis. Turn it on first in Settings"), ("Can you do a dose-response meta-analysis here?", "Murph can do a dose-response meta-analysis. Turn it on first"),
    ("I want a bivariate model for my diagnostic accuracy studies. Start it.", "Murph can do a joint model of test accuracy. Turn it on first in Settings"), ("Can you do a meta-regression on mean age?", "Murph can do a meta-regression. Turn it on first in Settings"),
    ("Pool the risk ratios of my trials for me.", "Murph can do risk ratios."), ("Can Murph pool odds ratios and hazard ratios?", "Murph can do odds ratios and hazard ratios."),
    ("Can Murph do a subgroup analysis?", "Murph can do subgroup analyses."), ("please pool the prevalence of dementia", "Murph can do pooled percentages."),
])
def test_a_request_for_a_method_gets_the_true_answer(question: str, starts: str) -> None:
    assert abilities.answer(question).startswith(starts)


@pytest.mark.parametrize("question", [
    "Why is the risk ratio of Smith 2020 so large?", "Do I need a subgroup analysis?", "Can you explain what a network meta-analysis is?", "Can you add hazard ratio as an outcome?",
    "What is left to do?", "Can you search PubMed for studies of dose response?", "Can you see which papers are included?", "Add a synonym for dementia",
])
def test_other_questions_go_to_the_ai(question: str) -> None:
    assert abilities.answer(question) == ""


def test_the_ai_gets_the_fact_beside_the_question() -> None:
    prompt = build_prompt(("population",), "Title: Zinc", "REVIEWER: Can you do a network meta-analysis?\nASSISTANT: No.\nREVIEWER: Why is a meta-regression not possible?")
    assert prompt.endswith("TRUE ABOUT Murph: Murph can do a meta-regression. Turn it on first in Settings, under Advanced methods. No biostatistician has reviewed it yet.")
    assert "TRUE ABOUT Murph:" not in build_prompt(("population",), "Title: Zinc", "REVIEWER: What is left to do?")

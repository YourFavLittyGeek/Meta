"""Build check: download the AI program for this system the way the app does, then ask a very small model a question."""

import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3.5:0.8b"


class Answer(BaseModel):
    events: int
    total: int


class Other(BaseModel):
    women: int


def show_times(response: httpx.Response) -> None:
    response.read()
    told = response.json()
    if response.request.url.path == "/api/generate":
        print("only the text:", end=" ")
    print("tokens read:", told.get("prompt_eval_count"), "in", round(told.get("prompt_eval_duration", 0) / 1e9, 2), "s; written:", told.get("eval_count"), "in", round(told.get("eval_duration", 0) / 1e9, 2), "s; loading:", round(told.get("load_duration", 0) / 1e9, 2), "s")


def questions_about_a_paper() -> None:
    from meta_engine.pipeline.screener import PAPER_ENDS, OllamaBackend

    paper = "".join(f"On day {n}, {n * 7 % 90} people came to visit {n % 9} and {n * 3 % 40} of them were women.\n" for n in range(250))
    with OllamaBackend(model=MODEL) as model:
        model.generate_json("Hello", Answer)  # so that loading is not counted
        model.client.event_hooks["response"].append(show_times)
        seconds = []
        for question, schema in (("How many events and how many in total?", Answer), ("How many women?", Other), ("How many events and how many in total?", Answer)):
            began = time.monotonic()
            model.generate_json(f"{paper}\n{PAPER_ENDS}{question}", schema)
            seconds.append(round(time.monotonic() - began, 1))
    print("a long text, three questions, seconds:", seconds)


def main() -> None:
    os.environ["OLLAMA_DEBUG"] = "1"
    os.chdir(tempfile.mkdtemp())
    from meta_engine.core.config import get_settings
    from meta_engine.pipeline.screener import OllamaBackend
    from meta_engine.web import local_ai

    local_ai._set_up(MODEL)
    if local_ai._job.error:
        raise SystemExit(local_ai._job.error + "\n" + (Path("local-ai/ollama.log").read_text(errors="replace")[-3000:] if Path("local-ai/ollama.log").is_file() else ""))
    assert get_settings().llm_provider == "ollama" and get_settings().ollama_extraction_model == MODEL
    with OllamaBackend(model=MODEL) as model:
        text = model.generate_json("Hypertension was present in 97 of 410 adults. Give the events and the total.", Answer)
    print("answer:", Answer.model_validate_json(text))
    questions_about_a_paper()
    local_ai.stop_program()
    log = Path("local-ai/ollama.log").read_text(errors="replace").splitlines()
    print("\n".join("log: " + line[-260:] for line in [x for x in log if re.search(r"cache|checkpoint|re-processing|library=|system_info|runner", x, re.IGNORECASE)][-60:]))
    assert local_ai._models() is None, "Ollama is still running"
    several_at_once(local_ai)


def screening() -> None:
    """The real request for 4 abstracts, 8 times, alone and with four open at once."""
    from meta_engine.core.models import CanonicalStudy, Project
    from meta_engine.pipeline.screener import OllamaBackend, ScreeningBatchPayload, build_screening_prompt

    project = Project(title="Night work and dementia", research_question="Does night work raise the risk of dementia?")
    designs = ("cohort study", "cross-sectional survey", "systematic review", "randomised trial")
    prompts = [
        build_screening_prompt(project, [
            CanonicalStudy(study_id=f"s{n}p{k}", project_id=project.project_id, title=f"Night work and dementia: a {design}",
                           abstract=f"We did a {design} of {n * 317 + k * 91 + 200} nurses. " + "Night work was reported at the start and dementia was found in hospital records. " * 12)
            for k, design in enumerate(designs)
        ])
        for n in range(8)
    ]
    for together in (1, 4, 1, 4):
        written: list[int] = []
        with OllamaBackend(model=MODEL) as model, ThreadPoolExecutor(together) as pool:
            model.client.event_hooks["response"].append(lambda r, w=written: (r.read(), w.append(r.json().get("eval_count", 0))))
            began = time.monotonic()
            list(pool.map(lambda text, m=model: m.generate_json(text, ScreeningBatchPayload), prompts))
            took = time.monotonic() - began
        print("screening,", together, "at once:", sum(written), "tokens in", round(took, 1), "s =", round(sum(written) / took, 1), "a second")


def several_at_once(local_ai: Any) -> None:
    """Only measured: is the AI quicker when it answers four questions together?"""
    os.environ["OLLAMA_NUM_PARALLEL"] = "4"
    local_ai._can_answer_together = lambda: 4
    local_ai.start_program()
    client = httpx.Client(base_url=local_ai._base(), timeout=300, trust_env=False)

    def ask(n: int) -> tuple[int, str]:
        text = f"Study {n}. " + "Nurses who worked at night were followed for years and some of them developed dementia. " * 20 + "\nWrite 150 words about its design."
        told = client.post("/api/chat", json={
            "model": MODEL, "messages": [{"role": "user", "content": text}], "stream": False, "think": False,
            "options": {"num_ctx": 4096, "num_predict": 150, "temperature": 0},
        }).raise_for_status().json()
        return told["eval_count"], told["message"]["content"]

    ask(0)  # so that loading is not counted
    answers = []
    for together in (1, 4, 1, 4):
        began = time.monotonic()
        with ThreadPoolExecutor(together) as pool:
            told = list(pool.map(ask, range(1, 5)))
        took = time.monotonic() - began
        answers.append([t for _, t in told])
        print(together, "at once:", sum(n for n, _ in told), "tokens in", round(took, 1), "s")
    print("same answers alone and together:", sum(a == b for a, b in zip(answers[0], answers[1], strict=True)), "of 4; alone twice:", sum(a == b for a, b in zip(answers[0], answers[2], strict=True)), "of 4")
    client.close()
    screening()
    questions_about_a_paper()  # the paper must still be read only once
    local_ai.stop_program()


if __name__ == "__main__":
    main()

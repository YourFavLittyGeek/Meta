"""Build check: download the AI program for this system the way the app does, then ask a very small model a question."""

import os
import re
import sys
import tempfile
import time
from pathlib import Path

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


def main() -> None:
    os.environ["OLLAMA_DEBUG"] = "1"
    os.chdir(tempfile.mkdtemp())
    from meta_engine.core.config import get_settings
    from meta_engine.pipeline.screener import PAPER_ENDS, OllamaBackend
    from meta_engine.web import local_ai

    local_ai._set_up(MODEL)
    if local_ai._job.error:
        raise SystemExit(local_ai._job.error + "\n" + (Path("local-ai/ollama.log").read_text(errors="replace")[-3000:] if Path("local-ai/ollama.log").is_file() else ""))
    assert get_settings().llm_provider == "ollama" and get_settings().ollama_extraction_model == MODEL
    with OllamaBackend(model=MODEL) as model:
        text = model.generate_json("Hypertension was present in 97 of 410 adults. Give the events and the total.", Answer)
    print("answer:", Answer.model_validate_json(text))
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
    local_ai.stop_program()
    log = Path("local-ai/ollama.log").read_text(errors="replace").splitlines()
    print("\n".join("log: " + line[-260:] for line in [x for x in log if re.search(r"cache|checkpoint|re-processing|library=|system_info|runner", x, re.IGNORECASE)][-60:]))
    assert local_ai._models() is None, "Ollama is still running"


if __name__ == "__main__":
    main()

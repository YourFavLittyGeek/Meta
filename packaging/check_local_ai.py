"""Build check: download the AI program for this system the way the app does, then ask a very small model a question."""

import os
import sys
import tempfile
from pathlib import Path

from pydantic import BaseModel

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3.5:0.8b"


class Answer(BaseModel):
    events: int
    total: int


def main() -> None:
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
    local_ai.stop_program()
    assert local_ai._models() is None, "Ollama is still running"


if __name__ == "__main__":
    main()

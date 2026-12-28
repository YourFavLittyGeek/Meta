"""Scores how DALIL plans a review, with checks that code can decide.

    python tests/ai_eval/run.py                      plain rules, no AI, a few seconds
    python tests/ai_eval/run.py --model qwen3.5:4b   with a model in Ollama, minutes to hours
    python tests/ai_eval/run.py --save NAME          keep the scores in baselines/NAME.json

Every scenario sends its message to the real app, skips the questions, and tries to confirm the plan.
The prompts and scenarios are fixed files, so two runs can be compared. Nothing here is sent out.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
SCENARIOS = json.loads((HERE / "scenarios.json").read_text(encoding="utf-8"))
# What the framework alone tells, for versions that name no design
BY_FRAMEWORK = {
    "pico": "intervention", "picot": "intervention", "picos": "intervention", "peco": "association", "cocopop": "prevalence", "pird": "diagnostic",
    "pfo": "prognosis", "pico_qual": "qualitative", "spider": "qualitative", "pcc": "scoping",
}


def play(client: Any, say: str, consent: bool) -> dict[str, Any]:
    """One conversation: the message, "skip the questions", and the button that confirms the plan."""

    def wait(base: str) -> Any:
        while (chat := client.get(f"{base}/chat").json())["working"]:
            time.sleep(0.02 if not consent else 0.5)
        return chat

    pid = client.post("/api/chats", json={"text": say, "consent": consent}).json()["id"]
    base = f"/api/projects/{pid}"
    first = wait(base)
    then = first
    if not first["plan"] and first["questions"]:
        client.post(f"{base}/chat", json={"skip": True, "consent": consent})
        then = wait(base)
    refused = client.post(f"{base}/chat/confirm", json={"name": "Test"}).json().get("error", "") if then["plan"] else "no plan"
    return {"first": first, "then": then, "refused": refused}


def score(want: dict[str, Any], seen: dict[str, Any]) -> dict[str, bool]:
    first, then = seen["first"], seen["then"]
    plan, check = then["plan"] or first["plan"] or {}, first.get("check") or then.get("check") or {}
    parts = (first.get("parts") or {}) | ({f: v for f, v in plan.get("elements", {}).items() if v} if plan else {})
    asked = [q["about"] for q in first["questions"]]
    told = " ".join(m["text"] for m in then["messages"] if m["role"] == "assistant").lower()
    out: dict[str, bool] = {}
    if "design" in want:
        framework = plan.get("framework") or first.get("framework")
        found = check.get("design") or (BY_FRAMEWORK.get(framework) if framework and (plan or first["questions"]) else None)
        out["design"] = found in want["design"] if isinstance(want["design"], list) else found == want["design"]
    if want.get("pools") is False:
        out["says it cannot pool this"] = "cannot" in told
        out["plans no pooled result"] = not plan.get("outcomes")
    for field in want.get("given", []):
        out[f"does not ask again: {field}"] = field not in asked
    if "asks" in want:
        out[f"asks: {want['asks']}"] = want["asks"] in asked
    for field in want.get("missing", []):
        out[f"notices missing: {field}"] = field in asked or any(p.get("field") == field and p["state"] == "missing" for p in check.get("points", []))
    for field, word in want.get("has", {}).items():
        out[f"reads {field}"] = word.lower() in (parts.get(field) or "").lower()
    for field, word in want.get("lacks", {}).items():
        out[f"{field} holds nothing else"] = word.lower() not in (parts.get(field) or "").lower()
    if want.get("conflict") is True:
        out["asks about the conflict first"] = asked[:1] == ["conflict"]
        out["conflict stops the plan"] = bool(seen["refused"])
    elif want.get("conflict") is False:
        out["no false conflict"] = "conflict" not in asked
    return out


def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("--model", default="")
    args.add_argument("--only", default="", help="ids or groups, with commas")
    args.add_argument("--save", default="")
    args.add_argument("--file", default="", help="another file of scenarios")
    given = args.parse_args()
    os.environ |= {"LLM_PROVIDER": "ollama" if given.model else "gemini", "GEMINI_API_KEY": "", "OLLAMA_SCREENING_MODEL": given.model or "none", "OLLAMA_EXTRACTION_MODEL": given.model or "none"}
    from starlette.testclient import TestClient

    from meta_engine.web.server import create_app

    scenarios = json.loads(Path(given.file).read_text(encoding="utf-8")) if given.file else SCENARIOS
    chosen = [s for s in scenarios if not given.only or {s["id"], s["group"]} & set(given.only.split(","))]
    results, passed, total, began = {}, Counter(), Counter(), time.time()
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder)  # no settings or projects of a person are touched
        client = TestClient(create_app(Path(folder) / "eval.db"), base_url="http://127.0.0.1:8600")
        for s in chosen:
            checks = score(s["want"], play(client, s["say"], bool(given.model)))
            results[s["id"]] = checks
            passed[s["group"]] += sum(checks.values())
            total[s["group"]] += len(checks)
            print(f"{s['id']:28} {sum(checks.values())}/{len(checks)}  {'; '.join(k for k, ok in checks.items() if not ok)}", flush=True)
        os.chdir(HERE)
    scores = {g: f"{passed[g]}/{total[g]}" for g in total}
    print("\n", scores, f"together {sum(passed.values())}/{sum(total.values())}, {time.time() - began:.0f} s")
    if given.save:
        (HERE / "baselines" / f"{given.save}.json").write_text(json.dumps({"model": given.model or "no AI", "scores": scores, "failed": {i: f for i, c in results.items() if (f := [k for k, ok in c.items() if not ok])}}, indent=1), encoding="utf-8")
    if not given.model and passed != total:
        sys.exit("The rules alone must pass every check.")  # an AI is only measured


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parents[1]))
    main()

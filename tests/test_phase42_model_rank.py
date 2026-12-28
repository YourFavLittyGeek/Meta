"""The ranking of the AI models for a computer."""

from __future__ import annotations

import pytest

from meta_engine.web import model_rank
from meta_engine.web.local_ai import MODELS

BIG = 10**12


def _mac(chip: str) -> dict:
    return {"chip": chip, "card": "", "card_gb": 0.0}


def _card(size: float) -> dict:
    return {"chip": "", "card": "NVIDIA" if size else "", "card_gb": size}


def _rank(found: dict, memory: int | None, free: int = BIG, installed: tuple[str, ...] = ()) -> list[dict]:
    return model_rank.rank(MODELS, memory, free, list(installed), found)


def _best(rows: list[dict]) -> str:
    return model_rank.suggested(rows, "qwen3.5:4b")


def test_the_scores_and_shares_belong_to_listed_models() -> None:
    assert set(model_rank.SCORES) | set(model_rank.ACTIVE) <= {m["id"] for m in MODELS}


def test_an_m3_pro_with_36_gb() -> None:
    rows = _rank(_mac("M3 Pro"), 36)
    ranked = [r for r in rows if r["group"] == "ranked"]
    assert [r["rank"] for r in ranked] == list(range(1, len(ranked) + 1)) and all(r["score"] for r in ranked)
    assert ranked[0]["id"] == _best(rows) == "gemma4:26b-a4b-it-qat" and ranked[0]["speed"] == "fast"
    assert {r["id"]: r["speed"] for r in rows}["qwen3.8:27b"] == "slow"
    assert [r["id"] for r in rows if r["group"] == "no"] == ["qwen4:35b-a3b"]
    assert all(r["rank"] is None and r["score"] is None for r in rows if r["group"] == "unranked")
    assert len(rows) == len(MODELS) and "points" not in rows[0] and "rank" not in MODELS[0]


@pytest.mark.parametrize(("found", "memory", "best"), [
    (_mac("M1"), 8, "qwen3.5:4b"),
    (_card(0), 16, "qwen3.5:4b"),
    (_card(0), 64, "qwen3.5:4b"),
    (_card(0), None, "qwen3.5:4b"),
    (_card(24.0), 64, "gemma4:31b-it-qat"),
])
def test_what_is_suggested(found: dict, memory: int | None, best: str) -> None:
    rows = _rank(found, memory)
    assert _best(rows) == best, [(r["id"], r["rank"], r["speed"]) for r in rows][:6]
    assert all(r["memory"] <= memory for r in rows if r["group"] != "no" and memory)


def test_free_disk_space_counts_only_for_a_download() -> None:
    rows = {r["id"]: r for r in _rank(_mac("M3 Pro"), 36, free=8 * 10**9, installed=("qwen3.8:27b",))}
    assert rows["gemma4:26b-a4b-it-qat"]["problem"] == "disk" and rows["gemma4:26b-a4b-it-qat"]["rank"] is None
    assert rows["qwen3.8:27b"]["rank"] and rows["gemma4:e4b"]["rank"]


def test_the_device_is_read(monkeypatch) -> None:
    def read(platform: str, answer: str) -> dict:
        model_rank.device.cache_clear()
        monkeypatch.setattr(model_rank.sys, "platform", platform)
        monkeypatch.setattr(model_rank.shutil, "which", lambda _: "nvidia-smi")
        monkeypatch.setattr(model_rank, "_ask", lambda *_: answer)
        return model_rank.device()

    try:
        assert read("darwin", "Apple M3 Pro") == _mac("M3 Pro")
        assert read("darwin", "Intel(R) Core(TM) i7") == _mac("")
        assert read("win32", "NVIDIA GeForce RTX 3060, 12288\nNVIDIA GeForce RTX 4090, 24564") == {"chip": "", "card": "NVIDIA GeForce RTX 4090", "card_gb": 24.0}
        assert read("win32", "NVIDIA-SMI has failed") == _card(0)
    finally:
        model_rank.device.cache_clear()

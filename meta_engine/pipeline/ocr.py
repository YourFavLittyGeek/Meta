"""Reads scanned pages on this computer: with the text reader of macOS on a Mac, else with RapidOCR (Apache licence,
models included). Nothing is sent out.

It takes seconds for each page, so it only runs as part of background work. The text is saved beside the PDF, and
the normal PDF reader picks it up from there. Pages read this way stay marked as scans, because letters and
numbers can be misread.
"""

from __future__ import annotations

import importlib.util
import io
import json
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any, Callable

from meta_engine.pipeline.pdf_parser import OCRAdapter

logger = logging.getLogger(__name__)
_DOTS_PER_INCH = 220
_engine: Any = None
_lock = threading.Lock()  # one page at a time: two would fight over the processor


def installed() -> bool:
    return all(importlib.util.find_spec(m) for m in ("rapidocr", "onnxruntime", "pypdfium2"))


def saved_file(pdf: str | Path) -> Path:
    pdf = Path(pdf)
    return pdf.with_name(pdf.name + ".ocr.json")


def saved_pages(pdf: str | Path) -> dict[int, str]:
    try:
        return {int(k): str(v) for k, v in json.loads(saved_file(pdf).read_text("utf-8")).items()}
    except (OSError, ValueError, AttributeError):
        return {}


class SavedOCR(OCRAdapter):
    """What was read from the scanned pages of this PDF before."""

    name = "rapidocr"

    def __init__(self, pdf: str | Path) -> None:
        self.pages = saved_pages(pdf)

    def is_available(self) -> bool:
        return bool(self.pages)

    def ocr_page(self, pdf_path: Path, page_number: int) -> str:
        return self.pages.get(page_number, "")


def is_picture(pdf: str | Path, page_number: int) -> bool:
    """Whether one image covers most of the page. Scans can have a line of real text, such as a download notice."""
    if importlib.util.find_spec("pypdfium2") is None:
        return False
    try:
        import pypdfium2
        import pypdfium2.raw as raw

        with _lock:
            document = pypdfium2.PdfDocument(str(pdf))
            try:
                page = document[page_number - 1]
                width, height = page.get_size()
                for item in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
                    left, bottom, right, top = item.get_bounds()
                    if (min(right, width) - max(left, 0)) * (min(top, height) - max(bottom, 0)) > 0.6 * width * height:
                        return True
            finally:
                document.close()
    except Exception:  # a damaged page raises many unrelated types
        return False
    return False


def _in_order(lines: list[tuple[float, float, float, float, str]], width: float) -> str:
    """Lines (left, top, right, bottom, text) as a person reads them: down the left column, then the right one."""
    middle = width / 2
    left = [x for x in lines if x[2] < middle * 1.04]
    right = [x for x in lines if x[0] > middle * 0.96]
    long = [x for x in (*left, *right) if x[2] - x[0] > 0.3 * width]
    blocks: list[list[tuple[float, float, float, float, str]]] = []
    if len(long) >= 0.4 * len(lines) and len(left) >= 5 and len(right) >= 5:
        sides: tuple[list[Any], list[Any]] = ([], [])
        for x in sorted(lines, key=lambda x: x[1]):
            if x in left or x in right:
                sides[x in right].append(x)
            else:  # a line across both columns, such as the title, ends what stands above it
                blocks += [*sides, [x]]
                sides = ([], [])
        blocks += sides
    else:
        blocks = [lines]
    out = []
    for block in blocks:
        rows: list[list[tuple[float, float, float, float, str]]] = []
        for x in sorted(block, key=lambda x: (x[1] + x[3]) / 2):
            if rows and (x[1] + x[3]) / 2 - (rows[-1][0][1] + rows[-1][0][3]) / 2 < 0.5 * (x[3] - x[1]):
                rows[-1].append(x)
            else:
                rows.append([x])
        out += [" | ".join(x[4] for x in sorted(r)) for r in rows]
    return "\n".join(out)


def _apple(image: Any) -> list[tuple[float, float, float, float, str]]:
    """The text reader of macOS. It uses the parts of the chip made for this, so it is much faster."""
    import Foundation
    import objc
    import Vision

    picture = io.BytesIO()
    image.save(picture, "PNG")
    with objc.autorelease_pool():
        # A copy that belongs to macOS. It may free the picture after Python has ended, and with Python's own bytes the app then crashes on quitting
        data = Foundation.NSData.dataWithBytes_length_(picture.getvalue(), len(picture.getvalue()))
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        request.setUsesLanguageCorrection_(False)  # it would turn numbers and abbreviations into words
        done, error = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, None).performRequests_error_([request], None)
        if not done:
            raise RuntimeError(str(error))
        lines = []
        for found in request.results() or []:
            box, text = found.boundingBox(), str(found.topCandidates_(1)[0].string()).strip()
            if text:  # its boxes go from 0 to 1, and from the bottom up
                x, y, w, h = box.origin.x, box.origin.y, box.size.width, box.size.height
                lines.append((x * image.width, (1 - y - h) * image.height, (x + w) * image.width, (1 - y) * image.height, text))
    return lines


def _read(pdf: Path, page_number: int) -> str:
    global _engine
    import numpy as np
    import pypdfium2

    with _lock:
        if sys.platform == "darwin":
            document = pypdfium2.PdfDocument(str(pdf))
            try:
                picture = document[page_number - 1].render(scale=_DOTS_PER_INCH / 72).to_pil()
            finally:
                document.close()
            try:
                return _in_order(_apple(picture), picture.width)
            except Exception as exc:  # an old macOS, for example: the other reader works everywhere
                logger.warning("The text reader of macOS failed: %s", exc)
        if _engine is None:
            from rapidocr import RapidOCR

            _engine = RapidOCR(params={
                "Global.log_level": "error",
                # Half of the processor: with all of it the whole computer stops responding for minutes
                "EngineConfig.onnxruntime.intra_op_num_threads": max(1, (os.cpu_count() or 2) // 2),
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            })
        document = pypdfium2.PdfDocument(str(pdf))
        try:
            image = document[page_number - 1].render(scale=_DOTS_PER_INCH / 72).to_numpy()
        finally:
            document.close()
        image = np.asarray(image)[:, :, :3]
        found = _engine(image)
    if found.boxes is None or not found.txts:
        return ""
    lines = [
        (float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 0].max()), float(b[:, 1].max()), t.strip())
        for b, t in zip(found.boxes, found.txts) if t.strip()
    ]
    return _in_order(lines, image.shape[1])


def read_scans(pdf: str | Path, pages: list[int], show: Callable[[int, int], None] = lambda done, total: None) -> None:
    """Read the pages that were not read before, and save after each one, so that stopping loses nothing."""
    path = Path(pdf)
    have = saved_pages(path)
    todo = [p for p in pages if p not in have]
    for n, page in enumerate(todo):
        show(n, len(todo))
        have[page] = _read(path, page)
        new = saved_file(path).with_suffix(".tmp")
        new.write_text(json.dumps(have, ensure_ascii=False), "utf-8")
        new.replace(saved_file(path))

"""The one Save as menu: JPG pictures and CSV numbers."""

import io

from PIL import Image

from meta_engine.web.common import table_csv
from meta_engine.web.files import _FORMATS


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 20), "white").save(out, "PNG")
    return out.getvalue()


def test_a_picture_can_be_saved_as_jpg() -> None:
    kind, turn = _FORMATS["jpg"]
    assert kind == "image/jpeg"
    picture = Image.open(io.BytesIO(turn(_png())))
    assert picture.format == "JPEG" and picture.size == (40, 20)


def test_csv_keeps_every_column_and_opens_in_excel() -> None:
    text = table_csv([{"Study": "Smith 2020", "RR": 0.8}, {"Study": "Lee 2021", "Weight": 12}]).decode("utf-8")
    assert text.startswith("\ufeff")
    lines = text.lstrip("\ufeff").splitlines()
    assert lines[0] == "Study,RR,Weight"
    assert lines[2] == "Lee 2021,,12"


def test_csv_never_runs_a_formula() -> None:
    text = table_csv([{"Study": "=HYPERLINK(1)", "Note": "-x", "Value": "-0.5", "N": -3}]).decode("utf-8")
    row = text.splitlines()[1]
    assert row == "'=HYPERLINK(1),'-x,-0.5,-3"


def test_cochrane_is_the_first_and_default_style() -> None:
    from meta_engine.analysis.forest_table import STYLES
    from meta_engine.core.config import Settings

    assert list(STYLES)[0] == "cochrane" and STYLES["cochrane"] == "Cochrane"
    assert Settings.model_fields["forest_style"].default == "cochrane"


def test_old_style_name_still_loads():
    """A setting saved under the old name opens as the Cochrane look."""
    from meta_engine.analysis.forest_table import STYLES
    from meta_engine.core.config import Settings

    assert Settings(forest_style="revman").forest_style == "cochrane"
    assert "revman" not in STYLES and all("RevMan" not in name for name in STYLES.values())

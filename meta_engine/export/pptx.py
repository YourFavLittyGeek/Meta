"""Writes a PowerPoint file (Office Open XML) without a library: text, native tables and simple shapes, so everything stays editable."""

from __future__ import annotations

import io
import zipfile
from html import escape
from typing import Any

WIDTH, HEIGHT = 13.333, 7.5  # inches, 16:9
INK, SOFT, LINE, BLUE, PALE, AMBER = "1B2333", "5B6475", "C9CFDA", "23539B", "EEF3FA", "B45309"
_NS = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_TYPE = "application/vnd.openxmlformats-officedocument"


def _emu(inches: float) -> int:
    return round(inches * 914400)


def _clean(text: Any) -> str:
    """Characters that XML does not allow would make PowerPoint call the file damaged."""
    return escape("".join(c for c in str(text) if c in "\t\n" or (ord(c) >= 32 and ord(c) not in (0xFFFE, 0xFFFF) and not 0xD800 <= ord(c) <= 0xDFFF)), quote=True)


def _paragraphs(text: str, size: float, colour: str, bold: bool, align: str, bullets: bool = False, gap: float = 0) -> str:
    out = []
    for line in str(text).split("\n"):
        mark = f'<a:spcBef><a:spcPts val="{round(gap * 100)}"/></a:spcBef>' + ('<a:buFont typeface="Arial"/><a:buChar char="&#8226;"/>' if bullets and line else "<a:buNone/>")
        indent = ' marL="285750" indent="-285750"' if bullets and line else ' marL="0" indent="0"'
        look = f'lang="en-US" sz="{round(size * 100)}" b="{int(bold)}" dirty="0"'
        fill = f'<a:solidFill><a:srgbClr val="{colour}"/></a:solidFill>'
        run = f'<a:r><a:rPr {look}>{fill}<a:latin typeface="+mn-lt"/></a:rPr><a:t>{_clean(line)}</a:t></a:r>' if line else f"<a:endParaRPr {look}/>"
        out.append(f'<a:p><a:pPr algn="{align}"{indent}>{mark}</a:pPr>{run}</a:p>')
    return "".join(out)


class Slide:
    """Places things in inches from the top left corner."""

    def __init__(self, title: str) -> None:
        self.title = title
        self._parts: list[str] = []

    def _id(self) -> int:
        return len(self._parts) + 3

    def text(self, x: float, y: float, w: float, h: float, text: str, size: float = 18, colour: str = INK, bold: bool = False, align: str = "l", anchor: str = "t", fill: str = "", border: str = "", bullets: bool = False, gap: float = 0) -> None:
        inner = 0.08 if fill or border else 0.0
        self._parts.append(
            f'<p:sp><p:nvSpPr><p:cNvPr id="{self._id()}" name="Text {self._id()}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>{self._place(x, y, w, h)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            + (f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>")
            + (f'<a:ln w="9525"><a:solidFill><a:srgbClr val="{border}"/></a:solidFill></a:ln>' if border else "<a:ln><a:noFill/></a:ln>")
            + f'</p:spPr><p:txBody><a:bodyPr wrap="square" lIns="{_emu(inner)}" rIns="{_emu(inner)}" tIns="{_emu(inner / 2)}" bIns="{_emu(inner / 2)}" anchor="{anchor}"><a:normAutofit/></a:bodyPr><a:lstStyle/>{_paragraphs(text, size, colour, bold, align, bullets, gap)}</p:txBody></p:sp>'
        )

    def shape(self, kind: str, x: float, y: float, w: float, h: float, fill: str) -> None:
        self._parts.append(
            f'<p:sp><p:nvSpPr><p:cNvPr id="{self._id()}" name="{kind} {self._id()}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{self._place(x, y, w, h)}<a:prstGeom prst="{kind}"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr></p:sp>'
        )

    def line(self, x1: float, y1: float, x2: float, y2: float, colour: str = INK, points: float = 1, dash: bool = False, start: bool = False, end: bool = False) -> None:
        """From left to right, or downwards. `start` and `end` put an arrow there."""
        self._parts.append(
            f'<p:cxnSp><p:nvCxnSpPr><p:cNvPr id="{self._id()}" name="Line {self._id()}"/><p:cNvCxnSpPr/><p:nvPr/></p:nvCxnSpPr><p:spPr>{self._place(x1, y1, x2 - x1, y2 - y1)}<a:prstGeom prst="line"><a:avLst/></a:prstGeom>'
            f'<a:ln w="{round(points * 12700)}"><a:solidFill><a:srgbClr val="{colour}"/></a:solidFill>{"<a:prstDash val=" + chr(34) + "dash" + chr(34) + "/>" if dash else ""}{"<a:headEnd type=" + chr(34) + "triangle" + chr(34) + "/>" if start else ""}{"<a:tailEnd type=" + chr(34) + "triangle" + chr(34) + "/>" if end else ""}</a:ln></p:spPr></p:cxnSp>'
        )

    def table(self, x: float, y: float, widths: list[float], rows: list[list[str]], size: float = 12, height: float = 0.36) -> None:
        def side(tag: str, colour: str) -> str:
            return f'<a:{tag} w="9525"><a:solidFill><a:srgbClr val="{colour}"/></a:solidFill></a:{tag}>' if colour else f'<a:{tag} w="0"><a:noFill/></a:{tag}>'

        body = []
        for n, row in enumerate(rows):
            cells = "".join(
                f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>{_paragraphs(c, size, INK, n == 0 or i == 0, "l")}</a:txBody>'
                f'<a:tcPr marL="73152" marR="73152" marT="36576" marB="36576" anchor="ctr">{side("lnL", "")}{side("lnR", "")}{side("lnT", INK if n == 0 else "")}{side("lnB", INK if n in (0, len(rows) - 1) else LINE)}'
                f'{"<a:solidFill><a:srgbClr val=" + chr(34) + PALE + chr(34) + "/></a:solidFill>" if n == 0 else "<a:noFill/>"}</a:tcPr></a:tc>'
                for i, c in enumerate(row)
            )
            body.append(f'<a:tr h="{_emu(height)}">{cells}</a:tr>')
        grid = "".join(f'<a:gridCol w="{_emu(w)}"/>' for w in widths)
        self._parts.append(
            f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{self._id()}" name="Table {self._id()}"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{_emu(x)}" y="{_emu(y)}"/><a:ext cx="{_emu(sum(widths))}" cy="{_emu(height * len(rows))}"/></p:xfrm>'
            f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr firstRow="1"/><a:tblGrid>{grid}</a:tblGrid>{"".join(body)}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>'
        )

    @staticmethod
    def _place(x: float, y: float, w: float, h: float) -> str:
        return f'<a:xfrm><a:off x="{_emu(x)}" y="{_emu(y)}"/><a:ext cx="{_emu(max(w, 0))}" cy="{_emu(max(h, 0))}"/></a:xfrm>'

    def xml(self) -> str:
        title = (
            f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:spPr/>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" dirty="0"/><a:t>{_clean(self.title)}</a:t></a:r></a:p></p:txBody></p:sp>'
        )
        return f'{_HEAD}<p:sld {_NS}><p:cSld><p:spTree>{_GROUP}{title}{"".join(self._parts)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'


_GROUP = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'


def _theme() -> str:
    def one(name: str, colour: str) -> str:
        return f'<a:{name}><a:srgbClr val="{colour}"/></a:{name}>'

    colours = "".join(one(n, c) for n, c in (("dk1", INK), ("lt1", "FFFFFF"), ("dk2", SOFT), ("lt2", PALE), ("accent1", BLUE), ("accent2", AMBER), ("accent3", "0F766E"), ("accent4", "7C3AED"), ("accent5", "BE123C"), ("accent6", "4D7C0F"), ("hlink", BLUE), ("folHlink", SOFT)))
    font = '<a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/>'
    fill, border = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>', '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
    return (
        f'{_HEAD}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Murph"><a:themeElements><a:clrScheme name="Murph">{colours}</a:clrScheme>'
        f'<a:fontScheme name="Murph"><a:majorFont>{font}</a:majorFont><a:minorFont>{font}</a:minorFont></a:fontScheme>'
        f'<a:fmtScheme name="Murph"><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>{border * 3}</a:lnStyleLst><a:effectStyleLst>{"<a:effectStyle><a:effectLst/></a:effectStyle>" * 3}</a:effectStyleLst><a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'
    )


def _rels(*rows: tuple[str, str, str]) -> str:
    return f'{_HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="{i}" Type="{t}" Target="{to}"/>' for i, t, to in rows) + "</Relationships>"


def _entry(name: str) -> zipfile.ZipInfo:
    """Without the time of saving, so that the same slides are the same file."""
    info = zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def write(slides: list[Slide], title: str) -> bytes:
    """The file. Slide numbers are in the corner of every slide."""
    place = f'<p:spPr><a:xfrm><a:off x="{_emu(0.6)}" y="{_emu(0.35)}"/><a:ext cx="{_emu(12.1)}" cy="{_emu(0.85)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
    heading = f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>{place}<p:txBody><a:bodyPr lIns="0" rIns="0" anchor="ctr"><a:normAutofit/></a:bodyPr><a:lstStyle/><a:p><a:r><a:rPr lang="en-US"/><a:t>Title</a:t></a:r></a:p></p:txBody></p:sp>'
    mark = (
        f'<p:sp><p:nvSpPr><p:cNvPr id="3" name="Number"/><p:cNvSpPr txBox="1"/><p:nvPr userDrawn="1"/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{_emu(11.7)}" y="{_emu(7.0)}"/><a:ext cx="{_emu(1.0)}" cy="{_emu(0.3)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
        f'<p:txBody><a:bodyPr rIns="0"/><a:lstStyle/><a:p><a:pPr algn="r"/><a:fld id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum"><a:rPr lang="en-US" sz="1100"><a:solidFill><a:srgbClr val="{SOFT}"/></a:solidFill></a:rPr><a:t>1</a:t></a:fld></a:p></p:txBody></p:sp>'
    )
    style = f'<p:txStyles><p:titleStyle><a:lvl1pPr algn="l"><a:defRPr sz="2800" b="1"><a:solidFill><a:srgbClr val="{INK}"/></a:solidFill><a:latin typeface="+mj-lt"/></a:defRPr></a:lvl1pPr></p:titleStyle><p:bodyStyle/><p:otherStyle/></p:txStyles>'
    back = '<p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
    colours = '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
    n = range(1, len(slides) + 1)
    files = {
        "[Content_Types].xml": f'{_HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/ppt/presentation.xml" ContentType="{_TYPE}.presentationml.presentation.main+xml"/><Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{_TYPE}.presentationml.slideMaster+xml"/><Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="{_TYPE}.presentationml.slideLayout+xml"/><Override PartName="/ppt/theme/theme1.xml" ContentType="{_TYPE}.theme+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        + "".join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="{_TYPE}.presentationml.slide+xml"/>' for i in n) + "</Types>",
        "_rels/.rels": _rels(("rId1", f"{_REL}/officeDocument", "ppt/presentation.xml"), ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml")),
        "docProps/core.xml": f'{_HEAD}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{_clean(title)}</dc:title></cp:coreProperties>',
        "ppt/presentation.xml": f'{_HEAD}<p:presentation {_NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>' + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 2}"/>' for i in n) + f'</p:sldIdLst><p:sldSz cx="{_emu(WIDTH)}" cy="{_emu(HEIGHT)}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>',
        "ppt/_rels/presentation.xml.rels": _rels(("rId1", f"{_REL}/slideMaster", "slideMasters/slideMaster1.xml"), ("rId2", f"{_REL}/theme", "theme/theme1.xml"), *((f"rId{i + 2}", f"{_REL}/slide", f"slides/slide{i}.xml") for i in n)),
        "ppt/theme/theme1.xml": _theme(),
        "ppt/slideMasters/slideMaster1.xml": f'{_HEAD}<p:sldMaster {_NS}><p:cSld>{back}<p:spTree>{_GROUP}{heading}{mark}</p:spTree></p:cSld>{colours}<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>{style}</p:sldMaster>',
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": _rels(("rId1", f"{_REL}/slideLayout", "../slideLayouts/slideLayout1.xml"), ("rId2", f"{_REL}/theme", "../theme/theme1.xml")),
        "ppt/slideLayouts/slideLayout1.xml": f'{_HEAD}<p:sldLayout {_NS} type="titleOnly"><p:cSld name="Title only"><p:spTree>{_GROUP}{heading.replace(place, "<p:spPr/>")}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>',
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": _rels(("rId1", f"{_REL}/slideMaster", "../slideMasters/slideMaster1.xml")),
    }
    for i, slide in zip(n, slides):
        files[f"ppt/slides/slide{i}.xml"] = slide.xml()
        files[f"ppt/slides/_rels/slide{i}.xml.rels"] = _rels(("rId1", f"{_REL}/slideLayout", "../slideLayouts/slideLayout1.xml"))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(_entry(name), text)
    return buffer.getvalue()

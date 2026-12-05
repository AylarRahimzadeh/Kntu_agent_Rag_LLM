"""Embed the pipeline figure into Hardware_Report.docx.

`mddoc` treats Markdown images as placeholders, so the PNG is inserted into the
docx package after conversion.  Run this after regenerating the docx from
Hardware_Report.md.

Usage:
    python Report/Hardware/embed_hw_figure.py
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
DOCX = ROOT / "Hardware_Report.docx"
IMG = ROOT / "fig_hw_pipeline.png"
CAPTION = "شکل ۱: معماری"

EMU = 914400
MAX_W_IN = 6.02

P_RE = re.compile(r"<w:p(?:\s[^>]*)?>.*?</w:p>", flags=re.S)
T_RE = re.compile(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", flags=re.S)

IMAGE_P = (
    '<w:p><w:pPr><w:keepNext/><w:bidi/><w:spacing w:before="180" w:after="60"/>'
    '<w:jc w:val="center"/></w:pPr><w:r><w:drawing>'
    '<wp:inline distT="0" distB="0" distL="0" distR="0">'
    '<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{pid}" name="{name}"/>'
    '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
    '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
    '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
    '<pic:nvPicPr><pic:cNvPr id="{pid}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr>'
    '<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
    '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
    '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
    "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>"
)


def para_text(fragment: str) -> str:
    return "".join(T_RE.findall(fragment)).replace("&amp;", "&")


def fit(path: Path) -> tuple[int, int]:
    with Image.open(path) as image:
        width, height = image.size
    width_in = MAX_W_IN
    height_in = MAX_W_IN * height / width
    return round(width_in * EMU), round(height_in * EMU)


def next_rel_id(rels: str) -> int:
    ids = [int(value) for value in re.findall(r'Id="rId(\d+)"', rels)]
    return (max(ids) if ids else 0) + 1


def main() -> None:
    if not DOCX.exists() or not IMG.exists():
        raise SystemExit(f"missing {DOCX if not DOCX.exists() else IMG}")

    with zipfile.ZipFile(DOCX) as archive:
        names = archive.namelist()
        files = {name: archive.read(name) for name in names}

    document = files["word/document.xml"].decode("utf-8")
    rels = files["word/_rels/document.xml.rels"].decode("utf-8")
    content_types = files["[Content_Types].xml"].decode("utf-8")

    # Force all tables to RTL column order.  mddoc emits bidiVisual off, which
    # makes tables whose first column starts with a Latin token lay out LTR.
    document = document.replace(
        '<w:bidiVisual w:val="off"/>', '<w:bidiVisual w:val="on"/>'
    )

    # Keep bibliographic numbers (years, RFC numbers, guide IDs) in Latin
    # digits and lay the reference list out left-to-right in a Latin font.
    paragraphs = list(P_RE.finditer(document))
    ref_index = None
    for index, match in enumerate(paragraphs):
        if "مراجع" in para_text(match.group(0)):
            ref_index = index
            break

    if ref_index is not None:
        table = str.maketrans(
            "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
            "01234567890123456789",
        )
        pieces = []
        last = 0
        for index, match in enumerate(paragraphs):
            pieces.append(document[last: match.start()])
            fragment = match.group(0)
            if index > ref_index:
                fragment = fragment.translate(table)
                fragment = re.sub(
                    r'w:(ascii|hAnsi|cs|eastAsia)="[^"]*"',
                    r'w:\1="Times New Roman"',
                    fragment,
                )
                fragment = fragment.replace("<w:bidi/>", '<w:bidi w:val="0"/>')
                fragment = fragment.replace("<w:rtl/>", "")
                fragment = re.sub(
                    r'<w:jc w:val="[^"]*"/>', '<w:jc w:val="left"/>', fragment
                )
            pieces.append(fragment)
            last = match.end()
        pieces.append(document[last:])
        document = "".join(pieces)

    paragraphs = list(P_RE.finditer(document))
    target = None
    for match in paragraphs:
        if CAPTION in para_text(match.group(0)):
            target = match
            break
    if target is None:
        raise SystemExit("caption paragraph not found")

    if "fig_hw_pipeline.png" in rels:
        raise SystemExit("figure is already embedded; regenerate the docx first")

    cx, cy = fit(IMG)
    rid = f"rId{next_rel_id(rels)}"
    existing_ids = [int(value) for value in re.findall(r'<wp:docPr id="(\d+)"', document)]
    pid = (max(existing_ids) if existing_ids else 9000) + 1
    image_paragraph = IMAGE_P.format(
        cx=cx, cy=cy, pid=pid, name="fig_hw_pipeline.png", rid=rid
    )
    document = (
        document[: target.start()]
        + image_paragraph
        + document[target.start():]
    )

    if 'Extension="png"' not in content_types:
        content_types = content_types.replace(
            "</Types>",
            '<Default Extension="png" ContentType="image/png"/></Types>',
        )

    rels = rels.replace(
        "</Relationships>",
        f'<Relationship Id="{rid}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
        'Target="media/fig_hw_pipeline.png"/></Relationships>',
    )

    files["word/document.xml"] = document.encode("utf-8")
    files["word/_rels/document.xml.rels"] = rels.encode("utf-8")
    files["[Content_Types].xml"] = content_types.encode("utf-8")
    files["word/media/fig_hw_pipeline.png"] = IMG.read_bytes()

    temporary = DOCX.with_suffix(".docx.tmp")
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.writestr(name, files[name])
        archive.writestr("word/media/fig_hw_pipeline.png", files["word/media/fig_hw_pipeline.png"])
    temporary.replace(DOCX)
    print(f"embedded {IMG.name} into {DOCX.name} ({cx / EMU:.2f} x {cy / EMU:.2f} in)")


if __name__ == "__main__":
    main()

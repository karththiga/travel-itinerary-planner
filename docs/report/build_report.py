"""Builds the final report (ExploreLanka-report.docx) from the chapter Markdown files.

Usage: python3 docs/report/build_report.py [--pandoc PATH]

1. Makes a reference document from pandoc's default with the report's styles: Times New Roman
   12 pt at 1.5 line spacing, numbered chapter headings that start on a new page, captions, a
   centred title page and bordered tables.
2. Runs pandoc over ch00–ch09 with numbered sections.
3. Post-processes the result: A4 page with 2.54 cm margins, centred page numbers in the footer,
   table borders and header shading, Word asked to update the contents field on opening, and the
   ZIP's folder entries removed.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHAPTERS = [
    "ch00-front-matter.md", "ch01-introduction.md", "ch02-literature-review.md",
    "ch03-requirements-methodology.md", "ch04-design.md", "ch05-implementation.md",
    "ch06-evaluation.md", "ch07-conclusion.md", "ch08-references.md", "ch09-appendices.md",
]
OUTPUT = HERE / "ExploreLanka-report.docx"
FONT = "Times New Roman"

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def run_props(size_half_points: int, bold: bool = False, italic: bool = False, color: str = "000000") -> str:
    return (f'<w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:eastAsia="{FONT}" w:cs="{FONT}"/>'
            + ("<w:b/><w:bCs/>" if bold else "") + ("<w:i/><w:iCs/>" if italic else "")
            + f'<w:color w:val="{color}"/><w:sz w:val="{size_half_points}"/><w:szCs w:val="{size_half_points}"/></w:rPr>')


def paragraph_style(style_id: str, name: str, ppr: str, rpr: str, based_on: str = "Normal",
                    next_style: str | None = None, outline: int | None = None) -> str:
    outline_xml = f'<w:outlineLvl w:val="{outline}"/>' if outline is not None else ""
    ppr = ppr.replace("</w:pPr>", outline_xml + "</w:pPr>") if outline_xml else ppr
    nxt = f'<w:next w:val="{next_style}"/>' if next_style else ""
    based = f'<w:basedOn w:val="{based_on}"/>' if based_on else ""
    return (f'<w:style w:type="paragraph" w:customStyle="1" w:styleId="{style_id}"><w:name w:val="{name}"/>'
            f'{based}{nxt}<w:qFormat/>{ppr}{rpr}</w:style>')


STYLES = {
    "Normal": paragraph_style("Normal", "Normal", '<w:pPr><w:spacing w:after="120" w:line="360" w:lineRule="auto"/></w:pPr>',
                              run_props(24), based_on=""),
    "BodyText": paragraph_style("BodyText", "Body Text", '<w:pPr><w:spacing w:before="0" w:after="160" w:line="360" w:lineRule="auto"/><w:jc w:val="both"/></w:pPr>', run_props(24)),
    "FirstParagraph": paragraph_style("FirstParagraph", "First Paragraph", "<w:pPr></w:pPr>", "", based_on="BodyText", next_style="BodyText"),
    "Compact": paragraph_style("Compact", "Compact", '<w:pPr><w:spacing w:before="40" w:after="40" w:line="276" w:lineRule="auto"/></w:pPr>', run_props(24), based_on="BodyText"),
    "Title": paragraph_style("Title", "Title", '<w:pPr><w:spacing w:before="2400" w:after="480"/><w:jc w:val="center"/></w:pPr>', run_props(40, bold=True), next_style="Subtitle"),
    "Subtitle": paragraph_style("Subtitle", "Subtitle", '<w:pPr><w:spacing w:before="0" w:after="1440"/><w:jc w:val="center"/></w:pPr>', run_props(28), next_style="BodyText"),
    "Centered": paragraph_style("Centered", "Centered", '<w:pPr><w:spacing w:before="0" w:after="200"/><w:jc w:val="center"/></w:pPr>', run_props(24)),
    "Heading1": paragraph_style("Heading1", "heading 1", '<w:pPr><w:keepNext/><w:keepLines/><w:pageBreakBefore/><w:spacing w:before="0" w:after="360"/></w:pPr>',
                                run_props(32, bold=True), next_style="BodyText", outline=0),
    "Heading2": paragraph_style("Heading2", "heading 2", '<w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="360" w:after="120"/></w:pPr>',
                                run_props(28, bold=True), next_style="BodyText", outline=1),
    "Heading3": paragraph_style("Heading3", "heading 3", '<w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="240" w:after="120"/></w:pPr>',
                                run_props(24, bold=True, italic=True), next_style="BodyText", outline=2),
    "TableCaption": paragraph_style("TableCaption", "Table Caption", '<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/></w:pPr>', run_props(22, bold=True), based_on="Caption"),
    "ImageCaption": paragraph_style("ImageCaption", "Image Caption", '<w:pPr><w:spacing w:before="80" w:after="240"/><w:jc w:val="center"/></w:pPr>', run_props(22, bold=True), based_on="Caption"),
    "CaptionedFigure": paragraph_style("CaptionedFigure", "Captioned Figure", '<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="0"/><w:jc w:val="center"/></w:pPr>', ""),
    "Figure": paragraph_style("Figure", "Figure", '<w:pPr><w:keepNext/><w:jc w:val="center"/></w:pPr>', ""),
    "TOCHeading": paragraph_style("TOCHeading", "TOC Heading", '<w:pPr><w:keepNext/><w:pageBreakBefore/><w:spacing w:before="0" w:after="360"/></w:pPr>', run_props(32, bold=True), next_style="BodyText"),
    "Bibliography": paragraph_style("Bibliography", "Bibliography", '<w:pPr><w:spacing w:after="160" w:line="300" w:lineRule="auto"/><w:ind w:left="567" w:hanging="567"/></w:pPr>', run_props(24)),
}


def replace_style(styles_xml: str, style_id: str, new_xml: str) -> str:
    pattern = re.compile(r'<w:style\b[^>]*w:styleId="%s"[^>]*>.*?</w:style>' % re.escape(style_id), re.S)
    if pattern.search(styles_xml):
        return pattern.sub(lambda _: new_xml, styles_xml, count=1)
    return styles_xml.replace("</w:styles>", new_xml + "</w:styles>")


def make_reference(pandoc: str, work: Path) -> Path:
    default = work / "default.docx"
    with open(default, "wb") as out:
        subprocess.run([pandoc, "--print-default-data-file", "reference.docx"], stdout=out, check=True)
    unpacked = work / "ref"
    with zipfile.ZipFile(default) as z:
        z.extractall(unpacked)
    styles_path = unpacked / "word" / "styles.xml"
    styles = styles_path.read_text(encoding="utf-8")
    # Document defaults: Times New Roman everywhere, including the theme fonts pandoc's styles use.
    styles = re.sub(r"<w:rFonts [^>]*/>", f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:eastAsia="{FONT}" w:cs="{FONT}"/>', styles)
    for style_id, xml in STYLES.items():
        styles = replace_style(styles, style_id, xml)
    styles_path.write_text(styles, encoding="utf-8")
    reference = work / "reference.docx"
    zip_dir(unpacked, reference)
    return reference


def zip_dir(folder: Path, target: Path) -> None:
    if target.exists():
        target.unlink()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        # [Content_Types].xml first, as Word expects; no folder entries.
        files = sorted(p for p in folder.rglob("*") if p.is_file())
        files.sort(key=lambda p: p.name != "[Content_Types].xml")
        for path in files:
            z.write(path, path.relative_to(folder).as_posix())


FOOTER = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr {W}><w:p><w:pPr><w:jc w:val="center"/></w:pPr>
<w:r><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}"/><w:sz w:val="20"/></w:rPr><w:fldChar w:fldCharType="begin"/></w:r>
<w:r><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}"/><w:sz w:val="20"/></w:rPr><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>
<w:r><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}"/><w:sz w:val="20"/></w:rPr><w:fldChar w:fldCharType="separate"/></w:r>
<w:r><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}"/><w:sz w:val="20"/></w:rPr><w:t>1</w:t></w:r>
<w:r><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}"/><w:sz w:val="20"/></w:rPr><w:fldChar w:fldCharType="end"/></w:r>
</w:p></w:ftr>'''

SECT_PR = ('<w:sectPr><w:footerReference w:type="default" r:id="rIdReportFooter"/>'
           '<w:pgSz w:w="11906" w:h="16838"/>'
           '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/>'
           '<w:titlePg/></w:sectPr>')

TABLE_BORDERS = ('<w:tblBorders><w:top w:val="single" w:sz="6" w:space="0" w:color="808080"/>'
                 '<w:left w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
                 '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="808080"/>'
                 '<w:right w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
                 '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
                 '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/></w:tblBorders>')


def post_process(docx: Path, work: Path) -> None:
    unpacked = work / "out"
    with zipfile.ZipFile(docx) as z:
        z.extractall(unpacked)
    word = unpacked / "word"
    (word / "footer1.xml").write_text(FOOTER, encoding="utf-8")

    rels_path = word / "_rels" / "document.xml.rels"
    rels = rels_path.read_text(encoding="utf-8")
    if "rIdReportFooter" not in rels:
        rels = rels.replace("</Relationships>",
                            '<Relationship Id="rIdReportFooter" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/></Relationships>')
        rels_path.write_text(rels, encoding="utf-8")

    types_path = unpacked / "[Content_Types].xml"
    types = types_path.read_text(encoding="utf-8")
    if 'Extension="png"' not in types:
        types = types.replace("<Default ", '<Default Extension="png" ContentType="image/png"/><Default ', 1)
    if "/word/footer1.xml" not in types:
        types = types.replace("</Types>",
                              '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>')
    types_path.write_text(types, encoding="utf-8")

    doc_path = word / "document.xml"
    doc = doc_path.read_text(encoding="utf-8")
    # One section: replace pandoc's final sectPr with A4, margins, the footer and no number on the title page.
    doc = re.sub(r"<w:sectPr\b.*?</w:sectPr>", "", doc, flags=re.S)
    doc = doc.replace("</w:body>", SECT_PR + "</w:body>")
    # Start every chapter, and the contents, on a new page, set on the paragraph as well as the style.
    doc = re.sub(r'<w:pStyle w:val="(Heading1|TOCHeading)" ?/>', r'<w:pStyle w:val="\1"/><w:pageBreakBefore/>', doc)
    # Borders on every table, and a shaded, bold, repeated header row.
    doc = re.sub(r"(<w:tblPr>.*?)(<w:tblLayout\b|<w:tblCellMar\b|<w:tblLook\b)", lambda m: m.group(1) + TABLE_BORDERS + m.group(2), doc, flags=re.S)
    doc = re.sub(r'<w:tblLook [^>]*/>', '<w:tblLook w:val="0020" w:firstRow="1" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="1" w:noVBand="1"/>', doc)
    doc = re.sub(r"(<w:tr>\s*<w:trPr>\s*<w:tblHeader\b[^>]*/>.*?</w:tr>)", shade_header, doc, flags=re.S)
    doc_path.write_text(doc, encoding="utf-8")

    settings_path = word / "settings.xml"
    settings = settings_path.read_text(encoding="utf-8")
    if "w:updateFields" not in settings:
        # Schema order: updateFields comes just before these elements.
        later = re.search(r"<w:(hdrShapeDefaults|footnotePr|endnotePr|compat|docVars|rsids|themeFontLang|clrSchemeMapping|decimalSymbol|listSeparator)\b", settings)
        at = later.start() if later else settings.index("</w:settings>")
        settings = settings[:at] + '<w:updateFields w:val="true"/>' + settings[at:]
        settings_path.write_text(settings, encoding="utf-8")

    zip_dir(unpacked, docx)


def shade_header(match: re.Match) -> str:
    row = match.group(1)
    shading = '<w:shd w:val="clear" w:color="auto" w:fill="E7E6E6"/>'
    row = row.replace("<w:tcPr />", f"<w:tcPr>{shading}</w:tcPr>").replace("<w:tcPr/>", f"<w:tcPr>{shading}</w:tcPr>")
    row = re.sub(r"<w:tcPr>(?!<w:shd)", f"<w:tcPr>{shading}", row)
    return re.sub(r"<w:r>\s*<w:t\b", "<w:r><w:rPr><w:b/><w:bCs/></w:rPr><w:t", row)


def proportional_widths(markdown: str) -> str:
    """Rewrites each pipe table's separator row so column widths follow the cells' text length.

    Pandoc sizes wide pipe-table columns by the dashes in the separator row, which are equal here.
    """
    lines = markdown.split("\n")
    out, i = [], 0
    while i < len(lines):
        if (i + 1 < len(lines) and lines[i].startswith("|") and re.fullmatch(r"\|(\s*:?-+:?\s*\|)+", lines[i + 1].strip())):
            j = i + 2
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            rows = [split_row(line) for line in [lines[i]] + lines[i + 2:j]]
            columns = len(rows[0])
            weights = []
            for c in range(columns):
                cells = [len(re.sub(r"[*`]", "", r[c])) for r in rows if c < len(r)]
                body = cells[1:] or [0]
                weights.append(max(8.0, cells[0] * 0.8, 0.5 * sum(body) / len(body) + 0.5 * max(body)))
            # Square-root damping keeps a column of long sentences from squeezing the others.
            weights = [w ** 0.5 for w in weights]
            total = sum(weights)
            dashes = [max(3, round(60 * w / total)) for w in weights]
            out += [lines[i], "|" + "|".join("-" * d for d in dashes) + "|"] + lines[i + 2:j]
            i = j
        else:
            out.append(lines[i])
            i += 1
    return "\n".join(out)


def split_row(line: str) -> list[str]:
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pandoc", default=shutil.which("pandoc") or "/opt/anaconda3/bin/pandoc")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        reference = make_reference(args.pandoc, work)
        sources = []
        for name in CHAPTERS:
            target = work / name
            target.write_text(proportional_widths((HERE / name).read_text(encoding="utf-8")), encoding="utf-8")
            sources.append(str(target))
        subprocess.run([
            args.pandoc, *sources,
            "--from", "markdown+pipe_tables+table_captions+implicit_figures+fenced_divs+raw_attribute",
            "--to", "docx", "--number-sections", "--reference-doc", str(reference),
            "--resource-path", str(HERE), "--metadata", "lang=en-GB", "-o", str(OUTPUT),
        ], check=True, cwd=HERE)
        post_process(OUTPUT, work)
    print(f"Wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

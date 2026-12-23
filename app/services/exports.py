"""Convert a Markdown report to Word or PDF with pandoc and Typst."""

import asyncio
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory

import pypandoc
import typst


class ReportFormat(StrEnum):
    markdown = "md"
    word = "docx"
    pdf = "pdf"


CONTENT_TYPES = {
    ReportFormat.markdown: "text/markdown; charset=utf-8",
    ReportFormat.word: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ReportFormat.pdf: "application/pdf",
}


# Images in a report point to the web or to local files. Only their description is kept.
_REPLACE_IMAGES = "function Image(image) return image.caption end"


async def export_report(markdown: str, report_format: ReportFormat) -> bytes:
    if report_format is ReportFormat.markdown:
        return markdown.encode()
    return await asyncio.to_thread(_convert, markdown, report_format)


def _convert(markdown: str, report_format: ReportFormat) -> bytes:
    with TemporaryDirectory() as folder:
        # Reports quote web pages. Raw HTML and Typst code in them must stay plain text, and
        # the sandbox stops pandoc from reading local files that a report refers to.
        source_format = "markdown-raw_html-raw_attribute-raw_tex"
        is_pdf = report_format is ReportFormat.pdf
        image_filter = Path(folder) / "replace_images.lua"
        image_filter.write_text(_REPLACE_IMAGES, encoding="utf-8")
        output = Path(folder) / ("report.typ" if is_pdf else "report.docx")
        pypandoc.convert_text(
            markdown,
            "typst" if is_pdf else "docx",
            format=source_format,
            outputfile=str(output),
            extra_args=["--standalone", "--sandbox", f"--lua-filter={image_filter}"],
        )
        if is_pdf:
            pdf: bytes = typst.compile(str(output), root=folder)
            return pdf
        return output.read_bytes()

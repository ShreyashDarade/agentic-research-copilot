"""Render model-written Markdown as safe HTML with clickable citations."""

import re

import nh3
from markdown_it import MarkdownIt
from markupsafe import Markup

_markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
_CITATION = re.compile(r"\[([ES]\d+(?:,\s*[ES]\d+)*)\]")


def render_markdown(text: str, anchor_prefix: str = "") -> Markup:
    # Reports quote untrusted web pages, so the HTML is sanitised before it is marked safe.
    html = nh3.clean(_markdown.render(text))

    def link(match: re.Match[str]) -> str:
        # The pattern allows only letters and digits that are safe inside an attribute.
        evidence_ids = re.split(r",\s*", match[1])
        links = (f'<a href="#{anchor_prefix}{item}">{item}</a>' for item in evidence_ids)
        return f'<span class="citation">[{", ".join(links)}]</span>'

    return Markup(_CITATION.sub(link, html))  # noqa: S704
 
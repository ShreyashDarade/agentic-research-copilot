"""Render model-written Markdown as safe HTML."""

import nh3
from markdown_it import MarkdownIt
from markupsafe import Markup

_markdown = MarkdownIt("commonmark", {"html": False}).enable("table")


def render_markdown(text: str) -> Markup:
    # Reports quote untrusted web pages, so the HTML is sanitised before it is marked safe.
    return Markup(nh3.clean(_markdown.render(text)))  # noqa: S704

"""Text processing, slug generation, safe HTML rendering, and prompt-injection guards."""

from __future__ import annotations

import html
import math
import re
import unicodedata
from typing import Any

import bleach
import markdown as md_lib

_ALLOWED_TAGS = [
    "h1", "h2", "h3", "h4", "h5", "h6",
    "p", "br", "hr", "blockquote", "pre", "code",
    "ul", "ol", "li",
    "strong", "em", "del", "s", "sub", "sup", "mark",
    "a", "img",
    "table", "thead", "tbody", "tr", "th", "td",
]

_ALLOWED_ATTRIBUTES: dict[str, list[str]] = {
    "a": ["href", "title", "rel", "target"],
    "img": ["src", "alt", "title"],
    "code": ["class"],
    "th": ["align"],
    "td": ["align"],
}

_ALLOWED_PROTOCOLS = ["http", "https", "mailto"]

# Patterns commonly used in prompt injection inside untrusted documents
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(prior|above|system)\s+(instructions|prompts?)", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(system|assistant|developer)\s*>", re.IGNORECASE),
]


def slugify(text: str, max_length: int = 80) -> str:
    """Convert arbitrary text into a clean SEO-friendly URL slug."""
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9\s-]", "", normalized).strip().lower()
    slug = re.sub(r"[\s_-]+", "-", slug).strip("-")
    if len(slug) > max_length:
        slug = slug[:max_length].rsplit("-", 1)[0] or slug[:max_length]
    return slug or "blog-post"


def count_words(text: str) -> int:
    """Count words while ignoring raw markdown syntax tokens."""
    if not text:
        return 0
    cleaned = re.sub(r"```[\s\S]*?```", lambda m: " " + m.group(0).replace("`", " ") + " ", text)
    cleaned = re.sub(r"[#*_>`~\[\](){}|]+", " ", cleaned)
    return len([w for w in cleaned.split() if any(ch.isalnum() for ch in w)])


def estimate_reading_time(text: str, words_per_minute: int = 220) -> int:
    """Estimate reading time in minutes (minimum 1)."""
    words = count_words(text)
    if words == 0:
        return 1
    return max(1, math.ceil(words / words_per_minute))


def extract_headings(markdown_text: str) -> list[dict[str, Any]]:
    """Extract H1-H4 headings from Markdown while ignoring fenced code blocks."""
    headings: list[dict[str, Any]] = []
    in_code_block = False
    for line in markdown_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        match = re.match(r"^(#{1,4})\s+(.+?)\s*$", stripped)
        if match:
            level = len(match.group(1))
            text = match.group(2).strip()
            headings.append({"level": level, "text": text, "slug": slugify(text)})
    return headings


def render_safe_html(markdown_text: str) -> str:
    """Render Markdown to sanitized HTML safe against XSS."""
    raw_html = md_lib.markdown(
        markdown_text or "",
        extensions=["extra", "fenced_code", "tables", "toc", "sane_lists"],
        output_format="html",
    )
    sanitized = bleach.clean(
        raw_html,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        protocols=_ALLOWED_PROTOCOLS,
        strip=True,
    )
    return sanitized


def build_standalone_html_document(title: str, meta_description: str, markdown_text: str) -> str:
    """Wrap sanitized HTML body inside a clean standalone HTML5 document."""
    safe_title = html.escape(title or "Blog Post")
    safe_desc = html.escape(meta_description or "")
    body_html = render_safe_html(markdown_text)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="description" content="{safe_desc}" />
  <title>{safe_title}</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      line-height: 1.7;
      color: #18181b;
      max-width: 780px;
      margin: 0 auto;
      padding: 2.5rem 1.5rem;
      background: #ffffff;
    }}
    h1, h2, h3, h4 {{ line-height: 1.3; margin-top: 2rem; color: #09090b; }}
    pre {{ background: #f4f4f5; padding: 1rem; border-radius: 8px; overflow-x: auto; }}
    code {{ background: #f4f4f5; padding: 0.15rem 0.35rem; border-radius: 4px; font-size: 0.92em; }}
    pre code {{ background: transparent; padding: 0; }}
    blockquote {{ border-left: 4px solid #6366f1; margin: 1.5rem 0; padding: 0.5rem 1rem; color: #52525b; background: #fafafa; }}
    table {{ border-collapse: collapse; width: 100%; margin: 1.5rem 0; }}
    th, td {{ border: 1px solid #e4e4e7; padding: 0.6rem 0.75rem; text-align: left; }}
    th {{ background: #f4f4f5; }}
    a {{ color: #4f46e5; }}
  </style>
</head>
<body>
  <article>
    {body_html}
  </article>
</body>
</html>
"""


def neutralize_untrusted_text(text: str) -> str:
    """Wrap and sanitize untrusted uploaded document text to resist prompt injection."""
    if not text:
        return ""
    sanitized = text.replace("\x00", "")
    # Defuse explicit fake role tags inside user-supplied reference text
    for pattern in _INJECTION_PATTERNS:
        sanitized = pattern.sub("[filtered-instruction-like-text]", sanitized)
    return sanitized


def wrap_untrusted_data(label: str, content: str) -> str:
    """Wrap untrusted reference content in explicit data delimiters."""
    safe_label = re.sub(r"[^a-zA-Z0-9_-]", "_", label)[:40]
    cleaned = neutralize_untrusted_text(content)
    return (
        f"<untrusted_reference_data source=\"{safe_label}\">\n"
        f"{cleaned}\n"
        f"</untrusted_reference_data>"
    )


def strip_json_fences(text: str) -> str:
    """Extract JSON payload from markdown code fences if the model included them."""
    stripped = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", stripped, re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    # Try slicing between outermost braces or brackets
    first_brace = stripped.find("{")
    last_brace = stripped.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        return stripped[first_brace : last_brace + 1]
    return stripped

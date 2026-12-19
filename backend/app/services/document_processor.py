"""Safe reference document parsing, validation, and boundary-preserving chunking."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.services.token_manager import TokenBudgetManager
from app.utils.text import neutralize_untrusted_text

ALLOWED_EXTENSIONS = {".txt", ".md", ".markdown", ".pdf", ".docx"}


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    name = Path(filename or "document.txt").name
    cleaned = re.sub(r"[^a-zA-Z0-9._ -]", "_", name).strip()
    return cleaned[:180] or "document.txt"


def validate_upload(filename: str, content_bytes: bytes) -> str:
    """Validate upload extension and size limits."""
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise AppError(
            f"Unsupported file type '{ext}'. Allowed formats: {allowed}.",
            status_code=400,
            code="unsupported_file_type",
        )
    if not content_bytes:
        raise AppError("Uploaded file is empty.", status_code=400, code="empty_file")
    if len(content_bytes) > settings.max_upload_bytes:
        raise AppError(
            f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
            status_code=413,
            code="file_too_large",
        )
    return safe_name


def extract_text_from_bytes(filename: str, content_bytes: bytes) -> str:
    """Extract plain text from .txt, .md, .pdf, or .docx bytes safely."""
    ext = Path(filename).suffix.lower()
    if ext in {".txt", ".md", ".markdown"}:
        try:
            text = content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = content_bytes.decode("latin-1", errors="replace")
        return neutralize_untrusted_text(text).strip()

    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise AppError("PDF parsing dependency (pypdf) is not installed.", status_code=500) from exc
        try:
            reader = PdfReader(io.BytesIO(content_bytes))
            pages = []
            for idx, page in enumerate(reader.pages):
                page_text = page.extract_text() or ""
                if page_text.strip():
                    pages.append(f"## Page {idx + 1}\n\n{page_text.strip()}")
            return neutralize_untrusted_text("\n\n".join(pages)).strip()
        except Exception as exc:
            raise AppError(f"Could not parse PDF document: {exc}", status_code=400, code="parse_error") from exc

    if ext == ".docx":
        try:
            from docx import Document
        except ImportError as exc:
            raise AppError("DOCX parsing dependency (python-docx) is not installed.", status_code=500) from exc
        try:
            doc = Document(io.BytesIO(content_bytes))
            lines: list[str] = []
            for para in doc.paragraphs:
                txt = para.text.strip()
                if not txt:
                    continue
                style_name = (para.style.name or "").lower() if para.style else ""
                if "heading 1" in style_name:
                    lines.append(f"# {txt}")
                elif "heading 2" in style_name:
                    lines.append(f"## {txt}")
                elif "heading 3" in style_name:
                    lines.append(f"### {txt}")
                else:
                    lines.append(txt)
            return neutralize_untrusted_text("\n\n".join(lines)).strip()
        except Exception as exc:
            raise AppError(f"Could not parse DOCX document: {exc}", status_code=400, code="parse_error") from exc

    raise AppError(f"Unsupported file format: {ext}", status_code=400, code="unsupported_file_type")


def chunk_document(
    text: str,
    token_manager: TokenBudgetManager,
    max_chunk_tokens: int = 1200,
    overlap_tokens: int = 120,
) -> list[dict[str, Any]]:
    """Split extracted document text into indexed chunks preserving section boundaries."""
    chunks = token_manager.chunk_text(
        text,
        max_chunk_tokens=max_chunk_tokens,
        overlap_tokens=overlap_tokens,
    )
    results: list[dict[str, Any]] = []
    for idx, chunk in enumerate(chunks):
        results.append(
            {
                "chunk_index": idx,
                "content": chunk,
                "estimated_tokens": token_manager.estimate_tokens(chunk),
            }
        )
    return results

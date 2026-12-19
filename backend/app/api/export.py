"""Blog export endpoints: Markdown and sanitized standalone HTML."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.api.deps import get_owned_blog
from app.models import BlogProject
from app.utils.text import build_standalone_html_document, slugify

router = APIRouter(prefix="/api/blogs/{blog_id}/export", tags=["Export"])


@router.get("/markdown")
async def export_markdown(blog: BlogProject = Depends(get_owned_blog)) -> Response:
    """Export the blog post as a Markdown file with YAML frontmatter."""
    filename = f"{slugify(blog.slug or blog.title or blog.topic)}.md"
    kw_yaml = ", ".join(f'"{k}"' for k in (blog.keywords or []))
    safe_title = (blog.title or blog.topic).replace('"', '\\"')
    safe_desc = (blog.meta_description or "").replace('"', '\\"')
    frontmatter = (
        f"---\n"
        f'title: "{safe_title}"\n'
        f'slug: "{blog.slug}"\n'
        f'description: "{safe_desc}"\n'
        f'category: "{blog.category}"\n'
        f"keywords: [{kw_yaml}]\n"
        f"reading_time_minutes: {blog.reading_time_minutes}\n"
        f"word_count: {blog.word_count}\n"
        f"---\n\n"
    )
    body = blog.final_content or f"# {blog.title or blog.topic}\n"
    full_md = frontmatter + body.lstrip()

    return Response(
        content=full_md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/html")
async def export_html(blog: BlogProject = Depends(get_owned_blog)) -> Response:
    """Export the blog post as a sanitized standalone HTML5 document."""
    filename = f"{slugify(blog.slug or blog.title or blog.topic)}.html"
    html_doc = build_standalone_html_document(
        title=blog.title or blog.topic,
        meta_description=blog.meta_description or "",
        markdown_text=blog.final_content or f"# {blog.title or blog.topic}\n",
    )
    return Response(
        content=html_doc,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

"""Agent 8: Final Output Generator — builds final polished article, metadata, and DB snapshot."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import BlogProject, BlogVersion
from app.schemas.agent import QualityReport, SEOMetadata
from app.utils.text import count_words, estimate_reading_time, slugify


class FinalOutputGenerator:
    """Produces final polished Markdown with FAQs, clearly marked link suggestions, and version snapshot."""

    def assemble_final_markdown(
        self,
        title: str,
        body_markdown: str,
        seo_data: SEOMetadata | None = None,
        include_faq: bool = True,
        verified_sources: list[dict[str, str]] | None = None,
    ) -> str:
        """Merge title, main body, optional FAQ, verified sources, and clearly labeled link suggestions."""
        content = body_markdown.strip()

        # Replace or prepend H1 with optimized title
        lines = content.splitlines()
        if lines and lines[0].startswith("# "):
            lines[0] = f"# {title.strip()}"
            content = "\n".join(lines).strip()
        else:
            content = f"# {title.strip()}\n\n{content}"

        # Append FAQ section if not already written and SEO produced FAQs
        if include_faq and seo_data and seo_data.faqs:
            lower_content = content.lower()
            if "## frequently asked questions" not in lower_content and "## faq" not in lower_content:
                faq_lines = ["## Frequently Asked Questions"]
                for item in seo_data.faqs:
                    faq_lines.append(f"\n### {item.question.strip()}\n\n{item.answer.strip()}")
                content = content + "\n\n" + "\n".join(faq_lines)

        # Append verified sources block ONLY when real sources exist
        if verified_sources:
            unique_sources: dict[str, str] = {}
            for src in verified_sources:
                url = (src.get("url") or "").strip()
                name = (src.get("name") or url).strip()
                if url and url not in unique_sources:
                    unique_sources[url] = name
            if unique_sources:
                src_lines = ["## Sources & References"]
                for url, name in unique_sources.items():
                    src_lines.append(f"- [{name}]({url})")
                content = content + "\n\n" + "\n".join(src_lines)

        # Append clearly labeled editorial link suggestions (never disguised as citations)
        if seo_data and seo_data.suggested_links:
            link_lines = [
                "---",
                "",
                "## Suggested Internal & External Links *(Editorial Suggestions — Review Before Publishing)*",
            ]
            for link in seo_data.suggested_links:
                kind = "Internal" if link.link_type == "internal" else "External"
                link_lines.append(
                    f"- **[{kind}]** Anchor: *\"{link.anchor_text}\"* -> Suggested target: `{link.suggested_target}` — {link.rationale}"
                )
            content = content + "\n\n" + "\n".join(link_lines)

        return content.strip() + "\n"

    def persist_final_output(
        self,
        db: Session,
        blog: BlogProject,
        final_markdown: str,
        seo_data: SEOMetadata | None,
        quality_report: QualityReport | None,
        change_note: str = "AI pipeline completed generation",
    ) -> BlogProject:
        """Persist final blog content, metadata, quality report, and immutable version snapshot."""
        if seo_data:
            blog.title = seo_data.optimized_title.strip() or blog.title
            blog.slug = slugify(seo_data.slug or blog.title)
            blog.meta_description = seo_data.meta_description.strip()
            blog.seo_data = seo_data.model_dump()
        else:
            blog.slug = slugify(blog.slug or blog.title or blog.topic)

        if quality_report:
            blog.quality_report = quality_report.model_dump()

        blog.final_content = final_markdown
        blog.word_count = count_words(final_markdown)
        blog.reading_time_minutes = estimate_reading_time(final_markdown)
        blog.status = "completed"

        latest_version = (
            db.query(BlogVersion)
            .filter(BlogVersion.blog_id == blog.id)
            .order_by(BlogVersion.version_number.desc())
            .first()
        )
        next_num = (latest_version.version_number + 1) if latest_version else 1

        snapshot = BlogVersion(
            blog_id=blog.id,
            version_number=next_num,
            title=blog.title,
            content=final_markdown,
            metadata_json={
                "slug": blog.slug,
                "meta_description": blog.meta_description,
                "word_count": blog.word_count,
                "reading_time_minutes": blog.reading_time_minutes,
                "quality_score": quality_report.overall_score if quality_report else None,
            },
            change_note=change_note,
        )
        db.add(snapshot)
        db.add(blog)
        db.commit()
        db.refresh(blog)
        return blog

import { useState } from "react";
import { ArrowDown, ArrowUp, Plus, Trash2, CheckCircle2, Sparkles } from "lucide-react";
import type { BlogOutline, OutlineSection } from "@/types";
import { Button, Card, Input, Textarea, Badge } from "@/components/ui";

interface OutlineEditorProps {
  outline: BlogOutline;
  onChange: (updated: BlogOutline) => void;
  onApproveAndGenerate: () => void;
  onRegenerateOutline: () => void;
  submitting: boolean;
  regenerating: boolean;
}

export function OutlineEditor({
  outline,
  onChange,
  onApproveAndGenerate,
  onRegenerateOutline,
  submitting,
  regenerating,
}: OutlineEditorProps) {
  const [newFaq, setNewFaq] = useState("");
  const totalWords = outline.sections.reduce((acc, s) => acc + (Number(s.target_words) || 0), 0);

  const updateSection = (idx: number, patch: Partial<OutlineSection>) => {
    const next = outline.sections.map((s, i) => (i === idx ? { ...s, ...patch } : s));
    onChange({ ...outline, sections: next, estimated_total_words: next.reduce((a, b) => a + b.target_words, 0) });
  };

  const moveSection = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= outline.sections.length) return;
    const next = [...outline.sections];
    [next[idx], next[target]] = [next[target], next[idx]];
    const normalized = next.map((s, i) => ({ ...s, section_index: i }));
    onChange({ ...outline, sections: normalized });
  };

  const removeSection = (idx: number) => {
    if (outline.sections.length <= 2) return;
    const next = outline.sections.filter((_, i) => i !== idx).map((s, i) => ({ ...s, section_index: i }));
    onChange({
      ...outline,
      sections: next,
      estimated_total_words: next.reduce((a, b) => a + b.target_words, 0),
    });
  };

  const addSection = () => {
    const nextSec: OutlineSection = {
      section_index: outline.sections.length,
      heading: "New Section",
      level: 2,
      objective: "Describe what this section should accomplish.",
      key_points: [],
      target_words: 250,
      include_elements: ["example"],
      subheadings: [],
    };
    const next = [...outline.sections, nextSec];
    onChange({
      ...outline,
      sections: next,
      estimated_total_words: next.reduce((a, b) => a + b.target_words, 0),
    });
  };

  const addFaq = () => {
    const q = newFaq.trim();
    if (!q) return;
    onChange({ ...outline, faq_questions: [...outline.faq_questions, q] });
    setNewFaq("");
  };

  return (
    <div className="space-y-6">
      <Card className="p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-zinc-900">Review &amp; Approve Blog Outline</h2>
            <p className="text-sm text-zinc-500">
              Edit headings, objectives, or reorder sections before section-by-section writing begins.
            </p>
          </div>
          <Badge tone="brand">{totalWords.toLocaleString()} est. words · {outline.sections.length} sections</Badge>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Input
            label="Blog Title"
            value={outline.title}
            onChange={(e) => onChange({ ...outline, title: e.target.value })}
          />
          <Input
            label="URL Slug"
            value={outline.slug}
            onChange={(e) => onChange({ ...outline, slug: e.target.value })}
          />
        </div>

        <Textarea
          label="Meta Description"
          rows={2}
          value={outline.meta_description}
          onChange={(e) => onChange({ ...outline, meta_description: e.target.value })}
          hint={`${outline.meta_description.length}/160 characters recommended`}
        />

        {outline.hook_idea && (
          <div className="rounded-xl bg-brand-50/70 border border-brand-100 p-3.5 text-sm text-brand-900">
            <span className="font-semibold">Opening Hook Idea:</span> {outline.hook_idea}
          </div>
        )}
      </Card>

      <div className="space-y-3">
        {outline.sections.map((section, idx) => (
          <Card key={idx} className="p-4 sm:p-5 space-y-3">
            <div className="flex flex-wrap items-center gap-2 justify-between">
              <div className="flex items-center gap-2">
                <span className="h-6 w-6 rounded-md bg-zinc-900 text-white text-xs font-semibold flex items-center justify-center">
                  {idx + 1}
                </span>
                <select
                  value={section.level}
                  onChange={(e) => updateSection(idx, { level: Number(e.target.value) })}
                  className="text-xs font-mono border border-zinc-200 rounded-md px-2 py-1 bg-zinc-50"
                >
                  <option value={2}>H2</option>
                  <option value={3}>H3</option>
                </select>
                {section.include_elements.map((el) => (
                  <Badge key={el} tone="neutral">
                    {el}
                  </Badge>
                ))}
              </div>
              <div className="flex items-center gap-1">
                <input
                  type="number"
                  min={50}
                  max={1500}
                  step={50}
                  value={section.target_words}
                  onChange={(e) => updateSection(idx, { target_words: Math.max(50, Number(e.target.value) || 200) })}
                  className="w-20 h-8 text-xs text-right border border-zinc-200 rounded-md px-2"
                  aria-label="Target words"
                />
                <span className="text-xs text-zinc-400 mr-2">words</span>
                <button
                  type="button"
                  onClick={() => moveSection(idx, -1)}
                  disabled={idx === 0}
                  className="p-1.5 rounded-md text-zinc-500 hover:bg-zinc-100 disabled:opacity-30"
                  title="Move up"
                >
                  <ArrowUp className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => moveSection(idx, 1)}
                  disabled={idx === outline.sections.length - 1}
                  className="p-1.5 rounded-md text-zinc-500 hover:bg-zinc-100 disabled:opacity-30"
                  title="Move down"
                >
                  <ArrowDown className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => removeSection(idx)}
                  disabled={outline.sections.length <= 2}
                  className="p-1.5 rounded-md text-rose-500 hover:bg-rose-50 disabled:opacity-30"
                  title="Remove section"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>

            <Input
              value={section.heading}
              onChange={(e) => updateSection(idx, { heading: e.target.value })}
              placeholder="Section heading"
              className="font-medium"
            />

            <Textarea
              rows={2}
              value={section.objective}
              onChange={(e) => updateSection(idx, { objective: e.target.value })}
              placeholder="What this section should cover..."
            />

            <Input
              value={section.key_points.join(", ")}
              onChange={(e) =>
                updateSection(idx, {
                  key_points: e.target.value
                    .split(",")
                    .map((p) => p.trim())
                    .filter(Boolean),
                })
              }
              placeholder="Key points (comma-separated)"
              className="text-xs h-9"
            />
          </Card>
        ))}

        <Button variant="outline" onClick={addSection} icon={<Plus className="h-4 w-4" />} className="w-full">
          Add Section
        </Button>
      </div>

      <Card className="p-5 space-y-3">
        <h3 className="text-sm font-semibold text-zinc-900">FAQ Questions ({outline.faq_questions.length})</h3>
        <div className="space-y-2">
          {outline.faq_questions.map((q, i) => (
            <div key={i} className="flex items-center gap-2">
              <Input
                value={q}
                onChange={(e) => {
                  const next = outline.faq_questions.map((item, j) => (j === i ? e.target.value : item));
                  onChange({ ...outline, faq_questions: next });
                }}
              />
              <button
                type="button"
                onClick={() =>
                  onChange({ ...outline, faq_questions: outline.faq_questions.filter((_, j) => j !== i) })
                }
                className="p-2 text-rose-500 hover:bg-rose-50 rounded-lg"
                title="Remove FAQ"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))}
        </div>
        <div className="flex gap-2">
          <Input
            value={newFaq}
            onChange={(e) => setNewFaq(e.target.value)}
            placeholder="Add another FAQ question..."
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                addFaq();
              }
            }}
          />
          <Button variant="outline" type="button" onClick={addFaq}>
            Add
          </Button>
        </div>
      </Card>

      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 pt-2">
        <Button
          variant="outline"
          onClick={onRegenerateOutline}
          loading={regenerating}
          disabled={submitting}
          icon={<Sparkles className="h-4 w-4" />}
        >
          Regenerate Outline
        </Button>
        <Button
          size="lg"
          onClick={onApproveAndGenerate}
          loading={submitting}
          disabled={regenerating}
          icon={<CheckCircle2 className="h-4 w-4" />}
        >
          Approve Outline &amp; Start Writing
        </Button>
      </div>
    </div>
  );
}

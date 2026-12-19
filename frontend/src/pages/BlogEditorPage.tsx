import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Activity,
  Award,
  Check,
  Copy,
  Download,
  FileCode2,
  History,
  RefreshCw,
  Save,
  SearchCheck,
  Sparkles,
  Wand2,
} from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { MarkdownPreview } from "@/components/blog/MarkdownPreview";
import { Badge, Button, Card, Input, Modal, Spinner, Textarea } from "@/components/ui";
import { useToast } from "@/contexts/ToastContext";
import { blogsApi, editingApi, exportApi } from "@/services/api";
import type { BlogDetail, ImproveAction } from "@/types";
import {
  countWords,
  downloadBlob,
  extractApiError,
  extractMarkdownHeadings,
  formatRelativeDate,
} from "@/utils/helpers";

export function BlogEditorPage() {
  const { blogId } = useParams<{ blogId: string }>();
  const toast = useToast();
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const [blog, setBlog] = useState<BlogDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [title, setTitle] = useState("");
  const [slug, setSlug] = useState("");
  const [metaDesc, setMetaDesc] = useState("");
  const [content, setContent] = useState("");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [viewMode, setViewMode] = useState<"split" | "edit" | "preview">("split");
  const [sideTab, setSideTab] = useState<"outline" | "seo" | "quality" | "versions">("outline");

  // AI tools state
  const [optimizingSEO, setOptimizingSEO] = useState(false);
  const [regenTarget, setRegenTarget] = useState<{ index: number; heading: string } | null>(null);
  const [regenInstructions, setRegenInstructions] = useState("");
  const [regenerating, setRegenerating] = useState(false);

  const [aiModalOpen, setAiModalOpen] = useState(false);
  const [selectedSnippet, setSelectedSnippet] = useState("");
  const [aiAction, setAiAction] = useState<ImproveAction>("improve");
  const [aiTone, setAiTone] = useState("Professional and conversational");
  const [aiExtra, setAiExtra] = useState("");
  const [aiBusy, setAiBusy] = useState(false);
  const [aiResult, setAiResult] = useState("");

  const loadBlog = useCallback(async () => {
    if (!blogId) return;
    setLoading(true);
    try {
      const data = await blogsApi.get(blogId);
      setBlog(data);
      setTitle(data.title || data.topic);
      setSlug(data.slug || "");
      setMetaDesc(data.meta_description || "");
      setContent(data.final_content || "");
      setAiTone(data.tone || "Professional and conversational");
      setDirty(false);
    } catch (err) {
      toast.error(extractApiError(err, "Failed to load blog project."));
    } finally {
      setLoading(false);
    }
  }, [blogId, toast]);

  useEffect(() => {
    loadBlog();
  }, [loadBlog]);

  const handleSave = async () => {
    if (!blogId) return;
    setSaving(true);
    try {
      const updated = await blogsApi.update(blogId, {
        title,
        slug,
        meta_description: metaDesc,
        final_content: content,
        change_note: "Saved edits in Blog Editor",
      });
      setBlog(updated);
      setDirty(false);
      toast.success("Changes saved.");
    } catch (err) {
      toast.error(extractApiError(err, "Could not save changes."));
    } finally {
      setSaving(false);
    }
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      toast.success("Markdown copied to clipboard.");
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error("Clipboard permission denied.");
    }
  };

  const handleExportMD = async () => {
    if (!blogId) return;
    try {
      const blob = await exportApi.markdown(blogId);
      downloadBlob(blob, `${slug || "blog-post"}.md`);
      toast.success("Downloaded Markdown file.");
    } catch (err) {
      toast.error(extractApiError(err, "Export failed."));
    }
  };

  const handleExportHTML = async () => {
    if (!blogId) return;
    try {
      const blob = await exportApi.html(blogId);
      downloadBlob(blob, `${slug || "blog-post"}.html`);
      toast.success("Exported sanitized HTML file.");
    } catch (err) {
      toast.error(extractApiError(err, "Export failed."));
    }
  };

  const handleOptimizeSEO = async () => {
    if (!blogId) return;
    setOptimizingSEO(true);
    try {
      const res = await editingApi.optimizeSEO(blogId);
      setTitle(res.title);
      setSlug(res.slug);
      setMetaDesc(res.meta_description);
      setBlog((prev) => (prev ? { ...prev, seo_data: res.seo_data, title: res.title, slug: res.slug, meta_description: res.meta_description } : prev));
      setSideTab("seo");
      toast.success("SEO metadata refreshed!");
    } catch (err) {
      toast.error(extractApiError(err, "SEO optimization failed."));
    } finally {
      setOptimizingSEO(false);
    }
  };

  const handleRegenerateSection = async () => {
    if (!blogId || !regenTarget) return;
    setRegenerating(true);
    try {
      const updated = await editingApi.regenerateSection(blogId, regenTarget.index, regenInstructions);
      setBlog(updated);
      setContent(updated.final_content);
      setDirty(false);
      setRegenTarget(null);
      setRegenInstructions("");
      toast.success(`Regenerated section: ${regenTarget.heading}`);
    } catch (err) {
      toast.error(extractApiError(err, "Section regeneration failed."));
    } finally {
      setRegenerating(false);
    }
  };

  const openImproveModal = () => {
    const el = textareaRef.current;
    let selected = "";
    if (el && el.selectionStart !== el.selectionEnd) {
      selected = content.slice(el.selectionStart, el.selectionEnd).trim();
    }
    setSelectedSnippet(selected);
    setAiResult("");
    setAiModalOpen(true);
  };

  const runAiImprove = async () => {
    if (!blogId || selectedSnippet.trim().length < 5) {
      toast.error("Paste or select at least a short sentence to transform.");
      return;
    }
    setAiBusy(true);
    try {
      const res = await editingApi.improveContent(blogId, {
        selected_text: selectedSnippet,
        action: aiAction,
        tone: aiAction === "change_tone" ? aiTone : undefined,
        instructions: aiExtra,
      });
      setAiResult(res.improved_text);
    } catch (err) {
      toast.error(extractApiError(err, "AI transformation failed."));
    } finally {
      setAiBusy(false);
    }
  };

  const applyAiResult = () => {
    if (!aiResult) return;
    if (selectedSnippet && content.includes(selectedSnippet)) {
      setContent(content.replace(selectedSnippet, aiResult));
      setDirty(true);
      toast.success("Replaced selected passage in editor.");
    } else {
      navigator.clipboard.writeText(aiResult).catch(() => {});
      toast.info("Copied improved text to clipboard (exact match not found in editor).");
    }
    setAiModalOpen(false);
  };

  if (loading) {
    return (
      <div className="min-h-screen flex flex-col bg-zinc-50">
        <Navbar />
        <div className="flex-1 flex items-center justify-center">
          <Spinner label="Loading blog editor..." />
        </div>
      </div>
    );
  }

  if (!blog || !blogId) {
    return (
      <div className="min-h-screen flex flex-col bg-zinc-50">
        <Navbar />
        <div className="flex-1 flex items-center justify-center p-6">
          <Card className="p-8 text-center">
            <p className="text-zinc-700">Blog project not found.</p>
            <Link to="/dashboard" className="mt-4 inline-block">
              <Button>Back to Dashboard</Button>
            </Link>
          </Card>
        </div>
      </div>
    );
  }

  const liveWords = countWords(content);
  const liveReadMin = Math.max(1, Math.ceil(liveWords / 220));
  const headings = extractMarkdownHeadings(content);

  return (
    <div className="min-h-screen flex flex-col bg-zinc-50">
      <Navbar />

      {/* Action Toolbar */}
      <div className="border-b border-zinc-200 bg-white sticky top-16 z-30">
        <div className="max-w-[1600px] mx-auto px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0 flex-1">
            <input
              value={title}
              onChange={(e) => {
                setTitle(e.target.value);
                setDirty(true);
              }}
              className="text-base sm:text-lg font-bold text-zinc-950 bg-transparent border-b border-transparent hover:border-zinc-300 focus:border-brand-500 focus:outline-none truncate min-w-0 flex-1 py-0.5"
              aria-label="Blog title"
            />
            <Badge tone="neutral" className="hidden sm:inline-flex">
              {liveWords.toLocaleString()} words · {liveReadMin} min read
            </Badge>
            {dirty && <Badge tone="warning">Unsaved</Badge>}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <div className="hidden sm:flex rounded-lg border border-zinc-200 bg-zinc-50 p-0.5 mr-1">
              {(["edit", "split", "preview"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setViewMode(mode)}
                  className={`px-2.5 py-1 text-xs font-medium rounded-md capitalize transition-colors ${
                    viewMode === mode ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-500 hover:text-zinc-800"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
            <Button variant="outline" size="sm" onClick={openImproveModal} icon={<Wand2 className="h-3.5 w-3.5" />}>
              AI Rewrite
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={handleCopy}
              icon={copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
            >
              {copied ? "Copied" : "Copy"}
            </Button>
            <Button variant="outline" size="sm" onClick={handleExportMD} icon={<Download className="h-3.5 w-3.5" />}>
              MD
            </Button>
            <Button variant="outline" size="sm" onClick={handleExportHTML} icon={<FileCode2 className="h-3.5 w-3.5" />}>
              HTML
            </Button>
            <Link to={`/blogs/${blogId}/progress`}>
              <Button variant="ghost" size="sm" icon={<Activity className="h-3.5 w-3.5" />}>
                Pipeline
              </Button>
            </Link>
            <Button size="sm" loading={saving} onClick={handleSave} icon={<Save className="h-3.5 w-3.5" />}>
              Save
            </Button>
          </div>
        </div>
      </div>

      {/* Main Workspace */}
      <div className="flex-1 max-w-[1600px] w-full mx-auto px-4 sm:px-6 py-5 grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Editor / Preview Area */}
        <div className="xl:col-span-9 grid grid-cols-1 md:grid-cols-2 gap-4 min-h-[70vh]">
          {(viewMode === "edit" || viewMode === "split") && (
            <Card className={`flex flex-col overflow-hidden ${viewMode === "edit" ? "md:col-span-2" : ""}`}>
              <div className="px-4 py-2 border-b border-zinc-100 bg-zinc-50 flex items-center justify-between text-xs font-medium text-zinc-500">
                <span>Markdown Editor</span>
                <span>Select any text &amp; click &quot;AI Rewrite&quot; to refine</span>
              </div>
              <textarea
                ref={textareaRef}
                value={content}
                onChange={(e) => {
                  setContent(e.target.value);
                  setDirty(true);
                }}
                placeholder="Write or generate your blog post in Markdown..."
                className="flex-1 w-full p-5 font-mono text-sm leading-relaxed text-zinc-800 resize-none focus:outline-none min-h-[65vh]"
              />
            </Card>
          )}

          {(viewMode === "preview" || viewMode === "split") && (
            <Card className={`flex flex-col overflow-hidden ${viewMode === "preview" ? "md:col-span-2" : ""}`}>
              <div className="px-4 py-2 border-b border-zinc-100 bg-zinc-50 flex items-center justify-between text-xs font-medium text-zinc-500">
                <span>Sanitized Live Preview</span>
                <span>{liveWords.toLocaleString()} words</span>
              </div>
              <div className="flex-1 p-6 sm:p-8 overflow-y-auto max-h-[75vh]">
                <MarkdownPreview content={content} />
              </div>
            </Card>
          )}
        </div>

        {/* Right Inspector Panel */}
        <div className="xl:col-span-3 space-y-4">
          <div className="grid grid-cols-4 gap-1 bg-zinc-200/70 p-1 rounded-xl text-[11px] font-medium">
            {[
              { id: "outline", label: "Outline" },
              { id: "seo", label: "SEO" },
              { id: "quality", label: "Quality" },
              { id: "versions", label: "History" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setSideTab(t.id as typeof sideTab)}
                className={`py-1.5 rounded-lg transition-colors ${
                  sideTab === t.id ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600 hover:text-zinc-900"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {sideTab === "outline" && (
            <Card className="p-4 space-y-4 max-h-[72vh] overflow-y-auto">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 mb-2">
                  Heading Navigation
                </h3>
                {headings.length === 0 ? (
                  <p className="text-xs text-zinc-400">No headings yet.</p>
                ) : (
                  <ul className="space-y-1 text-xs">
                    {headings.map((h, i) => (
                      <li
                        key={i}
                        className={`text-zinc-700 truncate ${h.level === 2 ? "pl-2 font-medium" : h.level === 3 ? "pl-5 text-zinc-500" : "font-semibold"}`}
                      >
                        {h.text}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {blog.sections.length > 0 && (
                <div className="pt-3 border-t border-zinc-100">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 mb-2">
                    Regenerate Section
                  </h3>
                  <div className="space-y-2">
                    {blog.sections.map((sec) => (
                      <div
                        key={sec.id}
                        className="flex items-center justify-between gap-2 rounded-lg border border-zinc-100 bg-zinc-50 px-2.5 py-2"
                      >
                        <span className="text-xs text-zinc-800 truncate">
                          {sec.section_index + 1}. {sec.heading}
                        </span>
                        <button
                          type="button"
                          onClick={() => setRegenTarget({ index: sec.section_index, heading: sec.heading })}
                          className="p-1 text-brand-600 hover:bg-brand-50 rounded-md shrink-0"
                          title="Regenerate this section"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </Card>
          )}

          {sideTab === "seo" && (
            <Card className="p-4 space-y-4 max-h-[72vh] overflow-y-auto">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 flex items-center gap-1.5">
                  <SearchCheck className="h-4 w-4 text-brand-500" /> SEO Metadata
                </h3>
                <Button
                  size="sm"
                  variant="outline"
                  loading={optimizingSEO}
                  onClick={handleOptimizeSEO}
                  icon={<Sparkles className="h-3.5 w-3.5" />}
                >
                  Optimize
                </Button>
              </div>
              <Input
                label="URL Slug"
                value={slug}
                onChange={(e) => {
                  setSlug(e.target.value);
                  setDirty(true);
                }}
              />
              <Textarea
                label="Meta Description"
                rows={3}
                value={metaDesc}
                onChange={(e) => {
                  setMetaDesc(e.target.value);
                  setDirty(true);
                }}
                hint={`${metaDesc.length}/160 characters`}
              />
              {blog.seo_data && (
                <div className="space-y-3 pt-2 border-t border-zinc-100 text-xs">
                  <div>
                    <p className="font-semibold text-zinc-700 mb-1">Primary Keyword</p>
                    <Badge tone="brand">{blog.seo_data.primary_keyword}</Badge>
                  </div>
                  {blog.seo_data.related_terms.length > 0 && (
                    <div>
                      <p className="font-semibold text-zinc-700 mb-1">Related Terms</p>
                      <div className="flex flex-wrap gap-1">
                        {blog.seo_data.related_terms.map((term) => (
                          <Badge key={term}>{term}</Badge>
                        ))}
                      </div>
                    </div>
                  )}
                  <div className="rounded-lg bg-zinc-50 p-2.5">
                    <p className="font-semibold text-zinc-700">Readability Score: {blog.seo_data.readability_score}/100</p>
                    <p className="text-zinc-500 mt-1">{blog.seo_data.keyword_density_notes}</p>
                  </div>
                </div>
              )}
            </Card>
          )}

          {sideTab === "quality" && (
            <Card className="p-4 space-y-4 max-h-[72vh] overflow-y-auto text-xs">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 flex items-center gap-1.5">
                <Award className="h-4 w-4 text-emerald-500" /> Quality Review
              </h3>
              {!blog.quality_report ? (
                <p className="text-zinc-500">Quality report appears after pipeline review completes.</p>
              ) : (
                <>
                  <div className="flex items-center justify-between p-3 rounded-xl bg-zinc-50 border border-zinc-100">
                    <div>
                      <p className="text-zinc-500">Overall Score</p>
                      <p className="text-2xl font-bold text-zinc-950">{blog.quality_report.overall_score}/100</p>
                    </div>
                    <Badge tone={blog.quality_report.passed ? "success" : "warning"}>
                      {blog.quality_report.passed ? "Passed" : "Needs Polish"}
                    </Badge>
                  </div>
                  <p className="text-zinc-600 leading-relaxed">{blog.quality_report.summary}</p>
                  <div className="grid grid-cols-2 gap-2">
                    {[
                      ["Structure", blog.quality_report.structure_score],
                      ["Relevance", blog.quality_report.relevance_score],
                      ["Readability", blog.quality_report.readability_score],
                      ["Originality", blog.quality_report.originality_score],
                    ].map(([label, score]) => (
                      <div key={String(label)} className="rounded-lg border border-zinc-100 p-2 bg-white">
                        <p className="text-zinc-400">{label}</p>
                        <p className="font-semibold text-zinc-900">{score}/100</p>
                      </div>
                    ))}
                  </div>
                  {blog.quality_report.strengths.length > 0 && (
                    <div>
                      <p className="font-semibold text-zinc-700 mb-1">Strengths</p>
                      <ul className="list-disc pl-4 space-y-1 text-zinc-600">
                        {blog.quality_report.strengths.map((s, i) => (
                          <li key={i}>{s}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {blog.quality_report.issues.length > 0 && (
                    <div>
                      <p className="font-semibold text-zinc-700 mb-1">Flagged Notes</p>
                      <div className="space-y-2">
                        {blog.quality_report.issues.map((iss, i) => (
                          <div key={i} className="rounded-lg bg-amber-50 border border-amber-200 p-2 text-amber-900">
                            <p className="font-medium capitalize">[{iss.severity}] {iss.category}</p>
                            <p className="mt-0.5">{iss.description}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              )}
            </Card>
          )}

          {sideTab === "versions" && (
            <Card className="p-4 space-y-3 max-h-[72vh] overflow-y-auto">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 flex items-center gap-1.5">
                <History className="h-4 w-4 text-zinc-500" /> Version Snapshots
              </h3>
              {blog.versions.length === 0 ? (
                <p className="text-xs text-zinc-500">Snapshots are recorded when saving or regenerating.</p>
              ) : (
                <ul className="space-y-2">
                  {blog.versions.map((v) => (
                    <li key={v.id} className="rounded-lg border border-zinc-100 bg-zinc-50 p-2.5 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-zinc-900">v{v.version_number}</span>
                        <span className="text-zinc-400">{formatRelativeDate(v.created_at)}</span>
                      </div>
                      <p className="text-zinc-600 mt-0.5">{v.change_note || "Saved version"}</p>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          )}
        </div>
      </div>

      {/* Regenerate Section Modal */}
      <Modal
        open={Boolean(regenTarget)}
        onClose={() => setRegenTarget(null)}
        title={`Regenerate Section: ${regenTarget?.heading || ""}`}
      >
        <div className="space-y-4">
          <Textarea
            label="Guidance for this rewrite (optional)"
            rows={3}
            placeholder="e.g., Add a concrete Python code example and tighten the intro sentence."
            value={regenInstructions}
            onChange={(e) => setRegenInstructions(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setRegenTarget(null)}>
              Cancel
            </Button>
            <Button loading={regenerating} onClick={handleRegenerateSection} icon={<RefreshCw className="h-4 w-4" />}>
              Regenerate Section
            </Button>
          </div>
        </div>
      </Modal>

      {/* Inline AI Rewrite Modal */}
      <Modal open={aiModalOpen} onClose={() => setAiModalOpen(false)} title="AI Content Assistant" maxWidth="max-w-2xl">
        <div className="space-y-4">
          <Textarea
            label="Selected / Target Passage"
            rows={4}
            placeholder="Paste or highlight a paragraph from the editor..."
            value={selectedSnippet}
            onChange={(e) => setSelectedSnippet(e.target.value)}
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-zinc-700 mb-1.5">Action</label>
              <select
                value={aiAction}
                onChange={(e) => setAiAction(e.target.value as ImproveAction)}
                className="w-full h-10 rounded-lg border border-zinc-200 bg-white px-3 text-sm"
              >
                <option value="improve">Improve Clarity &amp; Flow</option>
                <option value="change_tone">Change Writing Tone</option>
                <option value="expand">Expand with Detail</option>
                <option value="shorten">Shorten &amp; Tighten</option>
                <option value="add_example">Add Practical Example</option>
                <option value="fix_grammar">Fix Grammar Only</option>
              </select>
            </div>
            {aiAction === "change_tone" ? (
              <Input label="Desired Tone" value={aiTone} onChange={(e) => setAiTone(e.target.value)} />
            ) : (
              <Input
                label="Extra Direction (optional)"
                placeholder="e.g., Make it punchier"
                value={aiExtra}
                onChange={(e) => setAiExtra(e.target.value)}
              />
            )}
          </div>

          <div className="flex justify-end">
            <Button loading={aiBusy} onClick={runAiImprove} icon={<Wand2 className="h-4 w-4" />}>
              Generate Revision
            </Button>
          </div>

          {aiResult && (
            <div className="space-y-3 pt-3 border-t border-zinc-100">
              <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">Suggested Revision</p>
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-4 text-sm text-zinc-800 whitespace-pre-wrap">
                {aiResult}
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setAiModalOpen(false)}>
                  Discard
                </Button>
                <Button onClick={applyAiResult}>Apply to Editor</Button>
              </div>
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}

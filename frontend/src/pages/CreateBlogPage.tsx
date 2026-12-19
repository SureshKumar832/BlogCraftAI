import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { FileText, Sparkles, Trash2, UploadCloud } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { OutlineEditor } from "@/components/blog/OutlineEditor";
import { Badge, Button, Card, Input, Select, Textarea } from "@/components/ui";
import { useToast } from "@/contexts/ToastContext";
import { blogsApi, generationApi, settingsApi } from "@/services/api";
import type { BlogDetail, BlogOutline, BlogResearch } from "@/types";
import { createBlogSchema, type CreateBlogFormValues } from "@/utils/validation";
import { extractApiError } from "@/utils/helpers";

const CATEGORY_OPTIONS = [
  "Technology",
  "AI & Machine Learning",
  "Software Engineering",
  "Product & SaaS",
  "Marketing & SEO",
  "Finance & Business",
  "Productivity",
  "Health & Wellness",
  "Education",
  "General",
].map((v) => ({ label: v, value: v }));

const PURPOSE_OPTIONS = [
  "Educational",
  "How-To Guide",
  "Thought Leadership",
  "Case Study",
  "Comparison / Review",
  "Listicle",
  "News Analysis",
].map((v) => ({ label: v, value: v }));

const COMPLEXITY_OPTIONS = ["Beginner", "Intermediate", "Advanced", "Expert"].map((v) => ({
  label: v,
  value: v,
}));

export function CreateBlogPage() {
  const navigate = useNavigate();
  const toast = useToast();

  const [step, setStep] = useState<"brief" | "outline">("brief");
  const [blog, setBlog] = useState<BlogDetail | null>(null);
  const [outline, setOutline] = useState<BlogOutline | null>(null);
  const [pendingFiles, setPendingFiles] = useState<File[]>([]);
  const [uploadedChunks, setUploadedChunks] = useState<BlogResearch[]>([]);
  const [creatingOutline, setCreatingOutline] = useState(false);
  const [startingGeneration, setStartingGeneration] = useState(false);
  const [regeneratingOutline, setRegeneratingOutline] = useState(false);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<CreateBlogFormValues>({
    resolver: zodResolver(createBlogSchema),
    defaultValues: {
      topic: "",
      audience: "Developers and technical readers",
      purpose: "Educational",
      tone: "Professional and conversational",
      category: "Technology",
      complexity: "Intermediate",
      word_count_target: 1500,
      keywordsText: "",
      special_instructions: "",
      enable_web_research: false,
      include_faq: true,
    },
  });

  // Pre-fill defaults from user's saved Settings
  useEffect(() => {
    settingsApi
      .get()
      .then((s) => {
        if (s.default_audience) setValue("audience", s.default_audience);
        if (s.default_tone) setValue("tone", s.default_tone);
        if (s.default_purpose) setValue("purpose", s.default_purpose);
        if (["Beginner", "Intermediate", "Advanced", "Expert"].includes(s.default_complexity)) {
          setValue("complexity", s.default_complexity as CreateBlogFormValues["complexity"]);
        }
        if (s.default_word_count) setValue("word_count_target", s.default_word_count);
        if (s.default_instructions) setValue("special_instructions", s.default_instructions);
      })
      .catch(() => {
        // Non-blocking fallback to sensible defaults
      });
  }, [setValue]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const allowed = [".txt", ".md", ".markdown", ".pdf", ".docx"];
    const valid: File[] = [];
    for (const file of files) {
      const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
      if (!allowed.includes(ext)) {
        toast.error(`Skipped '${file.name}': only .txt, .md, .pdf, and .docx are supported.`);
        continue;
      }
      if (file.size > 10 * 1024 * 1024) {
        toast.error(`Skipped '${file.name}': file exceeds 10 MB limit.`);
        continue;
      }
      valid.push(file);
    }
    setPendingFiles((prev) => [...prev, ...valid]);
    e.target.value = "";
  };

  const onSubmitBrief = async (values: CreateBlogFormValues) => {
    setCreatingOutline(true);
    try {
      const keywords = (values.keywordsText || "")
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean);

      const created = await blogsApi.create({
        topic: values.topic,
        audience: values.audience,
        purpose: values.purpose,
        tone: values.tone,
        category: values.category,
        complexity: values.complexity,
        word_count_target: values.word_count_target,
        keywords,
        special_instructions: values.special_instructions || "",
        enable_web_research: values.enable_web_research,
        include_faq: values.include_faq,
      });
      setBlog(created);

      // Upload any attached reference documents safely before outlining
      const collected: BlogResearch[] = [];
      for (const file of pendingFiles) {
        try {
          const chunks = await blogsApi.uploadResearch(created.id, file);
          collected.push(...chunks);
        } catch (uploadErr) {
          toast.error(`Upload failed for ${file.name}: ${extractApiError(uploadErr)}`);
        }
      }
      setUploadedChunks(collected);
      if (collected.length > 0) {
        toast.info(`Indexed ${collected.length} reference chunk(s) for grounding.`);
      }

      // Generate structured brief & outline via Agents 1 + 2
      const res = await generationApi.generateOutline(created.id);
      setOutline(res.outline);
      setStep("outline");
      toast.success("Outline generated! Review and edit before writing begins.");
    } catch (err) {
      toast.error(extractApiError(err, "Failed to generate blog outline."));
    } finally {
      setCreatingOutline(false);
    }
  };

  const handleRegenerateOutline = async () => {
    if (!blog) return;
    setRegeneratingOutline(true);
    try {
      const res = await generationApi.generateOutline(blog.id);
      setOutline(res.outline);
      toast.success("Outline regenerated.");
    } catch (err) {
      toast.error(extractApiError(err, "Could not regenerate outline."));
    } finally {
      setRegeneratingOutline(false);
    }
  };

  const handleApproveAndStart = async () => {
    if (!blog || !outline) return;
    setStartingGeneration(true);
    try {
      await generationApi.approveOutline(blog.id, outline);
      await generationApi.start(blog.id);
      toast.success("Pipeline started! Tracking live section generation.");
      navigate(`/blogs/${blog.id}/progress`);
    } catch (err) {
      toast.error(extractApiError(err, "Could not start generation."));
    } finally {
      setStartingGeneration(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-zinc-50">
      <Navbar />

      <main className="flex-1 max-w-4xl w-full mx-auto px-4 sm:px-6 py-8 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-zinc-950">
              {step === "brief" ? "Create New Blog Post" : "Outline Preview & Approval"}
            </h1>
            <p className="text-sm text-zinc-500 mt-1">
              {step === "brief"
                ? "Provide your topic, preferences, and optional reference documents."
                : "Customize the generated structure before the section writing agent begins."}
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs font-medium">
            <Badge tone={step === "brief" ? "brand" : "success"}>1. Brief</Badge>
            <span className="text-zinc-300">→</span>
            <Badge tone={step === "outline" ? "brand" : "neutral"}>2. Outline</Badge>
            <span className="text-zinc-300">→</span>
            <Badge tone="neutral">3. Write &amp; Review</Badge>
          </div>
        </div>

        {step === "brief" ? (
          <form onSubmit={handleSubmit(onSubmitBrief)} className="space-y-6">
            <Card className="p-6 space-y-5">
              <Textarea
                label="Blog Topic or Title Idea *"
                rows={2}
                placeholder="e.g., How to Build Context-Safe Agentic AI Pipelines with Python and Groq"
                error={errors.topic?.message}
                {...register("topic")}
              />

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Input
                  label="Target Audience *"
                  placeholder="e.g., Beginner AI engineers"
                  error={errors.audience?.message}
                  {...register("audience")}
                />
                <Select label="Blog Category" options={CATEGORY_OPTIONS} {...register("category")} />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <Select label="Purpose" options={PURPOSE_OPTIONS} {...register("purpose")} />
                <Select label="Complexity" options={COMPLEXITY_OPTIONS} {...register("complexity")} />
                <Input
                  label="Target Word Count"
                  type="number"
                  min={400}
                  max={6000}
                  step={100}
                  error={errors.word_count_target?.message}
                  {...register("word_count_target")}
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Input
                  label="Writing Tone & Style"
                  placeholder="e.g., Professional, insightful, and conversational"
                  error={errors.tone?.message}
                  {...register("tone")}
                />
                <Input
                  label="SEO Keywords (comma-separated)"
                  placeholder="e.g., Agentic AI, LLM orchestration, tool calling"
                  error={errors.keywordsText?.message}
                  {...register("keywordsText")}
                />
              </div>

              <Textarea
                label="Special Instructions (optional)"
                rows={3}
                placeholder="Include code snippets in Python, compare trade-offs in a table, avoid hype..."
                error={errors.special_instructions?.message}
                {...register("special_instructions")}
              />

              <div className="flex flex-wrap gap-6 pt-1">
                <label className="flex items-center gap-2 text-sm text-zinc-700 cursor-pointer">
                  <input
                    type="checkbox"
                    className="rounded border-zinc-300 text-brand-600 focus:ring-brand-500"
                    {...register("include_faq")}
                  />
                  Include FAQ section
                </label>
                <label className="flex items-center gap-2 text-sm text-zinc-700 cursor-pointer">
                  <input
                    type="checkbox"
                    className="rounded border-zinc-300 text-brand-600 focus:ring-brand-500"
                    {...register("enable_web_research")}
                  />
                  Enable external web research (if configured on server)
                </label>
              </div>
            </Card>

            {/* Reference document upload */}
            <Card className="p-6 space-y-4">
              <div>
                <h2 className="text-sm font-semibold text-zinc-900">Reference Documents (optional)</h2>
                <p className="text-xs text-zinc-500 mt-0.5">
                  Upload .txt, .md, .pdf, or .docx files (up to 10 MB each). Large documents are chunked and summarized
                  with Map-Reduce to never overflow model context.
                </p>
              </div>

              <label className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-zinc-200 hover:border-brand-400 bg-zinc-50/60 p-6 cursor-pointer transition-colors">
                <UploadCloud className="h-7 w-7 text-brand-500 mb-2" />
                <span className="text-sm font-medium text-zinc-800">Click to select reference files</span>
                <span className="text-xs text-zinc-400 mt-0.5">PDF, DOCX, Markdown, TXT</span>
                <input
                  type="file"
                  multiple
                  accept=".txt,.md,.markdown,.pdf,.docx"
                  onChange={handleFileChange}
                  className="hidden"
                />
              </label>

              {pendingFiles.length > 0 && (
                <ul className="space-y-2">
                  {pendingFiles.map((file, idx) => (
                    <li
                      key={`${file.name}-${idx}`}
                      className="flex items-center justify-between rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm"
                    >
                      <span className="flex items-center gap-2 truncate text-zinc-700">
                        <FileText className="h-4 w-4 text-brand-500 shrink-0" />
                        <span className="truncate">{file.name}</span>
                        <span className="text-xs text-zinc-400">({(file.size / 1024).toFixed(0)} KB)</span>
                      </span>
                      <button
                        type="button"
                        onClick={() => setPendingFiles((prev) => prev.filter((_, i) => i !== idx))}
                        className="p-1 text-zinc-400 hover:text-rose-600"
                        aria-label="Remove file"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <div className="flex justify-end">
              <Button
                type="submit"
                size="lg"
                loading={creatingOutline}
                icon={<Sparkles className="h-4 w-4" />}
              >
                {creatingOutline ? "Analyzing & Building Outline..." : "Generate Structured Outline"}
              </Button>
            </div>
          </form>
        ) : (
          outline && (
            <div className="space-y-4">
              {uploadedChunks.length > 0 && (
                <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2.5 text-sm text-emerald-800">
                  Grounded with <strong>{uploadedChunks.length}</strong> chunk(s) from your uploaded reference files.
                </div>
              )}
              <OutlineEditor
                outline={outline}
                onChange={setOutline}
                onApproveAndGenerate={handleApproveAndStart}
                onRegenerateOutline={handleRegenerateOutline}
                submitting={startingGeneration}
                regenerating={regeneratingOutline}
              />
            </div>
          )
        )}
      </main>
    </div>
  );
}

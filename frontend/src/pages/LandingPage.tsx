import { Link } from "react-router-dom";
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  FileSearch,
  Gauge,
  Layers,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Wand2,
} from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { Footer } from "@/components/layout/Footer";
import { Badge, Button, Card } from "@/components/ui";
import { useAuth } from "@/contexts/AuthContext";

const FEATURES = [
  {
    icon: Layers,
    title: "8-Agent Editorial Pipeline",
    description:
      "Dedicated agents handle topic analysis, outlining, research prep, section drafting, transition smoothing, SEO, quality review, and final assembly.",
  },
  {
    icon: Gauge,
    title: "Dynamic Context Budgeting",
    description:
      "Token budgets are computed before every Groq request using model-specific limits, rolling summaries, and automatic overflow recovery.",
  },
  {
    icon: FileSearch,
    title: "Map-Reduce Research Grounding",
    description:
      "Upload PDF, DOCX, Markdown, or text references. Documents are chunked along headings, summarized hierarchically, and isolated from prompt injection.",
  },
  {
    icon: RefreshCw,
    title: "Resumable Generation",
    description:
      "Every completed section is persisted immediately to PostgreSQL. If a task pauses or fails, resume right where it stopped without losing progress.",
  },
  {
    icon: Wand2,
    title: "Interactive Section Editing",
    description:
      "Edit Markdown with live sanitized preview, regenerate individual sections, change tone, expand, shorten, or refresh SEO metadata in one click.",
  },
  {
    icon: ShieldCheck,
    title: "Production-Ready Security",
    description:
      "Argon2id password hashing, JWT rotation, strict per-user authorization, XSS-safe rendering, rate limits, and server-only Groq credentials.",
  },
];

const WORKFLOW_STEPS = [
  { step: "01", title: "Define Brief & Upload Sources", desc: "Specify topic, audience, tone, keywords, word count, and optional reference documents." },
  { step: "02", title: "Review & Approve Outline", desc: "Edit H2/H3 headings, reorder sections, tune target word counts, and approve before writing starts." },
  { step: "03", title: "Section-by-Section Drafting", desc: "Each section is drafted with compact rolling context and saved immediately as a resumable checkpoint." },
  { step: "04", title: "Quality Review & Targeted Fixes", desc: "A managing-editor agent scores quality and revises only weak sections with bounded retry limits." },
  { step: "05", title: "SEO Polish & Export", desc: "Generate slug, meta description, FAQs, labeled link suggestions, and export clean Markdown or HTML." },
];

export function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen flex flex-col bg-zinc-50">
      <Navbar />

      <main className="flex-1">
        {/* Hero */}
        <section className="relative overflow-hidden bg-white border-b border-zinc-200/70">
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-brand-100/60 via-white to-white pointer-events-none" />
          <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-20 pb-24 text-center">
            <Badge tone="brand" className="mb-6">
              <Sparkles className="h-3.5 w-3.5 mr-1.5" /> Powered by Groq LPUs &amp; Stateful Multi-Agent Orchestration
            </Badge>
            <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-zinc-950 max-w-4xl mx-auto leading-[1.08]">
              Write deeply researched,{" "}
              <span className="bg-gradient-to-r from-brand-600 to-violet-600 bg-clip-text text-transparent">
                SEO-ready blogs
              </span>{" "}
              with an AI editorial team
            </h1>
            <p className="mt-6 text-lg sm:text-xl text-zinc-600 max-w-2xl mx-auto leading-relaxed">
              BlogCraft AI transforms topics and reference documents into structured, publication-grade articles through
              an 8-agent pipeline with dynamic context management and resumable PostgreSQL persistence.
            </p>
            <div className="mt-9 flex flex-col sm:flex-row items-center justify-center gap-3">
              <Link to={user ? "/blogs/new" : "/register"}>
                <Button size="lg" icon={<ArrowRight className="h-4 w-4" />}>
                  {user ? "Create a New Blog" : "Start Writing Free"}
                </Button>
              </Link>
              <a href="#sample">
                <Button variant="outline" size="lg">
                  Preview Sample Output
                </Button>
              </a>
            </div>
            <div className="mt-10 flex flex-wrap items-center justify-center gap-x-8 gap-y-3 text-sm text-zinc-500">
              <span className="flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-500" /> Human-in-the-loop outline approval
              </span>
              <span className="flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-500" /> Zero fabricated citations
              </span>
              <span className="flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-500" /> Markdown &amp; sanitized HTML export
              </span>
            </div>
          </div>
        </section>

        {/* Features */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-20">
          <div className="text-center max-w-2xl mx-auto mb-14">
            <h2 className="text-3xl font-bold tracking-tight text-zinc-950">Engineered beyond a prompt wrapper</h2>
            <p className="mt-3 text-zinc-600">
              Built for reliability on long-form content — no context overflows, no lost drafts, no repetitive filler.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {FEATURES.map(({ icon: Icon, title, description }) => (
              <Card key={title} className="p-6 hover:border-brand-200 transition-colors">
                <div className="h-10 w-10 rounded-xl bg-brand-50 text-brand-600 flex items-center justify-center mb-4">
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="text-base font-semibold text-zinc-900">{title}</h3>
                <p className="mt-2 text-sm text-zinc-600 leading-relaxed">{description}</p>
              </Card>
            ))}
          </div>
        </section>

        {/* Workflow */}
        <section className="bg-white border-y border-zinc-200/80 py-20">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="text-center max-w-2xl mx-auto mb-14">
              <h2 className="text-3xl font-bold tracking-tight text-zinc-950">How BlogCraft AI works</h2>
              <p className="mt-3 text-zinc-600">
                Every stage persists structured state so you keep editorial control from brief to final export.
              </p>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-5 gap-5">
              {WORKFLOW_STEPS.map((item) => (
                <div key={item.step} className="rounded-2xl border border-zinc-200 bg-zinc-50/70 p-5">
                  <span className="text-xs font-mono font-bold text-brand-600">{item.step}</span>
                  <h3 className="mt-2 text-sm font-semibold text-zinc-900">{item.title}</h3>
                  <p className="mt-1.5 text-xs text-zinc-600 leading-relaxed">{item.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Sample Output */}
        <section id="sample" className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-20">
          <div className="text-center max-w-2xl mx-auto mb-10">
            <h2 className="text-3xl font-bold tracking-tight text-zinc-950">Sample generated article</h2>
            <p className="mt-2 text-zinc-600">
              Clean heading hierarchy, practical code snippets, verified source separation, and ready-to-use SEO metadata.
            </p>
          </div>

          <Card className="overflow-hidden">
            <div className="bg-zinc-900 text-zinc-100 px-6 py-3.5 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="flex items-center gap-2 font-mono">
                <Bot className="h-4 w-4 text-brand-400" />
                slug: designing-resilient-agentic-ai-pipelines
              </span>
              <div className="flex items-center gap-3">
                <span className="text-emerald-400 font-medium">Quality Score: 91/100</span>
                <span className="text-zinc-400">6 min read · 1,420 words</span>
              </div>
            </div>
            <div className="p-6 sm:p-10 article-prose">
              <h1>Designing Resilient Agentic AI Pipelines for Production</h1>
              <p className="text-zinc-600">
                Shipping a single-prompt demo takes ten minutes. Shipping a multi-step writing or research agent that
                handles long documents, transient API errors, and strict context limits takes deliberate systems design.
              </p>
              <h2>Why Naive Single-Shot Prompts Break at Scale</h2>
              <p>
                When an entire 2,500-word article and five uploaded PDFs are stuffed into one request, three failure
                modes emerge immediately: silent mid-paragraph truncation, repetitive filler across sections, and brittle
                retries that restart from zero after a single 429 rate limit.
              </p>
              <h2>Core Pattern: Compact Rolling Context</h2>
              <p>
                Instead of forwarding every previously written paragraph to the model, store a 2–3 sentence summary of
                each completed section alongside the global brief and terminology glossary.
              </p>
              <pre>
                <code>{`available_input = (
    model.max_context_tokens
    - reserved_output_tokens
    - system_prompt_tokens
    - safety_margin
)`}</code>
              </pre>
              <blockquote>
                Persist every completed section immediately. Resumability turns an expensive failure into a seamless
                two-second continuation.
              </blockquote>
              <h2>Suggested Links (Editorial Suggestions — Review Before Publishing)</h2>
              <ul>
                <li>
                  <strong>[Internal]</strong> <em>&quot;token budget estimation&quot;</em> →{" "}
                  <code>/guides/token-budgeting</code>
                </li>
                <li>
                  <strong>[External]</strong> <em>&quot;Groq model context specifications&quot;</em> →{" "}
                  <code>https://console.groq.com/docs/models</code>
                </li>
              </ul>
            </div>
          </Card>
        </section>

        {/* Bottom CTA */}
        <section className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 pb-20">
          <div className="rounded-3xl bg-gradient-to-br from-brand-600 via-brand-700 to-violet-700 px-8 py-14 text-center text-white shadow-xl">
            <h2 className="text-3xl font-bold tracking-tight">Ready to build your next flagship article?</h2>
            <p className="mt-3 text-brand-100 max-w-xl mx-auto">
              Create your workspace, configure your writing style once, and ship structured long-form posts in minutes.
            </p>
            <div className="mt-7">
              <Link to={user ? "/blogs/new" : "/register"}>
                <Button
                  size="lg"
                  className="bg-white text-brand-700 hover:bg-brand-50"
                  icon={<ArrowRight className="h-4 w-4" />}
                >
                  {user ? "Launch Blog Workspace" : "Create Free Account"}
                </Button>
              </Link>
            </div>
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}

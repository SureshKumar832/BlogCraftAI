import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Circle,
  Loader2,
  Play,
  Square,
  XCircle,
  Cpu,
} from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { Badge, Button, Card, Spinner } from "@/components/ui";
import { useToast } from "@/contexts/ToastContext";
import { generationApi } from "@/services/api";
import type { GenerationStatus } from "@/types";
import { extractApiError, statusBadgeTone, statusLabel } from "@/utils/helpers";

const PIPELINE_STAGES = [
  { key: "analyzing", label: "Topic Analysis" },
  { key: "outlining", label: "Outline" },
  { key: "researching", label: "Research Prep" },
  { key: "writing", label: "Section Writing" },
  { key: "reviewing", label: "Quality Review" },
  { key: "combining", label: "Combining" },
  { key: "optimizing", label: "SEO Optimization" },
  { key: "completed", label: "Final Output" },
];

const ACTIVE_STATUSES = new Set([
  "pending",
  "analyzing",
  "outlining",
  "researching",
  "writing",
  "reviewing",
  "generating",
]);

export function GenerationProgressPage() {
  const { blogId } = useParams<{ blogId: string }>();
  const navigate = useNavigate();
  const toast = useToast();

  const [status, setStatus] = useState<GenerationStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);

  const fetchStatus = useCallback(async () => {
    if (!blogId) return;
    try {
      const data = await generationApi.status(blogId);
      setStatus(data);
    } catch (err) {
      toast.error(extractApiError(err, "Failed to load generation progress."));
    } finally {
      setLoading(false);
    }
  }, [blogId, toast]);

  useEffect(() => {
    fetchStatus();
  }, [fetchStatus]);

  // Poll every 2 seconds while generation is active
  useEffect(() => {
    if (!status || !ACTIVE_STATUSES.has(status.status)) return;
    const interval = window.setInterval(fetchStatus, 2000);
    return () => window.clearInterval(interval);
  }, [status, fetchStatus]);

  const handleCancel = async () => {
    if (!blogId) return;
    setActionBusy(true);
    try {
      const data = await generationApi.cancel(blogId);
      setStatus(data);
      toast.info("Cancellation requested. Completed sections are preserved.");
    } catch (err) {
      toast.error(extractApiError(err, "Could not cancel generation."));
    } finally {
      setActionBusy(false);
    }
  };

  const handleResume = async () => {
    if (!blogId) return;
    setActionBusy(true);
    try {
      const data = await generationApi.resume(blogId);
      setStatus(data);
      toast.success("Resuming generation from the last completed section.");
    } catch (err) {
      toast.error(extractApiError(err, "Could not resume generation."));
    } finally {
      setActionBusy(false);
    }
  };

  const handleStart = async () => {
    if (!blogId) return;
    setActionBusy(true);
    try {
      const data = await generationApi.start(blogId);
      setStatus(data);
      toast.success("Generation started!");
    } catch (err) {
      toast.error(extractApiError(err, "Could not start generation."));
    } finally {
      setActionBusy(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen flex flex-col bg-zinc-50">
        <Navbar />
        <div className="flex-1 flex items-center justify-center">
          <Spinner label="Loading generation status..." />
        </div>
      </div>
    );
  }

  if (!status || !blogId) {
    return (
      <div className="min-h-screen flex flex-col bg-zinc-50">
        <Navbar />
        <div className="flex-1 flex items-center justify-center p-6">
          <Card className="p-8 text-center">
            <p className="text-zinc-700">Blog generation record not found.</p>
            <Link to="/dashboard" className="mt-4 inline-block">
              <Button>Back to Dashboard</Button>
            </Link>
          </Card>
        </div>
      </div>
    );
  }

  const isRunning = ACTIVE_STATUSES.has(status.status);
  const currentStageIdx = PIPELINE_STAGES.findIndex((s) => s.key === status.current_stage);

  return (
    <div className="min-h-screen flex flex-col bg-zinc-50">
      <Navbar />

      <main className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-6 py-8 space-y-6">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-2xl font-bold tracking-tight text-zinc-950">Generation Pipeline</h1>
              <Badge tone={statusBadgeTone(status.status)}>{statusLabel(status.status)}</Badge>
            </div>
            <p className="text-sm text-zinc-500 mt-1">{status.status_message}</p>
          </div>
          <div className="flex items-center gap-2">
            {isRunning && (
              <Button
                variant="danger"
                size="sm"
                loading={actionBusy}
                onClick={handleCancel}
                icon={<Square className="h-3.5 w-3.5" />}
              >
                Cancel Run
              </Button>
            )}
            {(status.status === "failed" || status.status === "cancelled") && status.task_id && (
              <Button
                size="sm"
                loading={actionBusy}
                onClick={handleResume}
                icon={<Play className="h-3.5 w-3.5" />}
              >
                Resume from Last Section
              </Button>
            )}
            {status.status === "outline_ready" && !status.task_id && (
              <Button size="sm" loading={actionBusy} onClick={handleStart} icon={<Play className="h-3.5 w-3.5" />}>
                Start Generation
              </Button>
            )}
            <Button
              variant={status.status === "completed" ? "primary" : "outline"}
              size="sm"
              onClick={() => navigate(`/blogs/${blogId}/edit`)}
              icon={<ArrowRight className="h-3.5 w-3.5" />}
            >
              {status.status === "completed" ? "Open Blog Editor" : "View Editor"}
            </Button>
          </div>
        </div>

        {/* Error Alert */}
        {status.error_message && (
          <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-rose-600 shrink-0 mt-0.5" />
            <div className="text-sm">
              <p className="font-semibold text-rose-900">Generation Paused</p>
              <p className="text-rose-700 mt-0.5 break-words">{status.error_message}</p>
            </div>
          </div>
        )}

        {/* Honest Progress Bar */}
        <Card className="p-6 space-y-5">
          <div className="flex items-center justify-between text-sm">
            <span className="font-medium text-zinc-900 flex items-center gap-2">
              {isRunning && <Loader2 className="h-4 w-4 animate-spin text-brand-600" />}
              {status.current_section_heading
                ? `Current Section: ${status.current_section_heading}`
                : statusLabel(status.current_stage)}
            </span>
            <span className="font-mono text-zinc-600">
              {status.completed_sections}/{status.total_sections} sections · {status.progress_percent}%
            </span>
          </div>
          <div className="w-full h-3 rounded-full bg-zinc-100 overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-brand-500 to-violet-600 transition-all duration-500"
              style={{ width: `${Math.min(100, Math.max(0, status.progress_percent))}%` }}
            />
          </div>

          {/* Stage Stepper */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2 pt-2">
            {PIPELINE_STAGES.map((stage, idx) => {
              const done =
                status.status === "completed" || (currentStageIdx !== -1 && idx < currentStageIdx);
              const active = status.status !== "completed" && idx === currentStageIdx;
              return (
                <div
                  key={stage.key}
                  className={`rounded-lg border px-2.5 py-2 text-center text-[11px] font-medium ${
                    done
                      ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                      : active
                        ? "bg-brand-50 border-brand-300 text-brand-800"
                        : "bg-zinc-50 border-zinc-200 text-zinc-400"
                  }`}
                >
                  {stage.label}
                </div>
              );
            })}
          </div>

          {/* Token & Model Telemetry */}
          {(status.model_used || (status.token_usage?.calls ?? 0) > 0) && (
            <div className="pt-4 border-t border-zinc-100 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-zinc-500">
              {status.model_used && (
                <span className="flex items-center gap-1.5 font-mono text-zinc-700">
                  <Cpu className="h-3.5 w-3.5 text-brand-500" /> {status.model_used}
                </span>
              )}
              <span>LLM calls: {status.token_usage.calls ?? 0}</span>
              <span>Total tokens: {(status.token_usage.total_tokens ?? 0).toLocaleString()}</span>
              {(status.token_usage.retries ?? 0) > 0 && <span>Retries: {status.token_usage.retries}</span>}
              {(status.token_usage.overflow_recoveries ?? 0) > 0 && (
                <span>Context trims: {status.token_usage.overflow_recoveries}</span>
              )}
              {status.revision_attempt > 0 && <span>Revision rounds: {status.revision_attempt}</span>}
            </div>
          )}
        </Card>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Section Checkpoints */}
          <Card className="p-5 lg:col-span-2 space-y-3">
            <h2 className="text-sm font-semibold text-zinc-900">Section Checkpoints</h2>
            {status.sections.length === 0 ? (
              <p className="text-sm text-zinc-500">Outline sections will appear once outlining completes.</p>
            ) : (
              <div className="space-y-2">
                {status.sections.map((sec) => {
                  const Icon =
                    sec.status === "completed"
                      ? CheckCircle2
                      : sec.status === "generating" || sec.status === "revising"
                        ? Loader2
                        : sec.status === "failed"
                          ? XCircle
                          : Circle;
                  const iconCls =
                    sec.status === "completed"
                      ? "text-emerald-500"
                      : sec.status === "generating" || sec.status === "revising"
                        ? "text-brand-600 animate-spin"
                        : sec.status === "failed"
                          ? "text-rose-500"
                          : "text-zinc-300";
                  return (
                    <div
                      key={sec.id}
                      className="rounded-xl border border-zinc-200 bg-zinc-50/50 p-3 flex items-start gap-3"
                    >
                      <Icon className={`h-5 w-5 shrink-0 mt-0.5 ${iconCls}`} />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-sm font-medium text-zinc-900 truncate">
                            {sec.section_index + 1}. {sec.heading}
                          </p>
                          <span className="text-xs text-zinc-400 shrink-0">
                            {sec.revision_count > 0 ? `v${sec.revision_count + 1} · ` : ""}
                            ~{sec.target_words}w
                          </span>
                        </div>
                        {sec.summary && (
                          <p className="text-xs text-zinc-500 mt-1 line-clamp-2">{sec.summary}</p>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>

          {/* Activity Log */}
          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-semibold text-zinc-900">Activity Log</h2>
            {status.stage_log.length === 0 ? (
              <p className="text-xs text-zinc-500">Waiting for pipeline events...</p>
            ) : (
              <div className="space-y-2.5 max-h-96 overflow-y-auto pr-1">
                {[...status.stage_log].reverse().map((entry, idx) => (
                  <div key={idx} className="text-xs border-l-2 border-brand-200 pl-2.5 py-0.5">
                    <span className="font-mono text-[10px] uppercase tracking-wider text-brand-600">
                      {entry.stage}
                    </span>
                    <p className="text-zinc-700 leading-snug">{entry.message}</p>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </main>
    </div>
  );
}

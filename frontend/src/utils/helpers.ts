import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatRelativeDate(iso: string): string {
  const date = new Date(iso);
  const diffMs = Date.now() - date.getTime();
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return "Just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 7) return `${diffDay}d ago`;
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function countWords(text: string): number {
  if (!text) return 0;
  return text
    .replace(/[#*_>`~[\](){}|]+/g, " ")
    .split(/\s+/)
    .filter((w) => /[a-zA-Z0-9]/.test(w)).length;
}

export interface HeadingNavItem {
  level: number;
  text: string;
  id: string;
}

export function extractMarkdownHeadings(markdown: string): HeadingNavItem[] {
  const result: HeadingNavItem[] = [];
  let inCode = false;
  for (const line of (markdown || "").split("\n")) {
    const trimmed = line.trim();
    if (trimmed.startsWith("```")) {
      inCode = !inCode;
      continue;
    }
    if (inCode) continue;
    const m = trimmed.match(/^(#{1,3})\s+(.+?)\s*$/);
    if (m) {
      const text = m[2].trim();
      const id = text
        .toLowerCase()
        .replace(/[^a-z0-9\s-]/g, "")
        .replace(/\s+/g, "-");
      result.push({ level: m[1].length, text, id });
    }
  }
  return result;
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function extractApiError(err: unknown, fallback = "Something went wrong. Please try again."): string {
  if (typeof err === "object" && err !== null) {
    const maybeResp = (err as { response?: { data?: { error?: { message?: string }; detail?: string } } }).response;
    if (maybeResp?.data?.error?.message) return maybeResp.data.error.message;
    if (typeof maybeResp?.data?.detail === "string") return maybeResp.data.detail;
    const msg = (err as { message?: string }).message;
    if (msg) return msg;
  }
  return fallback;
}

export function statusLabel(status: string): string {
  const map: Record<string, string> = {
    draft: "Draft",
    outline_pending: "Outline Pending",
    outline_ready: "Outline Ready",
    generating: "Generating",
    pending: "Queued",
    analyzing: "Analyzing Topic",
    outlining: "Drafting Outline",
    researching: "Preparing Research",
    writing: "Writing Sections",
    combining: "Combining Sections",
    optimizing: "Optimizing SEO",
    reviewing: "Quality Review",
    completed: "Completed",
    failed: "Failed",
    cancelled: "Cancelled",
  };
  return map[status] || status;
}

export function statusBadgeTone(status: string): "neutral" | "brand" | "success" | "warning" | "danger" {
  if (status === "completed") return "success";
  if (status === "failed") return "danger";
  if (status === "cancelled" || status === "outline_ready") return "warning";
  if (["generating", "pending", "analyzing", "outlining", "researching", "writing", "combining", "optimizing", "reviewing"].includes(status)) {
    return "brand";
  }
  return "neutral";
}

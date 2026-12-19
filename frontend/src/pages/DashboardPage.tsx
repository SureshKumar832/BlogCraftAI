import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Clock,
  Edit3,
  FileText,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Activity,
} from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { Badge, Button, Card, Modal, Spinner } from "@/components/ui";
import { useToast } from "@/contexts/ToastContext";
import { blogsApi } from "@/services/api";
import type { BlogSummary } from "@/types";
import { extractApiError, formatRelativeDate, statusBadgeTone, statusLabel } from "@/utils/helpers";

const STATUS_FILTERS = [
  { label: "All Statuses", value: "all" },
  { label: "Draft", value: "draft" },
  { label: "Outline Ready", value: "outline_ready" },
  { label: "Generating", value: "generating" },
  { label: "Completed", value: "completed" },
  { label: "Failed", value: "failed" },
  { label: "Cancelled", value: "cancelled" },
];

export function DashboardPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const [blogs, setBlogs] = useState<BlogSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [deleteTarget, setDeleteTarget] = useState<BlogSummary | null>(null);
  const [deleting, setDeleting] = useState(false);

  const fetchBlogs = useCallback(async () => {
    setLoading(true);
    try {
      const data = await blogsApi.list({
        page,
        page_size: 9,
        status: statusFilter,
        search: search.trim() || undefined,
      });
      setBlogs(data.items);
      setTotal(data.total);
      setTotalPages(data.total_pages);
    } catch (err) {
      toast.error(extractApiError(err, "Failed to load blog projects."));
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, search, toast]);

  useEffect(() => {
    const timer = window.setTimeout(fetchBlogs, 180);
    return () => window.clearTimeout(timer);
  }, [fetchBlogs]);

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await blogsApi.delete(deleteTarget.id);
      toast.success("Blog project deleted.");
      setDeleteTarget(null);
      fetchBlogs();
    } catch (err) {
      toast.error(extractApiError(err, "Could not delete blog project."));
    } finally {
      setDeleting(false);
    }
  };

  const openBlog = (blog: BlogSummary) => {
    if (["generating", "pending", "failed", "cancelled"].includes(blog.status)) {
      navigate(`/blogs/${blog.id}/progress`);
    } else if (blog.status === "completed") {
      navigate(`/blogs/${blog.id}/edit`);
    } else {
      navigate(`/blogs/${blog.id}/edit`);
    }
  };

  const completedCount = blogs.filter((b) => b.status === "completed").length;
  const activeCount = blogs.filter((b) => b.status === "generating").length;

  return (
    <div className="min-h-screen flex flex-col bg-zinc-50">
      <Navbar />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-zinc-950">Your Blog Workspace</h1>
            <p className="text-sm text-zinc-500 mt-1">
              {total} total {total === 1 ? "project" : "projects"} · manage outlines, live runs, and polished articles.
            </p>
          </div>
          <Link to="/blogs/new">
            <Button size="lg" icon={<Plus className="h-4 w-4" />}>
              Create New Blog
            </Button>
          </Link>
        </div>

        {/* Summary KPI Strip */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Card className="p-4 flex items-center gap-3.5">
            <div className="h-10 w-10 rounded-xl bg-brand-50 text-brand-600 flex items-center justify-center">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs text-zinc-500 font-medium">Total Projects</p>
              <p className="text-xl font-bold text-zinc-900">{total}</p>
            </div>
          </Card>
          <Card className="p-4 flex items-center gap-3.5">
            <div className="h-10 w-10 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs text-zinc-500 font-medium">Completed (Page)</p>
              <p className="text-xl font-bold text-zinc-900">{completedCount}</p>
            </div>
          </Card>
          <Card className="p-4 flex items-center gap-3.5">
            <div className="h-10 w-10 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs text-zinc-500 font-medium">Active Runs (Page)</p>
              <p className="text-xl font-bold text-zinc-900">{activeCount}</p>
            </div>
          </Card>
        </div>

        {/* Search & Filter */}
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-zinc-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search by title, topic, or category..."
              className="w-full h-10 pl-9 pr-3 rounded-lg border border-zinc-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-500/30 focus:border-brand-500"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="h-10 rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-700 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
          >
            {STATUS_FILTERS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        {/* Project Grid */}
        {loading ? (
          <Spinner label="Loading blog projects..." />
        ) : blogs.length === 0 ? (
          <Card className="p-12 text-center">
            <div className="h-12 w-12 rounded-2xl bg-brand-50 text-brand-600 mx-auto flex items-center justify-center mb-4">
              <FileText className="h-6 w-6" />
            </div>
            <h3 className="text-lg font-semibold text-zinc-900">No blog projects found</h3>
            <p className="text-sm text-zinc-500 mt-1 max-w-sm mx-auto">
              {search || statusFilter !== "all"
                ? "Try clearing your search or status filter."
                : "Create your first blog brief and let the 8-agent pipeline do the heavy lifting."}
            </p>
            <div className="mt-5">
              <Link to="/blogs/new">
                <Button icon={<Plus className="h-4 w-4" />}>Create New Blog</Button>
              </Link>
            </div>
          </Card>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {blogs.map((blog) => (
              <Card key={blog.id} className="p-5 flex flex-col justify-between hover:border-brand-200 transition-all">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <Badge tone={statusBadgeTone(blog.status)}>{statusLabel(blog.status)}</Badge>
                    <span className="text-xs text-zinc-400">{formatRelativeDate(blog.updated_at)}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => openBlog(blog)}
                    className="mt-3 text-left block w-full group"
                  >
                    <h3 className="font-semibold text-zinc-900 group-hover:text-brand-600 transition-colors line-clamp-2">
                      {blog.title || blog.topic}
                    </h3>
                    <p className="text-xs text-zinc-500 mt-1.5 line-clamp-1">
                      {blog.category} · {blog.complexity} · {blog.tone}
                    </p>
                  </button>
                  <div className="mt-4 flex items-center gap-3 text-xs text-zinc-500">
                    <span>
                      {(blog.word_count || blog.word_count_target).toLocaleString()}{" "}
                      {blog.word_count > 0 ? "words" : "target words"}
                    </span>
                    <span className="flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" /> {blog.reading_time_minutes} min read
                    </span>
                  </div>
                </div>

                <div className="mt-5 pt-4 border-t border-zinc-100 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => navigate(`/blogs/${blog.id}/edit`)}
                      icon={<Edit3 className="h-3.5 w-3.5" />}
                    >
                      Open
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => navigate(`/blogs/${blog.id}/progress`)}
                      icon={<Activity className="h-3.5 w-3.5" />}
                    >
                      Progress
                    </Button>
                  </div>
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(blog)}
                    className="p-1.5 rounded-lg text-zinc-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                    aria-label="Delete blog"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </Card>
            ))}
          </div>
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-center gap-2 pt-2">
            <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Previous
            </Button>
            <span className="text-sm text-zinc-600 px-3">
              Page {page} of {totalPages}
            </span>
            <Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
              Next
            </Button>
          </div>
        )}
      </main>

      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Delete Blog Project"
      >
        <p className="text-sm text-zinc-600">
          Are you sure you want to permanently delete{" "}
          <span className="font-semibold text-zinc-900">{deleteTarget?.title || deleteTarget?.topic}</span>? All
          sections, versions, and uploaded research chunks will be removed.
        </p>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="outline" onClick={() => setDeleteTarget(null)}>
            Cancel
          </Button>
          <Button variant="danger" loading={deleting} onClick={handleConfirmDelete}>
            Delete Permanently
          </Button>
        </div>
      </Modal>
    </div>
  );
}

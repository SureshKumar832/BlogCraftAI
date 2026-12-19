import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import type {
  BlogDetail,
  BlogOutline,
  BlogResearch,
  ContentBrief,
  CreateBlogPayload,
  GenerationStatus,
  ImproveAction,
  ModelInfo,
  PaginatedBlogs,
  SEOMetadata,
  TokenResponse,
  User,
  UserSettings,
} from "@/types";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export const TOKEN_KEYS = {
  access: "blogcraft_access_token",
  refresh: "blogcraft_refresh_token",
};

export const apiClient = axios.create({
  baseURL: BASE_URL,
  headers: { "Content-Type": "application/json" },
  timeout: 120000,
});

// Attach Bearer access token automatically
apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = localStorage.getItem(TOKEN_KEYS.access);
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Seamless single-flight refresh on 401 responses
let refreshPromise: Promise<string | null> | null = null;

async function attemptTokenRefresh(): Promise<string | null> {
  const refreshToken = localStorage.getItem(TOKEN_KEYS.refresh);
  if (!refreshToken) return null;
  try {
    const res = await axios.post<TokenResponse>(`${BASE_URL}/api/auth/refresh`, {
      refresh_token: refreshToken,
    });
    localStorage.setItem(TOKEN_KEYS.access, res.data.access_token);
    localStorage.setItem(TOKEN_KEYS.refresh, res.data.refresh_token);
    return res.data.access_token;
  } catch {
    localStorage.removeItem(TOKEN_KEYS.access);
    localStorage.removeItem(TOKEN_KEYS.refresh);
    return null;
  }
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as InternalAxiosRequestConfig & { _retry?: boolean };
    if (
      error.response?.status === 401 &&
      original &&
      !original._retry &&
      !original.url?.includes("/api/auth/login") &&
      !original.url?.includes("/api/auth/register") &&
      !original.url?.includes("/api/auth/refresh")
    ) {
      original._retry = true;
      if (!refreshPromise) {
        refreshPromise = attemptTokenRefresh().finally(() => {
          refreshPromise = null;
        });
      }
      const newAccess = await refreshPromise;
      if (newAccess && original.headers) {
        original.headers.Authorization = `Bearer ${newAccess}`;
        return apiClient(original);
      }
    }
    return Promise.reject(error);
  }
);

export const authApi = {
  register: (payload: { name: string; email: string; password: string }) =>
    apiClient.post<TokenResponse>("/api/auth/register", payload).then((r) => r.data),
  login: (payload: { email: string; password: string }) =>
    apiClient.post<TokenResponse>("/api/auth/login", payload).then((r) => r.data),
  logout: () => apiClient.post("/api/auth/logout").then((r) => r.data),
  me: () => apiClient.get<User>("/api/auth/me").then((r) => r.data),
};

export const blogsApi = {
  list: (params: { page?: number; page_size?: number; status?: string; category?: string; search?: string }) =>
    apiClient.get<PaginatedBlogs>("/api/blogs", { params }).then((r) => r.data),
  get: (blogId: string) => apiClient.get<BlogDetail>(`/api/blogs/${blogId}`).then((r) => r.data),
  create: (payload: CreateBlogPayload) => apiClient.post<BlogDetail>("/api/blogs", payload).then((r) => r.data),
  update: (
    blogId: string,
    payload: Partial<{
      title: string;
      slug: string;
      meta_description: string;
      final_content: string;
      keywords: string[];
      tone: string;
      audience: string;
      special_instructions: string;
      change_note: string;
    }>
  ) => apiClient.patch<BlogDetail>(`/api/blogs/${blogId}`, payload).then((r) => r.data),
  delete: (blogId: string) => apiClient.delete(`/api/blogs/${blogId}`).then((r) => r.data),
  uploadResearch: (blogId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiClient
      .post<BlogResearch[]>(`/api/blogs/${blogId}/research`, form, {
        headers: { "Content-Type": "multipart/form-data" },
      })
      .then((r) => r.data);
  },
  deleteResearch: (blogId: string, researchId: string) =>
    apiClient.delete(`/api/blogs/${blogId}/research/${researchId}`).then((r) => r.data),
};

export const generationApi = {
  generateOutline: (blogId: string) =>
    apiClient
      .post<{ blog_id: string; content_brief: ContentBrief; outline: BlogOutline; status: string }>(
        `/api/blogs/${blogId}/generate-outline`
      )
      .then((r) => r.data),
  approveOutline: (blogId: string, outline: BlogOutline) =>
    apiClient.post<BlogDetail>(`/api/blogs/${blogId}/approve-outline`, { outline }).then((r) => r.data),
  start: (blogId: string) =>
    apiClient.post<GenerationStatus>(`/api/blogs/${blogId}/start-generation`).then((r) => r.data),
  status: (blogId: string) =>
    apiClient.get<GenerationStatus>(`/api/blogs/${blogId}/generation-status`).then((r) => r.data),
  cancel: (blogId: string) =>
    apiClient.post<GenerationStatus>(`/api/blogs/${blogId}/cancel-generation`).then((r) => r.data),
  resume: (blogId: string) =>
    apiClient.post<GenerationStatus>(`/api/blogs/${blogId}/resume-generation`).then((r) => r.data),
};

export const editingApi = {
  regenerateSection: (blogId: string, sectionIndex: number, instructions = "") =>
    apiClient
      .post<BlogDetail>(`/api/blogs/${blogId}/regenerate-section`, {
        section_index: sectionIndex,
        instructions,
      })
      .then((r) => r.data),
  improveContent: (
    blogId: string,
    payload: { selected_text: string; action: ImproveAction; tone?: string; instructions?: string }
  ) =>
    apiClient
      .post<{ original_text: string; improved_text: string; action: string }>(
        `/api/blogs/${blogId}/improve-content`,
        payload
      )
      .then((r) => r.data),
  optimizeSEO: (blogId: string) =>
    apiClient
      .post<{ blog_id: string; seo_data: SEOMetadata; title: string; slug: string; meta_description: string }>(
        `/api/blogs/${blogId}/optimize-seo`
      )
      .then((r) => r.data),
};

export const exportApi = {
  markdown: (blogId: string) =>
    apiClient.get<Blob>(`/api/blogs/${blogId}/export/markdown`, { responseType: "blob" }).then((r) => r.data),
  html: (blogId: string) =>
    apiClient.get<Blob>(`/api/blogs/${blogId}/export/html`, { responseType: "blob" }).then((r) => r.data),
};

export const settingsApi = {
  get: () => apiClient.get<UserSettings>("/api/settings").then((r) => r.data),
  update: (payload: Partial<Omit<UserSettings, "updated_at">>) =>
    apiClient.patch<UserSettings>("/api/settings", payload).then((r) => r.data),
  models: () => apiClient.get<ModelInfo[]>("/api/models").then((r) => r.data),
};

export interface User {
  id: string;
  name: string;
  email: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface UserSettings {
  preferred_model: string | null;
  default_audience: string;
  default_tone: string;
  default_purpose: string;
  default_complexity: string;
  default_word_count: number;
  default_instructions: string;
  updated_at: string;
}

export interface ModelInfo {
  id: string;
  display_name: string;
  max_context_tokens: number;
  max_output_tokens: number;
  preferred_temperature: number;
  enabled: boolean;
  is_default: boolean;
  description: string;
}

export interface ContentBrief {
  topic: string;
  audience: string;
  purpose: string;
  tone: string;
  complexity: string;
  primary_keyword: string;
  secondary_keywords: string[];
  search_intent: string;
  angle: string;
  content_brief: string;
  key_takeaways: string[];
  sections_required: string[];
  terminology_glossary: string[];
}

export interface OutlineSection {
  section_index: number;
  heading: string;
  level: number;
  objective: string;
  key_points: string[];
  target_words: number;
  include_elements: string[];
  subheadings: string[];
}

export interface BlogOutline {
  title: string;
  slug: string;
  meta_description: string;
  estimated_total_words: number;
  hook_idea: string;
  sections: OutlineSection[];
  faq_questions: string[];
}

export interface LinkSuggestion {
  anchor_text: string;
  suggested_target: string;
  link_type: "internal" | "external";
  rationale: string;
}

export interface FAQItem {
  question: string;
  answer: string;
}

export interface SEOMetadata {
  optimized_title: string;
  slug: string;
  meta_description: string;
  primary_keyword: string;
  secondary_keywords: string[];
  related_terms: string[];
  heading_suggestions: string[];
  missing_subtopics: string[];
  readability_score: number;
  keyword_density_notes: string;
  suggested_links: LinkSuggestion[];
  faqs: FAQItem[];
}

export interface QualityIssue {
  section_index: number | null;
  severity: "low" | "medium" | "high";
  category: string;
  description: string;
  suggested_fix: string;
}

export interface QualityReport {
  overall_score: number;
  passed: boolean;
  structure_score: number;
  relevance_score: number;
  readability_score: number;
  originality_score: number;
  factual_caution_score: number;
  approximate_word_count: number;
  target_word_count: number;
  strengths: string[];
  issues: QualityIssue[];
  missing_sections: string[];
  sections_to_revise: number[];
  summary: string;
}

export interface BlogSection {
  id: string;
  section_index: number;
  heading: string;
  level: number;
  objective: string;
  target_words: number;
  content: string;
  summary: string;
  status: "pending" | "generating" | "completed" | "failed" | "revising" | string;
  revision_count: number;
  updated_at: string;
}

export interface BlogResearch {
  id: string;
  source_name: string;
  source_url: string | null;
  source_type: string;
  chunk_index: number;
  summary: string;
  is_verified: boolean;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface BlogVersion {
  id: string;
  version_number: number;
  title: string;
  change_note: string;
  created_at: string;
}

export interface BlogSummary {
  id: string;
  title: string;
  slug: string;
  topic: string;
  category: string;
  tone: string;
  complexity: string;
  word_count_target: number;
  word_count: number;
  reading_time_minutes: number;
  status: string;
  outline_approved: boolean;
  created_at: string;
  updated_at: string;
}

export interface BlogDetail extends BlogSummary {
  user_id: string;
  meta_description: string;
  audience: string;
  purpose: string;
  keywords: string[];
  special_instructions: string;
  enable_web_research: boolean;
  include_faq: boolean;
  content_brief: ContentBrief | null;
  outline: BlogOutline | null;
  final_content: string;
  seo_data: SEOMetadata | null;
  quality_report: QualityReport | null;
  sections: BlogSection[];
  research_chunks: BlogResearch[];
  versions: BlogVersion[];
}

export interface PaginatedBlogs {
  items: BlogSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface StageLogEntry {
  timestamp: string;
  stage: string;
  message: string;
}

export interface TokenUsage {
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  calls?: number;
  retries?: number;
  overflow_recoveries?: number;
}

export interface GenerationStatus {
  task_id: string | null;
  blog_id: string;
  status: string;
  current_stage: string;
  current_section_index: number | null;
  current_section_heading: string | null;
  completed_sections: number;
  total_sections: number;
  progress_percent: number;
  status_message: string;
  error_message: string | null;
  retry_count: number;
  revision_attempt: number;
  cancel_requested: boolean;
  model_used: string;
  token_usage: TokenUsage;
  stage_log: StageLogEntry[];
  sections: BlogSection[];
  started_at: string | null;
  completed_at: string | null;
  updated_at: string | null;
}

export interface CreateBlogPayload {
  topic: string;
  audience: string;
  purpose: string;
  tone: string;
  category: string;
  complexity: "Beginner" | "Intermediate" | "Advanced" | "Expert";
  word_count_target: number;
  keywords: string[];
  special_instructions: string;
  enable_web_research: boolean;
  include_faq: boolean;
}

export type ImproveAction =
  | "improve"
  | "change_tone"
  | "expand"
  | "shorten"
  | "fix_grammar"
  | "add_example";

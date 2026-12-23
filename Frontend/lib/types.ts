export type User = {
  id: string;
  email: string;
  handle: string;
  display_name: string;
  portfolio_public: boolean;
  created_at: string;
};

export type Component = {
  slug: string;
  label: string;
  detail: string | null;
  reroll_count: number;
};

export type Constraint = {
  id: string;
  slug: string;
  text: string;
  tier: number;
  added_by_harder: boolean;
};

export type Deliverable = { id: string; label: string; detail: string | null; position: number };

export type Personality = {
  voice: string;
  values: string[];
  wants_audience_to_feel: string;
  why_now: string;
  red_line: string;
  context: string;
};

export type Brief = {
  id: string;
  mode: string;
  size: "quick" | "standard" | "deep";
  size_label: string;
  size_range: string;
  seed: string;
  headline: string;
  difficulty: number;
  harder_steps: number;
  rerolls_remaining: number;
  time_limit_minutes: number;
  blind: boolean;
  accepted: boolean;
  created_at: string;
  hidden?: boolean;
  constraint_count?: number;
  components: Record<string, Component>;
  client_name?: string;
  client_personality?: Personality;
  problem?: string;
  audience?: string;
  constraints?: Constraint[];
  deliverables?: Deliverable[];
};

export type Session = {
  id: string;
  brief_id: string;
  status: "running" | "paused" | "submitted" | "expired" | "abandoned";
  started_at: string;
  ends_at: string;
  paused_at: string | null;
  ended_at: string | null;
  pause_count: number;
  seconds_remaining: number;
  end_reason: string | null;
  server_time: string;
};

export type Submission = {
  id: string;
  url: string;
  filename: string;
  content_type: string;
  byte_size: number;
};

export type Project = {
  id: string;
  title: string;
  slug: string;
  description: string | null;
  concept: string | null;
  inspiration: string | null;
  status: "completed" | "abandoned" | "expired";
  minutes_spent: number;
  created_at: string;
  is_public: boolean;
  public_slug: string | null;
  headline: string | null;
  submissions: Submission[];
  reflection: {
    difficult: string | null;
    would_change: string | null;
    constraint_that_helped: string | null;
    satisfaction: number | null;
  } | null;
  brief?: Brief;
};

export type Stats = {
  projects_completed: number;
  challenges_started: number;
  completion_rate: number;
  average_minutes: number;
  current_streak: number;
  longest_streak: number;
  by_project_type: { label: string; count: number }[];
  by_industry: { label: string; count: number }[];
  by_mood: { label: string; count: number }[];
  by_visual_language: { label: string; count: number }[];
  by_location: { label: string; count: number }[];
  observations: string[];
};

export type Taxonomy = {
  kinds: Record<string, { slug: string; label: string }[]>;
  counts: Record<string, number>;
  sizes: { slug: string; label: string; range: string; minutes: number }[];
  modes: string[];
  rerollable_slots: string[];
};

// --- AI creative review ---------------------------------------------------

export type ReviewStatus = {
  available: boolean;
  reason: string | null;
  model: string;
  max_runs_per_project: number;
  source?: "user" | "server";
  provider?: string;
  /** True when the user can fix the problem on the Settings page. */
  fix_in_settings?: boolean;
};

export type EvaluationState = "queued" | "running" | "complete" | "failed" | "not_assessable";

export type EvaluationSummary = {
  id: string;
  project_id: string;
  status: EvaluationState;
  attempt: number;
  is_current: boolean;
  model: string;
  rubric_version: string;
  overall_score: number | null;
  /** 1-5 band rating (20 points per band). */
  rating?: number | null;
  band: string | null;
  band_label: string | null;
  confidence: string | null;
  error: string | null;
  /** True when a failed review can be fixed on the Settings page (model missing, key expired…). */
  fix_in_settings?: boolean;
  progress: string | null;
  queue_position: number | null;
  created_at: string | null;
  completed_at: string | null;
  seconds: number | null;
};

export type CriterionScore = {
  criterion: string;
  label: string;
  applicable: boolean;
  score: number | null;
  rating?: number | null;
  weight: number;
  confidence: string | null;
  evidence: string | null;
  comment: string | null;
};

export type ReviewObservation = {
  label: string | null;
  kind: string | null;
  summary: string | null;
  visible_text: string | null;
  typefaces: string | null;
  colours: string | null;
};

export type ReviewCheck = { id: number; item: string; status: string; evidence: string };

export type ReviewAdjustment = { criterion: string; from: number; to: number; reason: string };

export type Evaluation = EvaluationSummary & {
  verdict: string | null;
  strengths: string[];
  improvements: string[];
  suggestions: string[];
  criteria: CriterionScore[];
  observations: ReviewObservation[];
  constraint_checks: ReviewCheck[];
  deliverable_checks: ReviewCheck[];
  notes: string[];
  adjustments: ReviewAdjustment[];
};

export type ReviewSummary = {
  project_id: string;
  status: EvaluationState;
  overall_score: number | null;
  band: string | null;
  band_label: string | null;
};

// --- Review trends and practice ------------------------------------------

export type PracticeSuggestion = {
  criterion: string;
  label: string;
  mode: string;
  size: string;
  locked: Record<string, string>;
  why: string;
  average: number | null;
};

export type ReviewCriterionStat = {
  criterion: string;
  label: string;
  average: number;
  count: number;
  latest: number;
  change: number | null;
  reliable_average: number | null;
  low_confidence: boolean;
};

export type ReviewStats = {
  reviewed: number;
  average_overall: number | null;
  best: { overall: number; title: string | null } | null;
  trend: { date: string | null; overall: number; title: string | null }[];
  criteria: ReviewCriterionStat[];
  weakest: ReviewCriterionStat | null;
  strongest: ReviewCriterionStat | null;
  notes: string[];
  practice: PracticeSuggestion | null;
};



// --- Your AI (Settings) ---------------------------------------------------

export type ProviderId = "ollama" | "openai" | "anthropic" | "gemini" | "openai_compatible";

export type AIProviderInfo = {
  id: ProviderId;
  label: string;
  kind: "local" | "cloud";
  needs_key: boolean;
  needs_base_url: boolean;
  default_base_url: string | null;
  default_text_model: string;
  default_vision_model: string;
  key_url: string | null;
  docs_url: string | null;
  blurb: string;
};

/** A session-only cloud connection. The key itself never comes back from the server. */
export type AIConnection = { provider: ProviderId; base_url: string | null; expires_at: string };

export type SavedAISettings = {
  provider: ProviderId;
  base_url: string | null;
  text_model: string;
  vision_model: string;
  updated_at: string | null;
};

export type AISettingsView = {
  mode: "default" | "custom";
  settings: SavedAISettings | null;
  connection: AIConnection | null;
  server_default: { provider: string; text_model: string; vision_model: string; ai_enabled: boolean };
  providers: AIProviderInfo[];
  policy: { allow_private_addresses: boolean; session_minutes: number; server_in_docker: boolean };
};

export type AIModelInfo = { name: string; vision: boolean | null };

export type AIModelCheck = {
  name: string;
  found: boolean;
  vision: boolean | null;
  install_command: string | null;
  message: string | null;
};

export type AITestResult = {
  ok: boolean;
  reachable: boolean;
  models: AIModelInfo[];
  error: { kind: string; message: string; fix_in_settings: boolean } | null;
  text_model: AIModelCheck | null;
  vision_model: AIModelCheck | null;
  problems: string[];
  warnings: string[];
};

export type AIStatus = {
  client_qa: boolean;
  engine: string;
  reason: string | null;
  model: string;
  source: "user" | "server";
  provider: string;
  provider_label: string;
  fix_in_settings: boolean;
};

// --- Brief material (Settings) --------------------------------------------

export type MaterialKind = {
  id: string;
  title: string;
  per_run: number;
  builtin: number;
  yours: number;
  /** Share of this kind's pool that appeared in your last 30 briefs (0-1). */
  seen_share: number;
  /** Part of automatic top-ups. */
  auto: boolean;
};

export type MaterialTerm = { id: string; kind: string; label: string; summary: string; created_at: string | null };

export type MaterialView = {
  auto_generate: boolean;
  status: {
    state: "idle" | "running" | "done" | "failed";
    message: string | null;
    added: Record<string, number>;
    trigger: "manual" | "auto" | null;
    started_at: string | null;
    finished_at: string | null;
  };
  kinds: MaterialKind[];
  terms: MaterialTerm[];
  ai: { available: boolean; reason: string | null; provider_label: string; model: string; source: "user" | "server" };
  limits: { max_terms: number; used: number };
};

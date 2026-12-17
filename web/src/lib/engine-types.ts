// The shapes the engine's private API returns (engine/dashboard/views.py). Dates are ISO strings.

export type Stage = "making" | "with_people" | "done" | "stopped";

export type PieceRow = {
  id: number;
  title: string;
  format: "reel" | "image";
  template: string | null;
  status: string;
  status_label: string;
  stage: Stage;
  revision: number;
  picked_on: string | null;
  updated_at: string | null;
  handed_off_at: string | null;
  posted_at: string | null;
  can_withdraw: boolean;
  /** Post pages only: whether the social poster can be asked to email the founder its review link again. */
  can_review_again?: boolean;
};

export type Overview = {
  now: string;
  today: string;
  engine: {
    paused: boolean;
    paused_changed_at: string | null;
    paused_changed_by: string | null;
    jobs_on: boolean;
    research_on: boolean;
    ideas_on: boolean;
    content_on: boolean;
    drive_ready: boolean;
    email_on: boolean;
    last_heartbeat: string | null;
  };
  spend: {
    month: string;
    spent: number;
    cap: number | null;
    share: number | null;
    by_step: { step: string; spent: number }[];
    by_day: { day: string; spent: number }[];
  };
  ideas: {
    batches: { kind: string; status: string; sent_at: string | null; suggestion: string | null }[];
    list: {
      id: number;
      title: string;
      format: string;
      label: string;
      rank: number;
      status: string;
      from_suggestion: boolean;
      hook: string;
    }[];
    pick: { idea_id: number; title: string | null; by: string; automatic: boolean; at: string | null } | null;
  };
  pieces: PieceRow[];
  alerts: { subject: string; opened_at: string | null; times_seen: number; sent: boolean }[];
  runs: {
    job: string;
    run_date: string | null;
    status: string;
    started_at: string | null;
    finished_at: string | null;
    detail: string | null;
  }[];
};

export type PostList = { items: PieceRow[]; next_before: number | null };

export type PostDetail = PieceRow & {
  idea: {
    id: number;
    title: string;
    hook: string;
    angle: string;
    cta: string;
    label: string;
    evidence: string;
    sources: { url?: string; site?: string; published?: string; quote?: string }[];
  };
  script: Record<string, unknown> | null;
  captions: Record<string, string> | null;
  qa: Record<string, unknown> | null;
  gate_notes: string | null;
  feedback: string | null;
  detail: string | null;
  created_at: string | null;
  rendered_at: string | null;
  media: { type: string } | null;
  drive_folder_url: string | null;
};

export type WeekPost = PieceRow & { feedback: string | null; has_media: boolean };

export type Weeks = {
  weeks: {
    start: string;
    end: string;
    this_week: boolean;
    posts: WeekPost[];
    counts: Record<Stage, number>;
  }[];
};

export type Rate = { key: string; made: number; decided: number; posted: number; rate: number | null };

export type Insights = {
  weeks_counted: number;
  since: string;
  made: number;
  decided: number;
  posted: number;
  approval: number | null;
  first_try: number;
  pick_to_post_hours: number | null;
  pick_to_founder_hours: number | null;
  failed: number;
  withdrawn: number;
  cost: { month: string; spent: number; posted: number; per_post: number | null };
  picks: { marketing: number; automatic: number };
  weeks: { start: string; posted: number; turned_down: number; open: number }[];
  by_template: Rate[];
  by_pain_point: (Rate & { id: string | null })[];
  by_format: Rate[];
  reasons: { id: number; title: string; said: string; status: string; status_label: string }[];
};

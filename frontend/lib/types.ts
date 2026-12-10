export type Requirement = {
  label: string;
  kind: string;
  section: string;
};

export type Brief = {
  title: string;
  company: string;
  must_haves: Requirement[];
  nice_to_haves: Requirement[];
  deal_breakers: string[];
  years_required: number | null;
  location: string;
  remote_policy: string;
  compliance_warnings: string[];
  primary_language: string | null;
};

export type SequenceStep = {
  step: number;
  delay_days: number;
  subject: string;
  body: string;
};

export type Outreach = {
  id: string;
  status: string;
  sequence: SequenceStep[];
  sent_steps?: number[];
};

export type Candidate = {
  id: string;
  name: string;
  source: string;
  profile_url: string;
  title: string;
  company: string;
  location: string;
  email: string | null;
  skills: string[];
  score: number;
  status: string;
  must_haves_met: string[];
  missing: string[];
  evidence: string[];
  why_match: string;
  filter_reasons: string[];
  outreach: Outreach | null;
  feedback: { rating: string; reason: string } | null;
};

export type SourceInfo = {
  name: string;
  status: string;
  message: string;
  query: string | null;
  fetched: number;
};

export type RolePayload = {
  role: {
    id: string;
    title: string;
    company: string;
    brief: Brief;
    created_at: string;
    job_description: string;
  };
  candidates: Candidate[];
  filtered_out: Candidate[];
  sources: SourceInfo[];
  preference_note: string;
  added?: number;
  skipped?: number;
};

export type RoleSummary = {
  id: string;
  title: string;
  company: string;
  created_at: string;
  candidate_count: number;
  filtered_count: number;
};

export type Connector = {
  id: string;
  name: string;
  state: "ready" | "limited" | "off" | "error" | string;
  detail: string;
};

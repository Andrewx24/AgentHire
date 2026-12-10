"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, formatWhen } from "@/lib/api";
import type { Candidate, Requirement, RolePayload } from "@/lib/types";

const RATINGS = [
  { id: "good_fit", label: "Good fit" },
  { id: "bad_fit", label: "Not a fit" },
  { id: "interviewed", label: "Interviewed" },
] as const;

export default function RolePage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [payload, setPayload] = useState<RolePayload | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!id) return;
    api<RolePayload>(`/api/roles/${id}`)
      .then(setPayload)
      .catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : "Could not load this shortlist."),
      );
  }, [id]);

  function replaceCandidate(next: Candidate) {
    setPayload((current) => {
      if (!current) return current;
      const candidates = current.candidates.filter((item) => item.id !== next.id);
      const filteredOut = current.filtered_out.filter((item) => item.id !== next.id);
      if (next.status === "filtered") {
        return { ...current, candidates, filtered_out: [...filteredOut, next] };
      }
      const ranked = [...candidates, next].sort(
        (a, b) => b.score - a.score || a.name.localeCompare(b.name),
      );
      return { ...current, candidates: ranked, filtered_out: filteredOut };
    });
  }

  if (error) {
    return (
      <p className="error" role="alert">
        {error} <Link href="/">Back to find</Link>
      </p>
    );
  }
  if (!payload) return <p className="muted">Loading shortlist…</p>;

  const { role, candidates, filtered_out: filtered } = payload;
  const brief = role.brief;

  return (
    <div className="stack">
      <div>
        <p className="eyebrow">Shortlist</p>
        <h1>{role.title}</h1>
        <p className="lede">
          {role.company ? `${role.company} · ` : ""}
          {formatWhen(role.created_at)}
          {brief.location ? ` · ${brief.location}` : ""} · {brief.remote_policy}
        </p>
      </div>
      <div className="layout">
        <aside className="brief panel">
          <section>
            <h2>Must-haves</h2>
            <RequirementList items={brief.must_haves} empty="None extracted." />
          </section>
          <section>
            <h2>Nice to have</h2>
            <RequirementList items={brief.nice_to_haves} empty="None extracted." />
          </section>
          {brief.deal_breakers.length > 0 ? (
            <section>
              <h2>Deal-breakers</h2>
              <ul>
                {brief.deal_breakers.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>
          ) : null}
          {brief.compliance_warnings.map((warning) => (
            <p className="warn" key={warning}>
              {warning}
            </p>
          ))}
          {payload.preference_note ? <p className="muted">{payload.preference_note}</p> : null}
          <details>
            <summary>Job description</summary>
            <p className="draft">{role.job_description}</p>
          </details>
        </aside>
        <div className="stack">
          {(payload.sources ?? []).map((source) => (
            <p className="muted" key={source.name}>
              {source.name}: {source.status}. {source.message}
              {source.query ? ` Query: ${source.query}` : ""}
            </p>
          ))}
          {candidates.length === 0 ? (
            <p className="warn">
              No one on this search showed every must-have. People below came back from the
              source and were filtered. Nobody was added to fill the list.
            </p>
          ) : null}
          <div className="cards">
            {candidates.map((candidate) => (
              <CandidateCard
                key={candidate.id}
                candidate={candidate}
                onChange={replaceCandidate}
              />
            ))}
          </div>
          {filtered.length > 0 ? (
            <details open={candidates.length === 0}>
              <summary>Filtered out ({filtered.length})</summary>
              <div className="cards" style={{ marginTop: 12 }}>
                {filtered.map((candidate) => (
                  <CandidateCard
                    key={candidate.id}
                    candidate={candidate}
                    onChange={replaceCandidate}
                  />
                ))}
              </div>
            </details>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function RequirementList({ items, empty }: { items: Requirement[]; empty: string }) {
  if (items.length === 0) return <p className="muted">{empty}</p>;
  return (
    <ul>
      {items.map((item) => (
        <li key={`${item.kind}-${item.label}`}>{item.label}</li>
      ))}
    </ul>
  );
}

function CandidateCard({
  candidate,
  onChange,
}: {
  candidate: Candidate;
  onChange: (next: Candidate) => void;
}) {
  const [reason, setReason] = useState(candidate.feedback?.reason ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const scoreClass = candidate.score >= 75 ? "" : candidate.score >= 55 ? "mid" : "low";

  async function rate(rating: string) {
    setBusy(true);
    setError("");
    try {
      const next = await api<Candidate>(`/api/candidates/${candidate.id}/feedback`, {
        method: "POST",
        body: JSON.stringify({ rating, reason }),
      });
      onChange({ ...candidate, ...next });
    } catch (caught: unknown) {
      setError(caught instanceof Error ? caught.message : "Could not save feedback.");
    } finally {
      setBusy(false);
    }
  }

  async function draft() {
    setBusy(true);
    setError("");
    try {
      const outreach = await api<NonNullable<Candidate["outreach"]>>(
        `/api/candidates/${candidate.id}/outreach`,
        { method: "POST" },
      );
      onChange({ ...candidate, outreach });
    } catch (caught: unknown) {
      setError(caught instanceof Error ? caught.message : "Could not draft outreach.");
    } finally {
      setBusy(false);
    }
  }

  async function approve() {
    if (!candidate.outreach) return;
    setBusy(true);
    setError("");
    try {
      const outreach = await api<NonNullable<Candidate["outreach"]>>(
        `/api/outreach/${candidate.outreach.id}/approve`,
        { method: "POST" },
      );
      onChange({ ...candidate, outreach });
    } catch (caught: unknown) {
      setError(caught instanceof Error ? caught.message : "Could not mark the draft reviewed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="card panel">
      <div className="card-top">
        <div className={`score ${scoreClass}`} aria-label={`Score ${candidate.score}`}>
          {candidate.score}
        </div>
        <div className="identity">
          <a href={candidate.profile_url} target="_blank" rel="noreferrer">
            {candidate.name}
          </a>
          <span className="muted">
            {candidate.source}
            {candidate.location ? ` · ${candidate.location}` : ""}
            {candidate.company ? ` · ${candidate.company}` : ""}
          </span>
          {candidate.title ? <span>{candidate.title}</span> : null}
          {candidate.email ? <span className="muted">Public email: {candidate.email}</span> : null}
        </div>
      </div>
      <p>{candidate.why_match}</p>
      {candidate.filter_reasons.length > 0 ? (
        <ul>
          {candidate.filter_reasons.map((reasonText) => (
            <li key={reasonText}>{reasonText}</li>
          ))}
        </ul>
      ) : null}
      {candidate.evidence.length > 0 ? (
        <div>
          {candidate.evidence.map((quote) => (
            <blockquote className="quote" key={quote}>
              {quote}
            </blockquote>
          ))}
        </div>
      ) : null}
      {candidate.missing.length > 0 ? (
        <div className="chips" aria-label="Missing">
          {candidate.missing.map((item) => (
            <span className="chip" key={item}>
              Missing: {item}
            </span>
          ))}
        </div>
      ) : null}
      <label htmlFor={`reason-${candidate.id}`}>Reason</label>
      <input
        id={`reason-${candidate.id}`}
        type="text"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        placeholder="What made this a fit or not"
      />
      <div className="row">
        {RATINGS.map((rating) => (
          <button
            key={rating.id}
            className="tiny"
            type="button"
            aria-pressed={candidate.feedback?.rating === rating.id}
            disabled={busy}
            onClick={() => rate(rating.id)}
          >
            {rating.label}
          </button>
        ))}
        <button className="ghost" type="button" disabled={busy} onClick={draft}>
          Draft outreach
        </button>
      </div>
      {candidate.status !== "sourced" && candidate.status !== "filtered" ? (
        <p className="muted">
          Status: {candidate.status.replaceAll("_", " ")}
          {candidate.feedback?.reason ? ` — ${candidate.feedback.reason}` : ""}
        </p>
      ) : null}
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      {candidate.outreach ? (
        <div className="stack">
          {candidate.outreach.sequence.map((step) => (
            <section key={step.step}>
              <h3>
                Step {step.step}
                {step.delay_days ? ` · day ${step.delay_days}` : ""} — {step.subject}
              </h3>
              <div className="draft">{step.body}</div>
            </section>
          ))}
          {candidate.outreach.sequence.some((step) =>
            step.body.includes("[Your name]") || step.body.includes("[Your mailing address]"),
          ) ? (
            <p className="warn">
              This draft still says [Your name] and [Your mailing address]. Set SENDER_NAME and
              PHYSICAL_ADDRESS in the environment if you want them filled in. Nothing is sent either way.
            </p>
          ) : null}
          <div className="row">
            <button
              className="tiny"
              type="button"
              disabled={busy || candidate.outreach.status === "approved"}
              onClick={approve}
            >
              {candidate.outreach.status === "approved" ? "Reviewed" : "Mark reviewed"}
            </button>
            <span className="muted">Reviewing a draft does not send it. Sending is off.</span>
          </div>
        </div>
      ) : null}
    </article>
  );
}

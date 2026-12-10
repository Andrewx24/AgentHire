"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, formatWhen } from "@/lib/api";
import type { RolePayload, RoleSummary } from "@/lib/types";

const SAMPLE = `Senior Backend Engineer
Company: Northwind
Remote

Requirements
- Python

Nice to have
- PostgreSQL
- FastAPI
`;

export default function FindPage() {
  const router = useRouter();
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [roles, setRoles] = useState<RoleSummary[]>([]);
  const [rolesError, setRolesError] = useState("");

  useEffect(() => {
    api<{ roles: RoleSummary[] }>("/api/roles")
      .then((body) => setRoles(body.roles))
      .catch((reason: unknown) => setRolesError(message(reason)));
  }, []);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api<RolePayload>("/api/roles", {
        method: "POST",
        body: JSON.stringify({ job_description: description, limit: 8 }),
      });
      router.push(`/roles/${result.role.id}`);
    } catch (reason: unknown) {
      setError(message(reason));
      setBusy(false);
    }
  }

  return (
    <div className="finder">
      <div>
        <p className="eyebrow">Find candidates</p>
        <h1>Paste a job. Get people who match.</h1>
        <p className="lede">
          AgentHire reads the requirements, searches GitHub, and ranks the profiles it
          actually found. It does not fill gaps with invented people.
        </p>
      </div>
      <form className="panel stack" style={{ padding: 18 }} onSubmit={onSubmit}>
        <label htmlFor="jd">Job description</label>
        <textarea
          id="jd"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          placeholder="Paste the role here. Include must-have skills, location, and years if they matter."
          required
        />
        {error ? (
          <p className="error" role="alert">
            {error}
          </p>
        ) : null}
        <div className="row">
          <button className="primary" type="submit" disabled={busy || description.trim().length < 10}>
            {busy ? "Searching GitHub…" : "Find candidates"}
          </button>
          <button className="ghost" type="button" onClick={() => setDescription(SAMPLE)}>
            Use a sample description
          </button>
        </div>
      </form>
      <section>
        <h2>Recent shortlists</h2>
        {rolesError ? <p className="error">{rolesError}</p> : null}
        {!rolesError && roles.length === 0 ? <p className="muted">No shortlists yet.</p> : null}
        <div className="recent">
          {roles.map((role) => (
            <Link key={role.id} href={`/roles/${role.id}`}>
              <span>
                {role.title}
                {role.company ? ` · ${role.company}` : ""}
              </span>
              <span className="muted">
                {role.candidate_count} ranked
                {role.filtered_count ? ` · ${role.filtered_count} filtered` : ""} · {formatWhen(role.created_at)}
              </span>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}

function message(reason: unknown): string {
  return reason instanceof Error ? reason.message : "Something went wrong.";
}

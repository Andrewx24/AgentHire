"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, formatWhen } from "@/lib/api";

type Person = {
  id: string;
  role_id: string;
  role_title: string;
  role_created_at: string;
  name: string;
  status: string;
  score: number;
  profile_url: string;
  source: string;
};

type Board = {
  counts: Record<string, number>;
  filtered_count: number;
  candidates: Person[];
};

const GROUPS = [
  ["shortlisted", "Shortlisted"],
  ["contacted", "Contacted"],
  ["replied", "Replied"],
  ["interview", "Interview"],
  ["sourced", "Sourced"],
  ["rejected", "Rejected"],
] as const;

export default function PipelinePage() {
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Board>("/api/pipeline")
      .then(setBoard)
      .catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : "Could not load the pipeline."),
      );
  }, []);

  if (error) {
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  }
  if (!board) return <p className="muted">Loading pipeline…</p>;

  const total = board.candidates.length;

  return (
    <div className="stack">
      <div>
        <p className="eyebrow">Pipeline</p>
        <h1>Where each person stands.</h1>
        <p className="lede">
          {total === 0
            ? "Nobody is on the board yet. A search on Find is what adds people."
            : `${total} saved ${total === 1 ? "person" : "people"}. Status changes stay on the person you already saved.`}
          {board.filtered_count > 0
            ? ` ${board.filtered_count} did not meet the must-haves and stay off this board.`
            : ""}
        </p>
      </div>
      <div className="board">
        {GROUPS.map(([status, label]) => {
          const people = board.candidates.filter((person) => person.status === status);
          return (
            <section className="panel group" key={status}>
              <h2>
                {label} <span className="muted">{board.counts[status] ?? people.length}</span>
              </h2>
              {people.length === 0 ? (
                <p className="muted">None</p>
              ) : (
                people.map((person) => (
                  <Link className="person" key={person.id} href={`/roles/${person.role_id}`}>
                    <span>
                      <strong>{person.name}</strong>
                      <span className="muted">
                        {" "}
                        · {person.role_title} · {formatWhen(person.role_created_at)} · {person.source}
                      </span>
                    </span>
                    <span>{person.score}</span>
                  </Link>
                ))
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}

"""Local SQLite CRM: roles, candidates, feedback, and outreach drafts."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from agenthire.models import Profile, RoleBrief, Score
from agenthire.scoring import PreferenceContext

SCHEMA = """
CREATE TABLE IF NOT EXISTS roles (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  company TEXT NOT NULL DEFAULT '',
  job_description TEXT NOT NULL,
  brief_json TEXT NOT NULL,
  meta_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS candidates (
  id TEXT PRIMARY KEY,
  role_id TEXT NOT NULL,
  source TEXT NOT NULL,
  external_id TEXT NOT NULL,
  name TEXT NOT NULL,
  profile_url TEXT NOT NULL,
  title TEXT NOT NULL DEFAULT '',
  company TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  email TEXT,
  skills_json TEXT NOT NULL,
  bio TEXT NOT NULL DEFAULT '',
  score INTEGER NOT NULL,
  score_json TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
  id TEXT PRIMARY KEY,
  candidate_id TEXT NOT NULL,
  role_id TEXT NOT NULL,
  rating TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outreach (
  id TEXT PRIMARY KEY,
  candidate_id TEXT NOT NULL,
  role_id TEXT NOT NULL,
  sequence_json TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  approved_at TEXT,
  sent_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS sends (
  id TEXT PRIMARY KEY,
  outreach_id TEXT NOT NULL,
  candidate_id TEXT NOT NULL,
  step INTEGER NOT NULL,
  gmail_id TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""

_FEEDBACK_STATUS = {
    "good_fit": "shortlisted",
    "bad_fit": "rejected",
    "interviewed": "interview",
}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._session() as conn:
            conn.executescript(SCHEMA)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(roles)")}
            if "meta_json" not in columns:
                conn.execute("ALTER TABLE roles ADD COLUMN meta_json TEXT NOT NULL DEFAULT '{}'")
            outreach_columns = {row[1] for row in conn.execute("PRAGMA table_info(outreach)")}
            if outreach_columns and "sent_json" not in outreach_columns:
                conn.execute(
                    "ALTER TABLE outreach ADD COLUMN sent_json TEXT NOT NULL DEFAULT '[]'"
                )

    @contextmanager
    def _session(self):
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def save_run(
        self,
        *,
        job_description: str,
        brief: RoleBrief,
        ranked: list[tuple[Profile, Score]],
        filtered: list[tuple[Profile, Score]],
        meta: dict | None = None,
    ) -> str:
        role_id = new_id("role")
        created = utcnow()
        with self._lock, self._session() as conn:
            conn.execute(
                """
                INSERT INTO roles (id, title, company, job_description, brief_json, meta_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    role_id,
                    brief.title,
                    brief.company,
                    job_description,
                    brief.model_dump_json(),
                    json.dumps(meta or {}),
                    created,
                ),
            )
            for profile, score in ranked:
                self._insert_candidate(conn, role_id, profile, score, "sourced", created)
            for profile, score in filtered:
                self._insert_candidate(conn, role_id, profile, score, "filtered", created)
        self.export_role(role_id)
        return role_id

    def _insert_candidate(
        self,
        conn: sqlite3.Connection,
        role_id: str,
        profile: Profile,
        score: Score,
        status: str,
        created: str,
    ) -> None:
        conn.execute(
            """
            INSERT INTO candidates (
              id, role_id, source, external_id, name, profile_url, title, company,
              location, email, skills_json, bio, score, score_json, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id("cand"),
                role_id,
                profile.source,
                profile.external_id,
                profile.name,
                profile.profile_url,
                profile.title,
                profile.company,
                profile.location,
                profile.email,
                json.dumps(profile.skills),
                profile.bio,
                score.score,
                score.model_dump_json(),
                status,
                created,
            ),
        )

    def get_run(self, role_id: str) -> dict:
        with self._lock, self._session() as conn:
            role = conn.execute("SELECT * FROM roles WHERE id = ?", (role_id,)).fetchone()
            if role is None:
                raise KeyError(role_id)
            rows = conn.execute(
                "SELECT * FROM candidates WHERE role_id = ? ORDER BY score DESC, name ASC",
                (role_id,),
            ).fetchall()
            candidates = []
            filtered = []
            for row in rows:
                record = self._candidate_record(conn, row)
                if record["status"] == "filtered":
                    filtered.append(record)
                else:
                    candidates.append(record)
        brief = json.loads(role["brief_json"])
        meta = json.loads(role["meta_json"] or "{}")
        return {
            "role": {
                "id": role["id"],
                "title": role["title"],
                "company": role["company"],
                "job_description": role["job_description"],
                "brief": brief,
                "created_at": role["created_at"],
            },
            "candidates": candidates,
            "filtered_out": filtered,
            "sources": meta.get("sources", []),
            "preference_note": meta.get("preference_note", ""),
        }

    def list_roles(self) -> list[dict]:
        with self._lock, self._session() as conn:
            rows = conn.execute("SELECT * FROM roles ORDER BY created_at DESC").fetchall()
            roles = []
            for row in rows:
                count = conn.execute(
                    "SELECT COUNT(*) AS n FROM candidates WHERE role_id = ? AND status != 'filtered'",
                    (row["id"],),
                ).fetchone()["n"]
                filtered = conn.execute(
                    "SELECT COUNT(*) AS n FROM candidates WHERE role_id = ? AND status = 'filtered'",
                    (row["id"],),
                ).fetchone()["n"]
                roles.append(
                    {
                        "id": row["id"],
                        "title": row["title"],
                        "company": row["company"],
                        "created_at": row["created_at"],
                        "candidate_count": count,
                        "filtered_count": filtered,
                    }
                )
        return roles

    def get_candidate(self, candidate_id: str) -> dict:
        with self._lock, self._session() as conn:
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            if row is None:
                raise KeyError(candidate_id)
            return self._candidate_record(conn, row)

    def add_feedback(self, candidate_id: str, rating: str, reason: str) -> dict:
        if rating not in _FEEDBACK_STATUS:
            raise ValueError("rating must be good_fit, bad_fit, or interviewed")
        created = utcnow()
        with self._lock, self._session() as conn:
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            if row is None:
                raise KeyError(candidate_id)
            conn.execute(
                """
                INSERT INTO feedback (id, candidate_id, role_id, rating, reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (new_id("fb"), candidate_id, row["role_id"], rating, reason.strip(), created),
            )
            conn.execute(
                "UPDATE candidates SET status = ? WHERE id = ?",
                (_FEEDBACK_STATUS[rating], candidate_id),
            )
            updated = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            record = self._candidate_record(conn, updated)
        self.export_role(record["role_id"])
        return record

    def known_identities(self, role_id: str) -> set[tuple[str, str]]:
        with self._session() as conn:
            rows = conn.execute(
                "SELECT source, external_id FROM candidates WHERE role_id = ?",
                (role_id,),
            ).fetchall()
        return {(row["source"], row["external_id"].lower()) for row in rows}

    def add_candidates(
        self,
        role_id: str,
        ranked: list[tuple[Profile, Score]],
        filtered: list[tuple[Profile, Score]],
    ) -> int:
        created = utcnow()
        with self._lock, self._session() as conn:
            for profile, score in ranked:
                self._insert_candidate(conn, role_id, profile, score, "sourced", created)
            for profile, score in filtered:
                self._insert_candidate(conn, role_id, profile, score, "filtered", created)
        added = len(ranked) + len(filtered)
        if added:
            self.export_role(role_id)
        return added

    def update_role_brief(self, role_id: str, brief: RoleBrief, meta: dict) -> None:
        with self._session() as conn:
            conn.execute(
                """
                UPDATE roles
                SET brief_json = ?, meta_json = ?
                WHERE id = ?
                """,
                (brief.model_dump_json(), json.dumps(meta), role_id),
            )

    def set_status(self, candidate_id: str, status: str) -> dict:
        allowed = {"sourced", "shortlisted", "contacted", "replied", "interview", "rejected"}
        if status not in allowed:
            raise ValueError(f"Status must be one of: {', '.join(sorted(allowed))}.")
        with self._lock, self._session() as conn:
            row = conn.execute(
                "SELECT * FROM candidates WHERE id = ?", (candidate_id,)
            ).fetchone()
            if row is None:
                raise KeyError(candidate_id)
            conn.execute(
                "UPDATE candidates SET status = ? WHERE id = ?",
                (status, candidate_id),
            )
            role_id = row["role_id"]
        self.export_role(role_id)
        return self.get_candidate(candidate_id)

    def record_reply(self, candidate_id: str, note: str) -> dict:
        text = note.strip()
        if not text:
            raise ValueError("A reply note is required.")
        with self._lock, self._session() as conn:
            row = conn.execute(
                "SELECT * FROM candidates WHERE id = ?", (candidate_id,)
            ).fetchone()
            if row is None:
                raise KeyError(candidate_id)
            conn.execute(
                """
                INSERT INTO feedback (id, candidate_id, role_id, rating, reason, created_at)
                VALUES (?, ?, ?, 'replied', ?, ?)
                """,
                (new_id("fb"), candidate_id, row["role_id"], text, utcnow()),
            )
            conn.execute(
                "UPDATE candidates SET status = 'replied' WHERE id = ?",
                (candidate_id,),
            )
            role_id = row["role_id"]
        self.export_role(role_id)
        return self.get_candidate(candidate_id)

    def pending_sends(self) -> list[dict]:
        with self._lock, self._session() as conn:
            rows = conn.execute(
                """
                SELECT s.gmail_id, s.candidate_id, s.step, c.name, c.status
                FROM sends s
                JOIN candidates c ON c.id = s.candidate_id
                ORDER BY s.created_at
                """
            ).fetchall()
        return [
            {
                "gmail_id": row["gmail_id"],
                "candidate_id": row["candidate_id"],
                "step": row["step"],
                "name": row["name"],
                "status": row["status"],
            }
            for row in rows
        ]

    def mark_step_sent(self, outreach_id: str, step: int, gmail_id: str) -> dict:
        with self._lock, self._session() as conn:
            row = conn.execute(
                "SELECT * FROM outreach WHERE id = ?", (outreach_id,)
            ).fetchone()
            if row is None:
                raise KeyError(outreach_id)
            sent = json.loads(row["sent_json"] or "[]")
            if step not in sent:
                sent.append(step)
            conn.execute(
                """
                UPDATE outreach
                SET sent_json = ?, status = 'sent'
                WHERE id = ?
                """,
                (json.dumps(sent), outreach_id),
            )
            conn.execute(
                """
                INSERT INTO sends (id, outreach_id, candidate_id, step, gmail_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (new_id("snd"), outreach_id, row["candidate_id"], step, gmail_id, utcnow()),
            )
            conn.execute(
                """
                UPDATE candidates
                SET status = 'contacted'
                WHERE id = ? AND status NOT IN ('replied', 'interview')
                """,
                (row["candidate_id"],),
            )
            candidate_id = row["candidate_id"]
            role_id = row["role_id"]
        self.export_role(role_id)
        candidate = self.get_candidate(candidate_id)
        return {
            "sent": True,
            "step": step,
            "detail": f"Step {step} was sent from Gmail.",
            "outreach": candidate["outreach"],
            "candidate": candidate,
        }

    def pipeline_summary(self) -> dict:
        with self._session() as conn:
            counts = {
                row["status"]: row["n"]
                for row in conn.execute(
                    "SELECT status, COUNT(*) AS n FROM candidates GROUP BY status"
                )
            }
            rows = conn.execute(
                """
                SELECT c.*, r.title AS role_title, r.created_at AS role_created_at
                FROM candidates c
                JOIN roles r ON r.id = c.role_id
                WHERE c.status != 'filtered'
                ORDER BY c.score DESC, c.name COLLATE NOCASE
                """
            ).fetchall()
            people = []
            for row in rows:
                people.append(
                    {
                        "id": row["id"],
                        "role_id": row["role_id"],
                        "role_title": row["role_title"],
                        "role_created_at": row["role_created_at"],
                        "name": row["name"],
                        "status": row["status"],
                        "score": row["score"],
                        "profile_url": row["profile_url"],
                        "source": row["source"],
                    }
                )
        ordered = ["shortlisted", "contacted", "replied", "interview", "sourced", "rejected"]
        return {
            "counts": {status: int(counts.get(status, 0)) for status in ordered},
            "filtered_count": int(counts.get("filtered", 0)),
            "candidates": people,
        }

    def preference_context(self) -> PreferenceContext:
        with self._lock, self._session() as conn:
            rows = conn.execute(
                """
                SELECT f.rating, f.reason, c.name, c.skills_json
                FROM feedback f
                JOIN candidates c ON c.id = f.candidate_id
                ORDER BY f.created_at DESC
                LIMIT 20
                """
            ).fetchall()
        good: list[str] = []
        good_notes: list[str] = []
        bad_notes: list[str] = []
        for row in rows:
            skills = json.loads(row["skills_json"] or "[]")
            reason = (row["reason"] or "").strip()
            if row["rating"] == "replied":
                continue
            if row["rating"] in {"good_fit", "interviewed"}:
                for skill in skills:
                    if skill not in good:
                        good.append(skill)
                if reason:
                    good_notes.append(f"{row['name']}: {reason}")
            elif reason:
                bad_notes.append(f"{row['name']}: {reason}")
        bits: list[str] = []
        if good_notes:
            bits.append("Good fits — " + "; ".join(good_notes[:3]))
        if bad_notes:
            bits.append("Not a fit — " + "; ".join(bad_notes[:3]))
        note = ""
        if bits:
            note = "What recent decisions emphasized: " + ". ".join(bits) + "."
        return PreferenceContext(note=note, good_skills=good)

    def save_outreach(self, candidate_id: str, sequence: list[dict]) -> dict:
        created = utcnow()
        with self._lock, self._session() as conn:
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            if row is None:
                raise KeyError(candidate_id)
            outreach_id = new_id("out")
            conn.execute(
                """
                INSERT INTO outreach (
                  id, candidate_id, role_id, sequence_json, status, created_at, approved_at
                ) VALUES (?, ?, ?, ?, 'draft', ?, NULL)
                """,
                (outreach_id, candidate_id, row["role_id"], json.dumps(sequence), created),
            )
            saved = conn.execute("SELECT * FROM outreach WHERE id = ?", (outreach_id,)).fetchone()
            return _outreach_record(saved)

    def get_outreach(self, outreach_id: str) -> dict:
        with self._lock, self._session() as conn:
            row = conn.execute("SELECT * FROM outreach WHERE id = ?", (outreach_id,)).fetchone()
            if row is None:
                raise KeyError(outreach_id)
            return _outreach_record(row)

    def approve_outreach(self, outreach_id: str) -> dict:
        approved_at = utcnow()
        with self._lock, self._session() as conn:
            row = conn.execute("SELECT * FROM outreach WHERE id = ?", (outreach_id,)).fetchone()
            if row is None:
                raise KeyError(outreach_id)
            conn.execute(
                "UPDATE outreach SET status = 'approved', approved_at = ? WHERE id = ?",
                (approved_at, outreach_id),
            )
            saved = conn.execute("SELECT * FROM outreach WHERE id = ?", (outreach_id,)).fetchone()
            return _outreach_record(saved)

    def export_role(self, role_id: str) -> Path:
        payload = self.get_run(role_id)
        directory = self.path.parent / "roles" / role_id
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / "candidates.json"
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return target

    def _candidate_record(self, conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
        score = json.loads(row["score_json"])
        outreach = conn.execute(
            """
            SELECT * FROM outreach WHERE candidate_id = ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (row["id"],),
        ).fetchone()
        feedback = conn.execute(
            """
            SELECT rating, reason, created_at FROM feedback
            WHERE candidate_id = ? ORDER BY created_at DESC LIMIT 1
            """,
            (row["id"],),
        ).fetchone()
        return {
            "id": row["id"],
            "role_id": row["role_id"],
            "source": row["source"],
            "external_id": row["external_id"],
            "name": row["name"],
            "profile_url": row["profile_url"],
            "title": row["title"],
            "company": row["company"],
            "location": row["location"],
            "email": row["email"],
            "skills": json.loads(row["skills_json"] or "[]"),
            "bio": row["bio"],
            "score": row["score"],
            "passed": row["status"] != "filtered",
            "status": row["status"],
            "must_haves_met": score.get("must_haves_met", []),
            "missing": score.get("missing", []),
            "evidence": score.get("evidence", []),
            "why_match": score.get("why_match", ""),
            "filter_reasons": score.get("filter_reasons", []),
            "stages": score.get("stages", {}),
            "outreach": _outreach_record(outreach) if outreach else None,
            "feedback": (
                {
                    "rating": feedback["rating"],
                    "reason": feedback["reason"],
                    "created_at": feedback["created_at"],
                }
                if feedback
                else None
            ),
        }


def _outreach_record(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "candidate_id": row["candidate_id"],
        "role_id": row["role_id"],
        "sequence": json.loads(row["sequence_json"]),
        "status": row["status"],
        "created_at": row["created_at"],
        "approved_at": row["approved_at"],
        "sent_steps": [int(step) for step in json.loads(row["sent_json"] or "[]")],
    }

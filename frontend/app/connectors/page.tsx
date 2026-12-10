"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Connector } from "@/lib/types";

export default function ConnectorsPage() {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ connectors: Connector[] }>("/api/connectors")
      .then((body) => setConnectors(body.connectors))
      .catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : "Could not load connectors."),
      );
  }, []);

  async function checkReplies() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = await api<{ checked: number; replies: { name: string }[] }>(
        "/api/gmail/replies",
        { method: "POST" },
      );
      const names = body.replies.map((item) => item.name);
      setNotice(
        names.length === 0
          ? `Checked ${body.checked} sent notes. No new replies.`
          : `Logged replies from ${names.join(", ")}.`,
      );
    } catch (caught: unknown) {
      setError(caught instanceof Error ? caught.message : "Could not check Gmail.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="eyebrow">MCP connectors</p>
      <h1>What this run can reach.</h1>
      <p className="lede">
        GitHub search is the live source. Apollo runs only with an API key. Gmail sends
        one reviewed step only when GMAIL_ACCESS_TOKEN is set. Reviewing a draft does not
        send it. Checking for replies only reads threads this app already sent.
      </p>
      <div className="row">
        <button className="ghost" type="button" disabled={busy} onClick={checkReplies}>
          {busy ? "Checking Gmail…" : "Check Gmail for replies"}
        </button>
      </div>
      {notice ? <p className="muted">{notice}</p> : null}
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      <div className="connectors">
        {connectors.map((connector) => (
          <article className="connector panel" key={connector.id}>
            <span className={`pill ${connector.state}`}>{label(connector.state)}</span>
            <h2>{connector.name}</h2>
            <p className="muted">{connector.detail}</p>
          </article>
        ))}
      </div>
    </div>
  );
}

function label(state: string): string {
  if (state === "ready") return "Connected";
  if (state === "limited") return "Limited";
  if (state === "error") return "Error";
  return "Off";
}

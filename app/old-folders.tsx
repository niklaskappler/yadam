"use client";

import { useEffect, useState } from "react";
import { countLabel, messageOf, post, request } from "./api";
import type { LayoutReport } from "./types";
import { useWorkspace } from "./workspace-state";

/** Offers to move files from the folders of earlier versions. Without them it shows nothing. */
export function OldFolders() {
  const { revision, refresh } = useWorkspace();
  const [report, setReport] = useState<LayoutReport | null>(null);
  const [message, setMessage] = useState("");
  const running = report?.running;
  useEffect(() => {
    let active = true;
    const load = () => request<LayoutReport>("layout").then((result) => { if (active) setReport(result); }).catch(() => { /* the rest of the page works without it */ });
    load();
    const timer = running ? setInterval(load, 1000) : undefined;
    return () => { active = false; clearInterval(timer); };
  }, [revision, running]);
  // Everything has a new place once the work is done.
  useEffect(() => running ? refresh : undefined, [running, refresh]);
  if (!report || (!running && !report.left && !report.total)) return null;
  const { left, done, total, kept } = report;
  return <section className="home-section" aria-labelledby="folders"><h2 id="folders">Folders on disk</h2><div>
    <p role="status">{message || (running ? `Moving ${done.toLocaleString("en")} of ${total.toLocaleString("en")}…`
      : left ? `${countLabel("Entries", left)} still ${left === 1 ? "uses" : "use"} the old folders Files and Assets. New files are sorted by type, for example into Fonts/raw and Fonts/unpacked.`
        : "Everything is sorted by type now.")}</p>
    {!running && kept.length > 0 && <ul className="hint">{kept.map((reason, index) => <li key={index}>{reason}</li>)}</ul>}
    {left > 0 && <button type="button" className="button" disabled={running} onClick={async () => {
      try { setReport({ ...await request<LayoutReport>("layout", post()), running: true }); setMessage(""); } catch (error) { setMessage(messageOf(error)); }
    }}>Sort into new folders</button>}</div></section>;
}

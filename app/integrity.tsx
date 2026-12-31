"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { browseUrl, countLabel, dateLabel, messageOf, post, request } from "./api";
import type { IntegrityReport } from "./types";
import { useWorkspace } from "./workspace-state";

const problems = { missing: "Missing", changed: "Damaged or changed" };

/** Whether the originals on disk are still the files that were added. */
export function Originals() {
  const { revision } = useWorkspace();
  const [report, setReport] = useState<IntegrityReport | null>(null);
  const [message, setMessage] = useState("");
  const running = report?.running;
  useEffect(() => {
    let active = true;
    const load = () => request<IntegrityReport>("integrity").then((result) => { if (active) setReport(result); }).catch(() => { /* the rest of the page works without it */ });
    load();
    const timer = running ? setInterval(load, 1000) : undefined;
    return () => { active = false; clearInterval(timer); };
  }, [revision, running]);
  if (!report?.originals) return null;
  const { checked, originals, last, done, total } = report;
  const found = report.problems.length;
  const status = running ? `Checking ${done.toLocaleString("en")} of ${total.toLocaleString("en")}…`
    : !checked ? "Not checked yet. Yadam does this by itself while it runs."
      : `${checked === originals ? "All" : `${checked.toLocaleString("en")} of`} ${countLabel("Originals", originals)} checked, last on ${dateLabel(last)}. ${found ? "" : "No damage found."}`;
  return <section className="home-section" aria-labelledby="originals"><h2 id="originals">Originals</h2><div>
    {found > 0 && <><p className="rights-warning"><strong>{countLabel("Originals", found)} cannot be trusted.</strong> Restore the file from your backup, or add it to Yadam again.</p>
      <ul className="table integrity-problems">{report.problems.map(({ id, name, path, problem }) => <li key={id}>
        <Link href={browseUrl({ source: id })}><strong>{name}</strong><span className="path">{path}</span><span>{problems[problem]}</span></Link></li>)}</ul></>}
    <p role="status">{message || status}</p>
    <button type="button" className="button" disabled={running} onClick={async () => {
      try { setReport({ ...await request<IntegrityReport>("integrity", post()), running: true }); setMessage(""); } catch (error) { setMessage(messageOf(error)); }
    }}>Check now</button></div></section>;
}

"use client";

import Link from "next/link";
import { useState } from "react";
import { formFields, messageOf, post, request } from "./api";
import { Dialog } from "./dialog";
import { useWorkspace } from "./workspace-state";

/** The same filters always give the same text, whatever order they were chosen in. */
const queryOf = (filters: Partial<Record<string, string>>) =>
  new URLSearchParams(Object.entries(filters).filter((entry): entry is [string, string] => Boolean(entry[1])).sort(([left], [right]) => left < right ? -1 : 1)).toString();

export function SaveSearch({ filters }: { filters: Partial<Record<string, string>> }) {
  const { overview, refresh } = useWorkspace();
  const [naming, setNaming] = useState(false);
  const [message, setMessage] = useState("");
  const query = queryOf(filters);
  // A search for similar pictures belongs to one asset, not to a question.
  if (filters.similar) return null;
  // Types and apps alone are in the navigation already.
  if (!Object.keys(filters).some((name) => filters[name] && !["area", "group", "app"].includes(name))) return null;
  const saved = overview.searches.find((entry) => entry.query === query);
  async function run(action: () => Promise<unknown>) {
    try { await action(); setNaming(false); setMessage(""); refresh(); } catch (error) { setMessage(messageOf(error)); }
  }
  return <section>
    {saved ? <button type="button" className="text-button" onClick={() => run(() => request("searches/" + saved.id, { method: "DELETE" }))}>Remove saved search “{saved.name}”</button>
      : <button type="button" className="text-button" onClick={() => setNaming(true)}>Save this search</button>}
    {!naming && message && <p role="status">{message}</p>}
    {naming && <Dialog title="Save this search" onClose={() => setNaming(false)}>
      <form className="form" onSubmit={(event) => { event.preventDefault(); const { name } = formFields(event.currentTarget); run(() => request("searches", post({ name, query }))); }}>
        <label>Name<input name="name" required maxLength={120} data-focus defaultValue={filters.q} /></label>
        <div className="form-end"><p role="status">{message}</p><button className="button solid">Save</button></div>
      </form></Dialog>}
  </section>;
}

export function SavedSearches() {
  const { overview, refresh } = useWorkspace();
  const [message, setMessage] = useState("");
  if (!overview.searches.length) return null;
  return <section className="home-section" aria-labelledby="searches"><h2 id="searches">Saved searches</h2><div>
    <ul className="table saved-searches">{overview.searches.map(({ id, name, query }) => <li key={id}>
      <Link href={"/browse?" + query}><strong>{name}</strong><span>{[...new URLSearchParams(query)].filter(([field]) => !["source", "collection"].includes(field)).map(([, value]) => value).join(", ")}</span></Link>
      <button type="button" className="text-button" aria-label={`Remove ${name}`} onClick={async () => {
        try { await request("searches/" + id, { method: "DELETE" }); refresh(); } catch (error) { setMessage(messageOf(error)); }
      }}>Remove</button></li>)}</ul><p role="status">{message}</p></div></section>;
}

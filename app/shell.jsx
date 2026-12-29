"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { browseUrl, mainGroups, otherCount } from "./api";
import { ImportDialog } from "./import-dialog";
import { useWorkspace } from "./workspace-state";

export function Shell({ children }) {
  const { overview } = useWorkspace();
  const pathname = usePathname();
  const params = useSearchParams();
  const [importing, setImporting] = useState(null);
  const current = pathname.startsWith("/fonts/") ? "Fonts" : pathname.startsWith("/presets/") ? "Presets" : params.get("group");
  const groups = [...mainGroups, ...(otherCount(overview.groups) ? ["Files"] : [])];

  useEffect(() => {
    // Files can be dropped anywhere. The import dialog has its own drop area once it is open.
    const hasFiles = (event) => event.dataTransfer?.types.includes("Files") && !document.querySelector("dialog[open]");
    const over = (event) => { if (hasFiles(event)) event.preventDefault(); };
    const drop = (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setImporting({ transfer: event.dataTransfer });
    };
    const open = () => setImporting({});
    window.addEventListener("dragover", over);
    window.addEventListener("drop", drop);
    window.addEventListener("yadam:add", open);
    return () => {
      window.removeEventListener("dragover", over);
      window.removeEventListener("drop", drop);
      window.removeEventListener("yadam:add", open);
    };
  }, []);

  return <>
    <header className="bar">
      <Link href="/" className="pill bar-home">Yadam</Link>
      <nav className="pill bar-nav" aria-label="Asset types">
        {groups.map((group) => <Link key={group} href={browseUrl({ group })} aria-current={current === group ? "page" : undefined}>{group}</Link>)}
      </nav>
      <div className="bar-end">
        <Search key={pathname === "/browse" ? "browse" : "other"} />
        <button type="button" className="pill bar-add" onClick={() => setImporting({})}>Add</button>
      </div>
    </header>
    {children}
    {importing && <ImportDialog transfer={importing.transfer} onClose={() => setImporting(null)} />}
  </>;
}

function Search() {
  const params = useSearchParams();
  const router = useRouter();
  const browsing = usePathname() === "/browse";
  const input = useRef(null);
  const timer = useRef(null);
  const query = browsing ? params.get("q") ?? "" : "";

  useEffect(() => {
    // Back and forward change the URL without going through the field.
    if (document.activeElement !== input.current) input.current.value = query;
  }, [query]);
  useEffect(() => {
    function shortcut(event) {
      if (event.key === "/" && !event.target.closest("input, textarea, select, [contenteditable], dialog")) {
        event.preventDefault();
        input.current.focus();
      }
    }
    document.addEventListener("keydown", shortcut);
    return () => { document.removeEventListener("keydown", shortcut); clearTimeout(timer.current); };
  }, []);

  function search(value) {
    clearTimeout(timer.current);
    if (browsing) router.replace(browseUrl({ ...Object.fromEntries(params), q: value.trim() }), { scroll: false });
    else if (value.trim()) router.push(browseUrl({ q: value.trim() }));
  }

  return <form className="pill bar-search" role="search" onSubmit={(event) => { event.preventDefault(); search(input.current.value); }}>
    <input ref={input} type="search" defaultValue={query} placeholder="Search" aria-label="Search the library" aria-keyshortcuts="/"
      onChange={(event) => {
        const { value } = event.target;
        clearTimeout(timer.current);
        // Leaving a page needs Enter. Results update while typing.
        if (browsing) timer.current = setTimeout(() => search(value), 160);
      }} />
  </form>;
}

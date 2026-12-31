"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { browseUrl, filesUrl } from "./api";
import { areaFilter, areaNames, areaOf } from "./areas";
import { ImportDialog } from "./import-dialog";
import { ModelDrawing } from "./model-drawing";
import { SoundMeasuring } from "./sound-measuring";
import { TrashNotice } from "./trash-list";
import { useWorkspace } from "./workspace-state";

export function Shell({ children }: { children: ReactNode }) {
  const { overview } = useWorkspace();
  const pathname = usePathname();
  const params = useSearchParams();
  const [importing, setImporting] = useState<{ transfer?: DataTransfer } | null>(null);
  const current = pathname.startsWith("/fonts/") ? "Fonts" : pathname.startsWith("/presets/") ? "Looks" : pathname.startsWith("/sounds/") ? "Media" : pathname === "/files" ? "Files" : params.get("area") ?? areaOf(params.get("group") ?? "");

  useEffect(() => {
    // Files can be dropped anywhere. The import dialog has its own drop area once it is open.
    const hasFiles = (event: DragEvent) => event.dataTransfer?.types.includes("Files") && !document.querySelector("dialog[open]");
    const over = (event: DragEvent) => { if (hasFiles(event)) event.preventDefault(); };
    const drop = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setImporting({ transfer: event.dataTransfer ?? undefined });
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
        {areaNames.map((area) => <Link key={area} href={browseUrl(areaFilter(area))} aria-current={current === area ? "page" : undefined}>{area}</Link>)}
      </nav>
      <div className="bar-end">
        {overview.files > 0 && <Link href="/files" className="pill bar-files" aria-current={current === "Files" ? "page" : undefined}>Files</Link>}
        <Search key={["/browse", "/files"].includes(pathname) ? pathname : "other"} />
        <button type="button" className="pill bar-add" onClick={() => setImporting({})}>Add</button>
      </div>
    </header>
    {children}
    <TrashNotice />
    <SoundMeasuring />
    <ModelDrawing />
    {importing && <ImportDialog transfer={importing.transfer} onClose={() => setImporting(null)} />}
  </>;
}

function Search() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const browsing = ["/browse", "/files"].includes(pathname);
  const input = useRef<HTMLInputElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const query = browsing ? params.get("q") ?? "" : "";

  useEffect(() => {
    // Back and forward change the URL without going through the field.
    if (document.activeElement !== input.current) input.current!.value = query;
  }, [query]);
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if (event.key === "/" && !(event.target instanceof Element && event.target.closest("input, textarea, select, [contenteditable], dialog"))) {
        event.preventDefault();
        input.current!.focus();
      }
    }
    document.addEventListener("keydown", shortcut);
    return () => { document.removeEventListener("keydown", shortcut); clearTimeout(timer.current); };
  }, []);

  function search(value: string) {
    clearTimeout(timer.current);
    if (browsing) router.replace((pathname === "/files" ? filesUrl : browseUrl)({ ...Object.fromEntries(params), q: value.trim() }), { scroll: false });
    else if (value.trim()) router.push(browseUrl({ q: value.trim() }));
  }

  return <form className="pill bar-search" role="search" onSubmit={(event) => { event.preventDefault(); search(input.current!.value); }}>
    <input ref={input} type="search" defaultValue={query} placeholder="Search" aria-label="Search the library" aria-keyshortcuts="/"
      onChange={(event) => {
        const { value } = event.target;
        clearTimeout(timer.current);
        // Leaving a page needs Enter. Results update while typing.
        if (browsing) timer.current = setTimeout(() => search(value), 160);
      }} />
  </form>;
}

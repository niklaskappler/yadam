"use client";

import { type ReactNode, useEffect, useId, useRef } from "react";

export function Dialog({ title, onClose, className = "", children }: { title: string; onClose: () => void; className?: string; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useId();
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    // A closed dialog cannot take the focus, so autoFocus comes too early.
    element.querySelector<HTMLElement>("[data-focus]")?.focus();
    return () => element.close();
  }, []);
  return <dialog ref={dialog} className={className} aria-labelledby={heading}
    onCancel={(event) => { if (event.target === dialog.current) { event.preventDefault(); onClose(); } }}
    onClick={(event) => { if (event.target === dialog.current) onClose(); }}>
    <div className="dialog-body">
      <header className="dialog-header"><h2 id={heading}>{title}</h2>
        <button type="button" className="button" onClick={onClose}>Close</button></header>
      {children}
    </div>
  </dialog>;
}

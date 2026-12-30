"use client";

import { useEffect, useState } from "react";
import { countLabel, messageOf, post, request } from "./api";
import { Dialog } from "./dialog";
import { categories, facetTitles } from "./sound-labels";
import type { Browse, Sound } from "./types";

type Entries = Record<typeof categories[number], string[]>;
const nothing: Entries = { genre: [], mood: [], instrument: [], theme: [] };

function useKnown() {
  const [known, setKnown] = useState(nothing);
  useEffect(() => {
    let active = true;
    request<Browse>("assets?group=Audio").then(({ sounds }) => {
      if (active) setKnown({ genre: Object.keys(sounds.genre), mood: Object.keys(sounds.mood), instrument: Object.keys(sounds.instrument), theme: Object.keys(sounds.theme) });
    }).catch(() => { /* new entries can still be typed */ });
    return () => { active = false; };
  }, []);
  return known;
}

/** Change one sound, or add categories to many. */
export function SoundDialog({ id, sound, refs = [], onClose, onDone }: { id?: string; sound?: Sound; refs?: string[]; onClose: () => void; onDone: () => void }) {
  const known = useKnown();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  return <Dialog title={sound ? "Edit details" : `Categorize ${countLabel("Files", refs.length)}`} onClose={onClose}>
    <form className="form" onSubmit={async (event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const chosen = Object.fromEntries(categories.map((name) => [name, [...form.getAll(name), ...String(form.get("new-" + name)).split(",")]]));
      setBusy(true);
      try {
        if (id) {
          // What was measured is not sent back, so that it stays marked as measured.
          const values = Object.fromEntries((["bpm", "key"] as const).filter((name) => String(form.get(name)) !== String(sound?.[name] ?? "")).map((name) => [name, form.get(name)]));
          await request("sounds/" + id, post({ ...chosen, ...values }));
        } else await request("selection/change", post({ items: refs, sound: chosen }));
        onDone();
      } catch (error) { setMessage(messageOf(error)); setBusy(false); }
    }}>
      {!sound && <p className="hint">What you choose is added. The sounds keep what they already have.</p>}
      {sound && <div className="form-pair"><label>Tempo in BPM<input name="bpm" inputMode="decimal" defaultValue={sound.bpm ?? ""} /></label>
        <label>Key<input name="key" defaultValue={sound.key} placeholder="A minor" /></label></div>}
      {categories.map((name) => {
        const own = sound?.[name] ?? [];
        return <fieldset key={name}><legend>{facetTitles[name]}</legend>
          <div className="choices">{[...new Set([...own, ...known[name]])].map((value) => <label key={value}>
            <input type="checkbox" name={name} value={value} defaultChecked={own.includes(value)} /><span>{value}</span></label>)}</div>
          <input name={"new-" + name} aria-label={`More for ${facetTitles[name]}`} placeholder="Add others, separated by commas" autoComplete="off" /></fieldset>;
      })}
      <div className="form-end"><p role="status">{message}</p><button className="button solid" disabled={busy}>Save</button></div>
    </form>
  </Dialog>;
}

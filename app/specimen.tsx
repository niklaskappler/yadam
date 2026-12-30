"use client";

import Link from "next/link";
import { type CSSProperties, type ReactNode, type RefObject, useEffect, useRef, useState } from "react";
import { SelectButton } from "./collections";
import { PhotoCredit } from "./photo-credit";
import { RightsLabel } from "./rights";
import type { FontFamily, FontItem, FontVariant } from "./types";
import { type Background, type Specimen, useWorkspace } from "./workspace-state";

const pangram = "The quick brown fox jumps over the lazy dog.";
const samples: Partial<Record<string, string>> = { Pangram: pangram, Alphabet: "ABCDEFGHIJKLMNOPQRSTUVWXYZ\nabcdefghijklmnopqrstuvwxyz",
  Numbers: "0123456789 !? & @ # % / ( ) + - = € $",
  Paragraph: "Typography is the craft of endowing human language with a durable visual form. Good letters disappear into the words they carry, and the words into what they mean." };
const backgrounds = { white: "White", black: "Black", photo: "Photo" };

export const leadingOf = (specimen: Specimen) => Math.min(220, Math.max(75, Number(specimen.leading) || 105));
export const trackingOf = (specimen: Specimen) => Math.min(200, Math.max(-100, Number(specimen.tracking) || 0));

export const cleanFamily = (name: string) => name.replace(/\s+(?:unlicensed\s+trial|trial|demo)$/i, "") || name;

export function useFont(item: Pick<FontVariant, "id" | "preview">) {
  const [failed, setFailed] = useState(false);
  const family = "asset-" + item.id;
  const available = item.preview === "font";
  useEffect(() => {
    if (!available) return;
    let active = true;
    const face = new FontFace(family, `url(/api/preview/${item.id})`);
    document.fonts.add(face);
    face.load().then(() => { if (active) setFailed(false); }, () => { if (active) setFailed(true); });
    return () => { active = false; document.fonts.delete(face); };
  }, [family, available, item.id]);
  return available && !failed ? `"${family}", sans-serif` : null;
}

export function SampleEditor({ text, style, label, onChange, inputRef }: {
  text: string;
  style?: CSSProperties;
  label: string;
  onChange: (text: string) => void;
  inputRef?: RefObject<HTMLTextAreaElement | null>;
}) {
  return <div className="specimen-editor" style={style}>
    <span aria-hidden="true">{(text || "Type something") + " "}</span>
    <textarea ref={inputRef} rows={1} value={text} placeholder="Type something" aria-label={label}
      maxLength={500} spellCheck={false} onChange={(event) => onChange(event.target.value)} />
  </div>;
}

function Stage({ specimen, background, fontFamily, name, text, fit, onEdit, children }: {
  specimen: Specimen;
  background: Background;
  fontFamily: string | null;
  name: string;
  text: string;
  fit: boolean;
  onEdit: (text: string) => void;
  children?: ReactNode;
}) {
  const editor = useRef<HTMLTextAreaElement>(null);
  const image = background.mode === "photo" && background.image;
  return <div className={`stage stage-${background.mode}`} onClick={(event) => { if (event.target === event.currentTarget) editor.current?.focus(); }}
    style={{
      "--size": `${specimen.size}px`, "--leading": leadingOf(specimen) / 100, "--tracking": `${trackingOf(specimen) / 1000}em`,
      "--fit": fit ? Math.max(4, Array.from(text).length * .62) : 1,
      ...(image && { "--image": `url("${image}")` }),
    }}>
    {fontFamily ? <SampleEditor text={text} inputRef={editor} label={`Edit ${name} sample`} onChange={onEdit} style={{ fontFamily }} /> :
      <p>No browser preview for this font format</p>}
    {children}
    {background.mode === "photo" && background.photo && <span className="photo-credit"><PhotoCredit photo={background.photo} /></span>}
  </div>;
}

function BackgroundButton({ name, background, onCycle }: { name: string; background: Background; onCycle: () => void }) {
  return <button type="button" className="background-button" onClick={onCycle} aria-busy={background.pending}
    aria-label={`Change background for ${name}. Current: ${backgrounds[background.mode]}`} title="Change background">
    <span className={`swatch swatch-${background.mode}`} aria-hidden="true" />
  </button>;
}

export function FontCard({ item }: { item: FontItem }) {
  const { backgroundFor, cycleBackground, specimenFor, updateFamilySpecimen } = useWorkspace();
  const key = item.family.key;
  const name = cleanFamily(item.family.name);
  const specimen = specimenFor(key);
  const background = backgroundFor(key);
  const count = item.family.variants.length;
  return <li className="font-card">
    <Stage specimen={specimen} background={background} fontFamily={useFont(item)} name={name} text={specimen.text ?? name}
      fit={specimen.text === null} onEdit={(text) => updateFamilySpecimen(key, { text })} />
    <div className="font-card-foot">
      <BackgroundButton name={name} background={background} onCycle={() => cycleBackground(key)} />
      <p><strong>{name}</strong><span>{[item.credit && `by ${item.credit}`, `${count} ${count === 1 ? "style" : "styles"}`].filter(Boolean).join(", ")}</span></p>
      <div className="button-row"><SelectButton item={item} name={name} />
        <Link className="button solid" href={"/fonts/" + encodeURIComponent(key)} aria-label={`Explore ${name}`}>Explore</Link></div>
    </div>
  </li>;
}

export function FontLine({ item }: { item: FontItem }) {
  const { specimenFor } = useWorkspace();
  const name = cleanFamily(item.family.name);
  const specimen = specimenFor(item.family.key);
  const fontFamily = useFont(item);
  return <li className="font-line">
    <Link href={"/fonts/" + encodeURIComponent(item.family.key)}>
      <span className="font-line-sample" style={{ fontFamily: fontFamily ?? undefined, letterSpacing: `${trackingOf(specimen) / 1000}em` }}>{specimen.text || name}</span>
      <span className="font-line-name">{name}<RightsLabel usage={item.usage} expires={item.expires} /></span>
    </Link>
    <SelectButton item={item} name={name} />
  </li>;
}

export function SpecimenBar({ view, setView }: { view: string; setView: (view: string) => void }) {
  const { specimen, updateSpecimen } = useWorkspace();
  return <div className="specimen-bar">
    <input type="text" maxLength={500} value={specimen.text ?? ""} placeholder="Type to preview all fonts" aria-label="Preview text"
      onChange={(event) => updateSpecimen({ text: event.target.value || null })} />
    {view !== "list" && <label>Size<input type="range" min="24" max="220" value={specimen.size} aria-valuetext={`${specimen.size} pixels`}
      onChange={(event) => updateSpecimen({ size: Number(event.target.value) })} /><output>{specimen.size}</output></label>}
    <div className="segments" role="group" aria-label="View">
      <button type="button" aria-pressed={view !== "list"} onClick={() => setView("")}>Large</button>
      <button type="button" aria-pressed={view === "list"} onClick={() => setView("list")}>List</button>
    </div>
  </div>;
}

export function FontHero({ item, family, onStyle }: { item: FontVariant; family: FontFamily; onStyle: (id: string) => void }) {
  const { backgroundFor, cycleBackground, chooseImage, specimenFor, updateFamilySpecimen } = useWorkspace();
  const image = useRef<HTMLInputElement>(null);
  const name = cleanFamily(family.name);
  const specimen = specimenFor(family.key);
  const background = backgroundFor(family.key);
  const update = (values: Partial<Specimen>) => updateFamilySpecimen(family.key, values);
  const sample = Object.keys(samples).find((key) => samples[key] === specimen.text) ?? (specimen.text === null ? "" : "custom");
  return <section className="font-hero" aria-label="Specimen">
    <Stage specimen={specimen} background={background} fontFamily={useFont(item)} name={name} text={specimen.text ?? name}
      fit={specimen.text === null} onEdit={(text) => update({ text })}>
      <div className="dock">
        <select aria-label="Style" value={item.id} onChange={(event) => onStyle(event.target.value)}>
          {family.variants.map((variant) => <option key={variant.id} value={variant.id}>{variant.fontStyle} ({variant.ext.toUpperCase()})</option>)}
        </select>
        <select aria-label="Sample text" value={sample} onChange={(event) => update({ text: samples[event.target.value] ?? null })}>
          <option value="">Name</option>
          {Object.keys(samples).map((key) => <option key={key}>{key}</option>)}
          <option value="custom" disabled>Your text</option>
        </select>
        <label>Size<input type="range" min="14" max="260" value={specimen.size} onChange={(event) => update({ size: Number(event.target.value) })} />
          <output>{specimen.size}</output></label>
        <label>Line<input type="number" min="75" max="220" value={specimen.leading} onChange={(event) => update({ leading: event.target.value })}
          onBlur={() => update({ leading: leadingOf(specimen) })} /></label>
        <label>Tracking<input type="number" min="-100" max="200" value={specimen.tracking} onChange={(event) => update({ tracking: event.target.value })}
          onBlur={() => update({ tracking: trackingOf(specimen) })} /></label>
        <BackgroundButton name={name} background={background} onCycle={() => cycleBackground(family.key)} />
        <button type="button" onClick={() => image.current!.click()}>Own image</button>
        <input ref={image} type="file" accept="image/*" hidden onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (file) chooseImage(family.key, file);
        }} />
      </div>
    </Stage>
    {background.error && <p role="status">{background.error}</p>}
  </section>;
}

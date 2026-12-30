"use client";

import { useEffect, useState } from "react";
import { countLabel, request, sizeLabel } from "./api";
import { FavoriteButton, SelectButton, SelectionBar } from "./collections";
import { SourceFacts } from "./rights";
import { cleanFamily, FontHero, SampleEditor, useFont } from "./specimen";
import { TagEditor } from "./asset-dialog";
import type { AssetDetail, FamilyDetail, FontFamily, FontVariant } from "./types";
import { useWorkspace } from "./workspace-state";

const glyphs = Array.from("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789ÄÖÜäöüßÆØÅæøåÉéÑñÇç&@!?.,:;“”‘’()[]{}/*#%+−=€$£¥§©®™→");

function StyleLine({ variant, text, active, onEdit, onOpen }: {
  variant: FontVariant;
  text: string;
  active: boolean;
  onEdit: (text: string) => void;
  onOpen: () => void;
}) {
  const fontFamily = useFont(variant);
  return <li className="style-line">
    <button type="button" aria-current={active || undefined} onClick={onOpen}>{variant.fontStyle}<small>{variant.ext.toUpperCase()}</small></button>
    {fontFamily ? <SampleEditor text={text} label={`Edit ${variant.fontStyle} sample`} onChange={onEdit} style={{ fontFamily }} /> : <p>No browser preview</p>}
  </li>;
}

function Glyphs({ item }: { item: FontVariant }) {
  const fontFamily = useFont(item);
  const [glyph, setGlyph] = useState("a");
  if (!fontFamily) return null;
  return <section className="split"><h2>Characters</h2><div className="glyphs" style={{ fontFamily }}>
    <p className="glyph-large" aria-hidden="true">{glyph}</p>
    <ul>{glyphs.map((char) => <li key={char}><button type="button" aria-pressed={glyph === char} onClick={() => setGlyph(char)}
      onPointerEnter={() => setGlyph(char)}>{char}</button></li>)}</ul>
  </div></section>;
}

export function FamilyPage({ familyKey, initialStyle }: { familyKey: string; initialStyle: string }) {
  const { specimenFor, updateFamilySpecimen, revision, refresh } = useWorkspace();
  const [family, setFamily] = useState<FontFamily | null>(null);
  const [style, setStyle] = useState(initialStyle);
  const [detail, setDetail] = useState<AssetDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    request<FamilyDetail>("fonts/" + encodeURIComponent(familyKey)).then((result) => {
      if (!active) return;
      setFamily(result.family);
      setStyle((current) => result.family.variants.some(({ id }) => id === current) ? current : result.id);
    }).catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [familyKey]);

  useEffect(() => {
    if (!style || !family) return;
    let active = true;
    request<AssetDetail>("assets/" + style).then((result) => { if (active) setDetail(result); })
      .catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [style, family, revision]);

  if (error) return <main className="page"><p role="status">{error}</p></main>;
  const variant = family?.variants.find(({ id }) => id === style);
  if (!family || !variant) return <main className="page"><p role="status">Loading…</p></main>;
  const name = cleanFamily(family.name);
  const text = specimenFor(family.key).text ?? name;
  const onEdit = (value: string) => updateFamilySpecimen(family.key, { text: value });

  return <main className="page font-page">
    <FontHero item={variant} family={family} onStyle={setStyle} />
    <header className="title-row">
      <h1>{name}</h1>
      <div className="button-row">
        <SelectButton item={{ family }} name={name} />
        <FavoriteButton item={{ family }} name={name} />
        <a className="button solid" href={"/api/download/" + style}>Download {variant.fontStyle}</a>
        {detail?.source.original && <a className="button" href={"/api/download/" + detail.source.original.id}>Original archive</a>}
      </div>
    </header>
    <section className="split"><h2>{countLabel("Files", family.variants.length).replace("file", "style")}</h2>
      <ul className="style-lines">{family.variants.map((entry) => <StyleLine key={entry.id} variant={entry} text={text} active={entry.id === style}
        onEdit={onEdit} onOpen={() => { setStyle(entry.id); window.scrollTo({ top: 0, behavior: "smooth" }); }} />)}</ul>
    </section>
    <Glyphs key={style} item={variant} />
    {detail && <section className="split"><h2>Source and rights</h2><div>
      <SourceFacts source={detail.source} path={detail.archivePath} collections={detail.collections} onSaved={refresh} />
      <TagEditor key={detail.id} item={detail} onSaved={refresh} />
    </div></section>}
    {detail && <section className="split"><h2>File</h2><dl className="facts">
      {Object.entries({ Name: detail.name, Format: detail.ext.toUpperCase(), Size: sizeLabel(detail.size), ...detail.fontDetails })
        .map(([label, value]) => value && <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl></section>}
    <SelectionBar />
  </main>;
}

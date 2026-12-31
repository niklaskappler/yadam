"use client";

import Link from "next/link";
import { browseUrl, countLabel } from "./api";
import { sourceLabel } from "./areas";
import { SelectButton } from "./collections";
import { RightsLabel } from "./rights";
import type { ModelsItem, ProjectItem } from "./types";

export function ProjectCard({ item }: { item: ProjectItem }) {
  const { id, files, pages, cover } = item.project;
  const url = browseUrl({ project: id });
  return <li className="project-card">
    <Link className="project-cover" href={url} aria-label={`Open ${item.name}`}>
      {cover ? <img src={"/api/thumbnail/" + cover} alt="" loading="lazy" decoding="async" /> : <span>{sourceLabel(item.name)}</span>}
    </Link>
    <div className="project-foot">
      <p><Link href={url}>{sourceLabel(item.name)}</Link><span>{pages > 0 && `${countLabel("Pages", pages)}, `}{countLabel("Files", files)}</span></p>
      <RightsLabel usage={item.usage} expires={item.expires} />
      <SelectButton item={item} name={item.name} />
    </div>
  </li>;
}

export function ModelsCard({ item }: { item: ModelsItem }) {
  const { id, count, covers } = item.models;
  // Textures that came with the models are one click away, under Type.
  const url = browseUrl({ source: id, group: "3D" });
  return <li className="project-card">
    <Link className="project-cover models-cover" href={url} aria-label={`Open ${item.name}`} data-count={covers.length}>
      {covers.length ? covers.map((cover) => <img key={cover} src={"/api/thumbnail/" + cover} alt="" loading="lazy" decoding="async" />) : <span>{sourceLabel(item.name)}</span>}
    </Link>
    <div className="project-foot">
      <p><Link href={url}>{sourceLabel(item.name)}</Link><span>{countLabel("3D", count)}</span></p>
      <RightsLabel usage={item.usage} expires={item.expires} />
      <SelectButton item={item} name={item.name} />
    </div>
  </li>;
}

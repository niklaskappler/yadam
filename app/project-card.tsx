"use client";

import Link from "next/link";
import { browseUrl, countLabel } from "./api";
import { SelectButton } from "./collections";
import { RightsLabel } from "./rights";
import type { ProjectItem } from "./types";

export function ProjectCard({ item }: { item: ProjectItem }) {
  const { id, files, pages, cover } = item.project;
  const url = browseUrl({ project: id });
  return <li className="project-card">
    <Link className="project-cover" href={url} aria-label={`Open ${item.name}`}>
      {cover ? <img src={"/api/thumbnail/" + cover} alt="" loading="lazy" decoding="async" /> : <span>{item.name}</span>}
    </Link>
    <div className="project-foot">
      <p><Link href={url}>{item.name}</Link><span>{pages > 0 && `${countLabel("Pages", pages)}, `}{countLabel("Files", files)}</span></p>
      <RightsLabel usage={item.usage} expires={item.expires} />
      <SelectButton item={item} name={item.name} />
    </div>
  </li>;
}

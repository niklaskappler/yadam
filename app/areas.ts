import type { Area, Group, Overview } from "./types.ts";

/** One kind of asset inside an area: a whole type, or the files of one app. */
export interface Part {
  label: string;
  group: Group;
  app?: string;
}

const kind = (group: Group, names: string[]): Part[] => names.map((name) => ({ label: name, group, app: name }));

// People look for things by what they want to do with them. server/formats.py knows the same areas.
export const areas: Record<Area, Part[]> = {
  Fonts: [{ label: "Fonts", group: "Fonts" }],
  Looks: kind("Presets", ["Presets", "LUTs"]),
  Graphics: [{ label: "Images", group: "Images" }, { label: "Vectors", group: "Vectors" }, { label: "3D", group: "3D" },
    ...kind("Add-ons", ["Brushes", "Patterns", "Gradients", "Swatches", "Shapes", "Styles", "Actions"])],
  Templates: [...kind("Design", ["Photoshop", "Illustrator", "InDesign", "Figma", "XD", "Sketch", "PowerPoint", "Keynote", "Procreate"]),
    { label: "Websites", group: "Templates" }, ...kind("Adobe", ["After Effects", "Premiere", "Animate", "Audition", "Captivate", "Other projects"])],
  Media: [{ label: "Video", group: "Video" }, { label: "Audio", group: "Audio" }],
};
export const areaNames = Object.keys(areas) as Area[];

export const groupsOf = (area: Area) => [...new Set(areas[area].map(({ group }) => group))];
export const areaOf = (group?: string) => areaNames.find((area) => areas[area].some((part) => part.group === group));

/** How types are called where their folder name says too little. */
export const groupLabel = (group: string) => ({ Templates: "Websites", Adobe: "Video and other projects" })[group] ?? group;

/** Where an area leads. An area with a single type needs no filter of its own. */
export function areaFilter(area: Area): { area?: string; group?: string } {
  const groups = groupsOf(area);
  return groups.length === 1 ? { group: groups[0] } : { area };
}

/** The kinds that the library has, with their number. */
export function partsOf(area: Area, { groups, apps }: Pick<Overview, "groups" | "apps">) {
  return areas[area].map((part) => ({ ...part, count: (part.app ? apps[part.app] : groups[part.group]) ?? 0 })).filter(({ count }) => count > 0);
}

export const countOf = (area: Area, { groups }: Pick<Overview, "groups">) => groupsOf(area).reduce((sum, group) => sum + (groups[group] ?? 0), 0);

/** Downloads often carry shop numbers and the name of a channel. Only the display is tidied up, the name itself stays. */
export function sourceLabel(name: string) {
  if (/[\s/]/.test(name)) return name;
  let label = name.replaceAll("_", " ");
  // Dots stand for spaces if there are many. Otherwise they belong to a version.
  if (label === name && name.split(".").length > 3) label = name.replaceAll(".", " ");
  label = label.replace(/\s+(telegram\s+)?@\S+$/i, "").replace(/^\d{5,}\s+/, "").replace(/[\s-]+\d{8}$/, "").replace(/\s+/g, " ").trim();
  return label || name;
}

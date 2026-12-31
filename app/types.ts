// What the archive service answers. tests/contract.test.ts compares these types with real responses.

export type MainGroup = "Fonts" | "Presets" | "Images" | "Vectors" | "Design" | "3D" | "Video" | "Audio" | "Add-ons" | "Templates" | "Adobe";
/** What the types are for. The menu shows these. */
export type Area = "Fonts" | "Looks" | "Graphics" | "Templates" | "Media";
export type Group = MainGroup | "Documents" | "Links" | "Archives" | "Other";
export type Preview = "" | "image" | "video" | "model" | "audio" | "font" | "pdf";
export type Usage = "" | "commercial" | "personal" | "trial" | "blocked";
export type Counts = Partial<Record<Group, number>>;

export type Color = "red" | "orange" | "yellow" | "green" | "teal" | "blue" | "purple" | "pink" | "brown" | "black" | "gray" | "white";

/** Empty until someone reviews the source. */
export interface Rights {
  usage?: Usage;
  license?: string;
  holder?: string;
  url?: string;
  /** An ISO date, or empty. */
  expires?: string;
}

/** A license found in a bundled document. It is a suggestion, never a decision. */
export interface Detected {
  license?: string;
  file?: string;
  id?: string;
}

export interface SourceLink {
  id: string;
  name: string;
  /** A single loose file, which is not a source of its own in the interface. */
  single: boolean;
}

/** What it takes to read and preview a preset. */
export interface PresetFile {
  id: string;
  name: string;
  ext: string;
  size: number;
  locked?: true;
  /** For .lrtemplate files: whether it holds a look, not export settings or the like. */
  develop?: boolean;
}

interface FileBase extends PresetFile {
  group: Group;
  /** The archive the file is in. */
  pack: string;
  preview: Preview;
  /** Whether the name suggests a license, readme or receipt. */
  rights: boolean;
  /** For design files with a picture of more than one page. */
  pages?: number;
  /** An Illustrator file that is also a PDF. */
  pdf?: true;
  presetGroup?: string;
  fontFamily?: string;
  fontStyle?: string;
  tags: string[];
  folder: string;
}

export interface FontVariant {
  id: string;
  name: string;
  fontStyle: string;
  pack: string;
  ext: string;
  preview: Preview;
}

export interface FontFamily {
  key: string;
  name: string;
  variants: FontVariant[];
}

export interface PresetSet {
  id: string;
  name: string;
  count: number;
  chapters: { path: string; count: number }[];
  covers: PresetFile[];
}

interface Listed {
  source: SourceLink;
  usage: Usage;
  expires: string;
}

/** What Yadam knows about a sound. The last word have people, then the file, then its name, then measurements. */
export interface Sound {
  title: string;
  artist: string;
  album: string;
  year: string;
  genre: string[];
  mood: string[];
  instrument: string[];
  theme: string[];
  bpm: number | null;
  /** Such as "A minor". */
  key: string;
  /** Which values are only measured, and may be wrong. */
  measured: ("bpm" | "key")[];
  /** In seconds. This and the next two are missing until a browser has measured the sound. */
  duration: number | null;
  /** In LUFS. */
  loudness: number | null;
  /** 240 values from 0 to 255, as Base64. */
  peaks: string;
  /** Whether there is a cover, at /api/thumbnail/<id>. */
  art: boolean;
}

/** Measured when a browser draws a 3D model. */
export interface ModelFacts {
  triangles: number;
  vertices: number;
  materials: number;
  animations: number;
  size: [width: number, height: number, depth: number];
}

export interface ModelPart {
  path: string;
  id: string;
  preview: string;
}

/** A 3D model with the files it may refer to, such as textures. */
export interface ModelSource {
  id: string;
  ext: string;
  path: string;
  size: number;
  parts: ModelPart[];
}

export type SoundFacet = "genre" | "mood" | "instrument" | "theme" | "tempo" | "key" | "length";

export interface FileItem extends FileBase, Listed {
  /** For audio files. */
  sound?: Sound;
  /** For 3D models: whether there is a picture at /api/thumbnail/<id>. */
  drawn?: boolean;
  /** How many versions this file stands for, if there are more. */
  versions?: number;
  credit?: string;
  fontKey?: string;
  family?: undefined;
  set?: undefined;
  project?: undefined;
  models?: undefined;
}

export interface FontItem extends Omit<FileItem, "family"> {
  family: FontFamily;
}

/** All presets of one source, shown as one entry. */
export interface PackItem extends Listed {
  id: string;
  name: string;
  group: "Presets";
  ext: "";
  folder: "";
  set: PresetSet;
  models?: undefined;
  family?: undefined;
  project?: undefined;
}

/** All 3D models of one archive, shown as one entry. */
export interface ModelsItem extends Listed {
  id: string;
  name: string;
  group: "3D";
  ext: "";
  folder: "";
  models: ModelPack;
  family?: undefined;
  set?: undefined;
  project?: undefined;
}

export interface ModelPack {
  /** The ID of the source. */
  id: string;
  count: number;
  /** The IDs of up to four pictures. */
  covers: string[];
}

/** All pages, styles and images of a website template, shown as one entry. */
export interface ProjectItem extends Listed {
  id: string;
  name: string;
  group: "Templates";
  ext: "";
  folder: "";
  project: Project;
  models?: undefined;
  family?: undefined;
  set?: undefined;
}

export interface Project {
  /** The ID of its start page. */
  id: string;
  files: number;
  pages: number;
  /** The ID of a picture that shows the template, or empty. */
  cover: string;
}

export type Item = FileItem | FontItem | PackItem | ProjectItem | ModelsItem;

export interface Browse {
  items: Item[];
  /** Entries in the list. A family or a pack counts as one. */
  matches: number;
  /** Assets, with every preset of a pack counted. */
  found: number;
  sets: number;
  page: number;
  pages: number;
  groups: Counts;
  sources: { id: string; name: string; count: number }[];
  folders: { path: string; count: number }[];
  tags: Record<string, number>;
  /** Design files by the app that made them. */
  apps: Record<string, number>;
  colors: Partial<Record<Color, number>>;
  sounds: Record<SoundFacet, Record<string, number>>;
  /** How many pictures, clips and sounds only came along with something else. They are hidden unless asked for. */
  extras: number;
  /** The template whose files are listed. */
  project: { id: string; name: string; source: SourceLink } | null;
  /** The picture that the results are similar to. */
  similar: { id: string; name: string } | null;
  cameras: Record<string, number>;
  years: Record<string, number>;
  usages: Partial<Record<Exclude<Usage, ""> | "none", number>>;
  collection: (Collection & { restrictions: Restrictions }) | null;
}

/** Why files of a collection are not free for commercial work, with the number of files for each reason. */
export type Restrictions = Partial<Record<Exclude<Usage, "" | "commercial"> | "none" | "expired", number>>;

/** What people may do with something on disk. */
interface OnDisk {
  /** From the top of the library, such as "Fonts/raw/Inter.zip". */
  path: string;
  name: string;
  movable: boolean;
  removable: boolean;
}

export interface ListedFile extends FileItem, OnDisk {
  /** An ISO date. */
  added: string;
  /** An archive that Yadam has unpacked. */
  archive: boolean;
}

export interface FolderEntry extends OnDisk {
  /** Files in this folder and below, and their size in bytes. */
  count: number;
  size: number;
  /** Whether there are folders inside. */
  nested: boolean;
  /** Whether people can put something into it. */
  writable: boolean;
  /** Some files to show as a preview. */
  samples: ListedFile[];
}

/** One folder of the library on disk. The top holds one folder for each type. */
export interface Folder {
  path: string;
  /** Originals are in "raw", the contents of archives in "unpacked". */
  area: "raw" | "unpacked" | "";
  writable: boolean;
  folders: FolderEntry[];
  items: ListedFile[];
  files: number;
  size: number;
  groups: Counts;
  page: number;
  pages: number;
}

/** Where files are after they were moved or copied, and what had to stay. */
export interface Transferred {
  paths: string[];
  kept: Kept[];
}

export interface PathAnswer {
  path: string;
}

export interface Removed extends Trashed {
  /** Additional copies that were deleted, because the same file is still somewhere else. */
  copies: number;
}

export interface Collection {
  id: string;
  name: string;
  description: string;
  count: number;
}

export interface SourceSummary {
  id: string;
  name: string;
  added: string;
  groups: Counts;
  rights: Rights;
  detected: Detected;
}

export interface SavedSearch {
  id: string;
  name: string;
  /** The filters of the address. */
  query: string;
}

export interface Overview {
  /** What was marked as a favorite, named as in a selection. */
  favorites: string[];
  searches: SavedSearch[];
  /** Sources whose license ended or ends within a month. */
  expiring: { id: string; name: string; expires: string }[];
  /** Entries in the trash. */
  trash: number;
  /** Every single file. In groups, the styles of a font family count as one. */
  files: number;
  groups: Counts;
  /** What only came along with fonts, presets and the like. It is not part of groups. */
  extras: Counts;
  /** Files by the app or the kind they are for. */
  apps: Record<string, number>;
  /** The newest sources that have something to show, with one of their files. */
  recent: { id: string; name: string; item: FileItem }[];
  tags: Record<string, number>;
  sources: SourceSummary[];
  collections: Collection[];
}

/** What a change to the selected assets would touch. */
export interface Selection {
  files: number;
  /** Tags of the files themselves, without those of their source. */
  tags: Record<string, number>;
  /** Rights belong to a source, so changing them reaches all of its files. */
  sources: { id: string; name: string; rights: Rights }[];
}

export interface Kept {
  path: string;
  reason: string;
}

export interface Trashed {
  items: string[];
  kept: Kept[];
}

export interface Restored {
  restored: number;
}

export interface IntegrityReport {
  running: boolean;
  done: number;
  total: number;
  /** Stored originals, and how many of them were checked so far. */
  originals: number;
  checked: number;
  /** An ISO date, or empty. */
  last: string;
  problems: { id: string; name: string; path: string; problem: "missing" | "changed" }[];
}

/** Moving files from the folders of earlier versions to the current ones. */
export interface LayoutReport {
  running: boolean;
  done: number;
  total: number;
  /** Why some could not be moved. */
  kept: string[];
  /** Archives and loose files that are still in the old folders. */
  left: number;
}

/** How many files belong together after a change. */
export interface VersionCount {
  versions: number;
}

export interface Version {
  id: string;
  name: string;
  ext: string;
  group: Group;
  size: number;
  preview: Preview;
  locked?: true;
  pdf?: true;
  pages?: number;
  /** An ISO date. */
  added: string;
}

export interface TrashItem {
  id: string;
  name: string;
  ext: string;
  group: Group;
  size: number;
  preview: Preview;
  /** An ISO date. */
  trashed: string;
  files: number;
  /** The name of the archive for a file that is only hidden, or empty. */
  archive: string;
  place: string;
}

export interface Emptied {
  deleted: number;
  /** Bytes. */
  freed: number;
  kept: Kept[];
}

export interface DocumentLink {
  id: string;
  name: string;
  locked?: true;
}

export interface Source extends SourceSummary {
  files: number;
  original: { id: string; name: string; size: number; path: string } | null;
  url: string;
  notes: string;
  tags: string[];
  usedIn: string[];
  warning: string;
  extracted: string[];
  bundled: DocumentLink[];
  documents: DocumentLink[];
}

export interface PhotoDetails {
  width?: number;
  height?: number;
  camera?: string;
  lens?: string;
  /** Local time of the camera, without a zone. */
  taken?: string;
  settings?: string;
  keywords?: string[];
}

export interface AssetDetail extends FileBase {
  /** Read from the file, for images. */
  photo?: PhotoDetails;
  /** For audio files. */
  sound?: Sound;
  /** For 3D models that browsers can show. Null until one was drawn. */
  model?: ModelFacts | null;
  path: string;
  inferred: string[];
  fontDetails?: Record<string, string>;
  source: Source;
  collections: { id: string; name: string }[];
  archivePath: string;
  /** An image or PDF with the same name, to show for a file without a preview. */
  companion: { id: string; preview: Preview } | null;
  /** The newest first. Empty if there is only one. */
  versions: Version[];
  /** The share of each main color, from 0 to 1. Empty until the picture was looked at. */
  colors: Partial<Record<Color, number>>;
}

export interface FamilyDetail {
  id: string;
  family: FontFamily;
}

/** Where an asset that is already in the library can be found. */
export interface Place {
  source: string;
  name: string;
  folder: string;
  file: string;
}

export interface Upload {
  id: string;
  added: boolean;
  match?: Place | null;
}

export interface Duplicate {
  path: string;
  match: Place;
}

export interface Inbox {
  path: string;
  running: boolean;
  added?: number;
  skipped?: number;
  errors?: string[];
  duplicates?: Duplicate[];
}

export interface DuplicateGroup {
  source: string;
  name: string;
  single: boolean;
  archive: string;
  archiveName: string;
  archiveFile: string;
  count: number;
  total: number;
  size: number;
  files: { id: string; path: string; match: string }[];
}

export interface Resolved {
  removed: number;
  kept: Kept[];
}

"use client";

import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { post, request } from "./api";
import { livePhoto, type Photo, photoFor, photos } from "./specimen-photos";
import type { Overview, Trashed } from "./types";

interface Specimen {
  /** Null shows the name of the family. */
  text: string | null;
  size: number;
  /** Numbers, or what is being typed into their fields. */
  leading: number | string;
  tracking: number | string;
}
type BackgroundMode = "photo" | "white" | "black";
interface Background {
  mode: BackgroundMode;
  photo: Photo | null;
  image: string;
  offlineSeen: string[];
  liveSeen: string[];
  error: string;
  pending?: boolean;
}
interface WorkspaceValue {
  overview: Overview & { ready: boolean; error?: string };
  revision: number;
  refresh: () => void;
  selected: Set<string>;
  toggleSelected: (ref: string) => void;
  /** Adds to the selection. */
  select: (refs: string[]) => void;
  clearSelected: () => void;
  moveToTrash: (refs: string[]) => Promise<Trashed>;
  /** Offers to undo what is in the trash now. */
  showTrashed: (result: Trashed) => void;
  /** What was moved to the trash last, until the notice is closed. */
  trashed: Trashed | null;
  closeTrashed: () => void;
  specimen: Specimen;
  specimenFor: (key: string) => Specimen;
  backgroundFor: (key: string) => Background;
  updateSpecimen: (values: Partial<Specimen>) => void;
  updateFamilySpecimen: (key: string, values: Partial<Specimen>) => void;
  chooseImage: (key: string, file: File) => Promise<void>;
  cycleBackground: (key: string) => Promise<void>;
}
export type { Background, Specimen };

const emptyOverview: WorkspaceValue["overview"] = { files: 0, trash: 0, favorites: [], searches: [], expiring: [], groups: {}, extras: {}, apps: {}, recent: [], tags: {}, sources: [], collections: [], ready: false };
const initialSpecimen: Specimen = { text: null, size: 96, leading: 105, tracking: -10 };
const nextBackground: Record<BackgroundMode, BackgroundMode> = { photo: "white", white: "black", black: "photo" };
const Workspace = createContext<WorkspaceValue | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [overview, setOverview] = useState(emptyOverview);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState(() => new Set<string>());
  const [trashed, setTrashed] = useState<Trashed | null>(null);
  const [specimen, setSpecimen] = useState(initialSpecimen);
  const [familyText, setFamilyText] = useState<Record<string, string | null>>({});
  const [backgrounds, setBackgrounds] = useState<Record<string, Background>>({});
  const [offset] = useState(() => Math.floor(Math.random() * photos.length));
  const imageRequests = useRef(new Map<string, symbol | string>());
  const localImages = useRef(new Map<string, string>());

  // Everything that lists assets depends on the revision, so one refresh updates the whole app.
  const refresh = useCallback(() => setRevision((value) => value + 1), []);
  useEffect(() => {
    let active = true;
    request<Overview>("overview").then((result) => { if (active) setOverview({ ...result, ready: true }); })
      .catch((error) => { if (active) setOverview((current) => ({ ...current, ready: true, error: error.message })); });
    return () => { active = false; };
  }, [revision]);

  function toggleSelected(ref: string) {
    setSelected((current) => {
      const next = new Set(current);
      if (!next.delete(ref)) next.add(ref);
      return next;
    });
  }

  function showTrashed(result: Trashed) {
    setTrashed(result);
    setSelected(new Set<string>());
    refresh();
  }

  async function moveToTrash(refs: string[]) {
    const result = await request<Trashed>("trash", post({ items: refs }));
    showTrashed(result);
    return result;
  }

  useEffect(() => {
    const urls = localImages.current;
    const pending = imageRequests.current;
    return () => {
      for (const url of urls.values()) URL.revokeObjectURL(url);
      urls.clear();
      pending.clear();
    };
  }, []);

  function initialBackground(key: string): Background {
    const photo = photoFor(key, offset);
    return { mode: "photo", photo, image: photo.image, offlineSeen: [photo.image], liveSeen: [], error: "" };
  }

  const backgroundFor = (key: string) => backgrounds[key] ?? initialBackground(key);

  function updateBackground(key: string, values: Partial<Background>) {
    setBackgrounds((current) => ({ ...current, [key]: { ...(current[key] ?? initialBackground(key)), ...values } }));
  }

  function replaceImage(key: string, image: string, photo: Photo | null) {
    const previous = localImages.current.get(key);
    if (previous) URL.revokeObjectURL(previous);
    if (image.startsWith("blob:")) localImages.current.set(key, image);
    else localImages.current.delete(key);
    updateBackground(key, { mode: "photo", image, photo, error: "" });
  }

  async function cycleBackground(key: string) {
    if (typeof imageRequests.current.get(key) === "symbol") return;
    const previous = backgroundFor(key);
    const mode = nextBackground[previous.mode];
    if (mode !== "photo" || !previous.photo) {
      imageRequests.current.delete(key);
      updateBackground(key, { mode });
      return;
    }

    const attempt = Symbol();
    imageRequests.current.set(key, attempt);
    updateBackground(key, { pending: true });
    const live = await livePhoto(previous.liveSeen);
    if (imageRequests.current.get(key) !== attempt) return;
    imageRequests.current.delete(key);
    if (live && !previous.liveSeen.includes(live.id)) {
      updateBackground(key, { mode, image: live.image, photo: live, pending: false,
        liveSeen: [...previous.liveSeen, live.id].slice(-256) });
      return;
    }
    const unseen = photos.filter((photo) => !previous.offlineSeen.includes(photo.image));
    const choices = unseen.length ? unseen : photos.filter((photo) => photo.image !== previous.image);
    const photo = choices[Math.floor(Math.random() * choices.length)];
    updateBackground(key, { mode, photo, image: photo.image, pending: false,
      offlineSeen: [...(unseen.length ? previous.offlineSeen : []), photo.image] });
  }

  async function chooseImage(key: string, file: File) {
    const url = URL.createObjectURL(file);
    imageRequests.current.set(key, url);
    updateBackground(key, { error: "", pending: false });
    try {
      const image = new Image();
      image.src = url;
      await image.decode();
      if (imageRequests.current.get(key) === url) {
        imageRequests.current.delete(key);
        replaceImage(key, url, null);
        return;
      }
    } catch {
      if (imageRequests.current.get(key) === url) {
        imageRequests.current.delete(key);
        updateBackground(key, { error: "This image could not be opened. Try a PNG, JPEG, or WebP." });
      }
    }
    URL.revokeObjectURL(url);
  }

  const specimenFor = (key: string): Specimen => ({ ...specimen, text: Object.hasOwn(familyText, key) ? familyText[key] : specimen.text });
  function updateSpecimen(values: Partial<Specimen>) {
    setSpecimen((current) => ({ ...current, ...values }));
    if (Object.hasOwn(values, "text")) setFamilyText({});
  }
  function updateFamilySpecimen(key: string, values: Partial<Specimen>) {
    const { text = null, ...format } = values;
    if (Object.hasOwn(values, "text")) setFamilyText((current) => ({ ...current, [key]: text }));
    if (Object.keys(format).length) updateSpecimen(format);
  }

  return <Workspace.Provider value={{ overview, revision, refresh, selected, toggleSelected, select: (refs) => setSelected((current) => new Set([...current, ...refs])),
    clearSelected: () => setSelected(new Set<string>()), moveToTrash, showTrashed, trashed, closeTrashed: () => setTrashed(null), specimen, specimenFor, backgroundFor,
    updateSpecimen, updateFamilySpecimen, chooseImage, cycleBackground }}>
    {children}
  </Workspace.Provider>;
}

export function useWorkspace() {
  const workspace = useContext(Workspace);
  if (!workspace) throw new Error("useWorkspace needs a WorkspaceProvider.");
  return workspace;
}

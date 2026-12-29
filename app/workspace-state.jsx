"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import { livePhoto, photoFor, photos } from "./specimen-photos";

export const initialFilters = { q: "", group: "", collection: "", presetCollection: "", pack: "", folder: "", page: 1 };
const initialSpecimen = { text: null, size: 64, leading: 118, tracking: 0 };
const nextBackground = { photo: "white", white: "black", black: "photo" };
const Workspace = createContext(null);

export function WorkspaceProvider({ children }) {
  const [filters, setFilters] = useState(initialFilters);
  const [specimen, setSpecimen] = useState(initialSpecimen);
  const [familyText, setFamilyText] = useState({});
  const [backgrounds, setBackgrounds] = useState({});
  const [offset] = useState(() => Math.floor(Math.random() * photos.length));
  const imageRequests = useRef(new Map());
  const localImages = useRef(new Map());

  useEffect(() => {
    const urls = localImages.current;
    const pending = imageRequests.current;
    return () => {
      for (const url of urls.values()) URL.revokeObjectURL(url);
      urls.clear();
      pending.clear();
    };
  }, []);

  function initialBackground(key) {
    const photo = photoFor(key, offset);
    return { mode: "photo", photo, image: photo.image, offlineSeen: [photo.image], liveSeen: [], error: "" };
  }

  const backgroundFor = (key) => backgrounds[key] ?? initialBackground(key);

  function updateBackground(key, values) {
    setBackgrounds((current) => ({ ...current, [key]: { ...(current[key] ?? initialBackground(key)), ...values } }));
  }

  function replaceImage(key, image, photo) {
    const previous = localImages.current.get(key);
    if (previous) URL.revokeObjectURL(previous);
    if (image.startsWith("blob:")) localImages.current.set(key, image);
    else localImages.current.delete(key);
    updateBackground(key, { mode: "photo", image, photo, error: "" });
  }

  async function cycleBackground(key) {
    if (typeof imageRequests.current.get(key) === "symbol") return;
    const previous = backgroundFor(key);
    const mode = nextBackground[previous.mode];
    if (mode !== "photo" || !previous.photo) {
      imageRequests.current.delete(key);
      updateBackground(key, { mode });
      return;
    }

    const request = Symbol();
    imageRequests.current.set(key, request);
    updateBackground(key, { pending: true });
    const live = await livePhoto(previous.liveSeen);
    if (imageRequests.current.get(key) !== request) return;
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

  async function chooseImage(key, file) {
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

  const specimenFor = (key) => ({ ...specimen, text: Object.hasOwn(familyText, key) ? familyText[key] : specimen.text });
  function updateSpecimen(values) {
    setSpecimen((current) => ({ ...current, ...values }));
    if (Object.hasOwn(values, "text")) setFamilyText({});
  }
  function updateFamilySpecimen(key, values) {
    const { text, ...format } = values;
    if (Object.hasOwn(values, "text")) setFamilyText((current) => ({ ...current, [key]: text }));
    if (Object.keys(format).length) updateSpecimen(format);
  }

  return <Workspace.Provider value={{ filters, setFilters, specimen, specimenFor, backgroundFor,
    updateSpecimen, updateFamilySpecimen, chooseImage, cycleBackground }}>
    {children}
  </Workspace.Provider>;
}

export function useWorkspace() {
  return useContext(Workspace);
}

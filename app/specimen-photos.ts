export interface Photo {
  image: string;
  author?: string;
  source?: string;
  /** Only live photos have these. */
  id?: string;
  profile?: string;
}
export type LivePhoto = Photo & { id: string };

export const photos: Photo[] = [
  { image: "/specimens/madeira.webp", author: "Times of Madeira", source: "https://unsplash.com/photos/a-winding-road-with-a-view-of-the-ocean-V9OFDU2nPdI" },
  { image: "/specimens/dunes.webp", author: "Saban Onay", source: "https://unsplash.com/photos/orange-sand-dunes-with-desert-shrubs-Ca_aL6T_AIw" },
  { image: "/specimens/ocean.webp", author: "Hussain Badshah", source: "https://unsplash.com/photos/dark-teal-ocean-waves-Eb229jUs9aA" },
  { image: "/specimens/concrete.webp", author: "Carl Nenzen Loven", source: "https://unsplash.com/photos/low-angle-photography-of-gray-concrete-building-taken-during-daytime-v01fum9ZgJw" },
  { image: "/specimens/big-sur.webp", author: "Thomas Marban", source: "https://unsplash.com/photos/aerial-view-of-cliffs-and-ocean-JSv9uK-9ZUg" },
  { image: "/specimens/tokyo.webp", author: "Valentin BEAUVAIS", source: "https://unsplash.com/photos/wet-street-at-night-in-tokyo-yVUQlyRlJSw" },
  { image: "/specimens/spiral.webp", author: "Sébastien Lavalaye", source: "https://unsplash.com/photos/a-modern-spiral-staircase-ascends-inside-a-concrete-building-gNY6RsMIsPo" },
  { image: "/specimens/rowley-way.webp", author: "Kristina Latypova", source: "https://unsplash.com/photos/brutalist-architecture-with-concrete-balconies-and-stairs-DP9owaPS7c4" },
  { image: "/specimens/shadows.webp", author: "kenyamazaki", source: "https://unsplash.com/photos/plant-leaf-shadows-on-beige-wall-iaJ-CEUDO0Q" },
  { image: "/specimens/headland.webp", author: "Matthew Mentley", source: "https://unsplash.com/photos/a-scenic-view-of-the-ocean-and-cliffs-LTbr4muSCRU" },
  { image: "/specimens/fog.webp", author: "Endstarky", source: "https://unsplash.com/photos/mountains-shrouded-in-mist-look-moody-and-mysterious-zkgk6TsmQng" },
  { image: "/specimens/shinjuku.webp", author: "Marek Okon", source: "https://unsplash.com/photos/text-ag0P4gITLqc" },
  { image: "/specimens/carmel.webp", author: "Tyler Casey", source: "https://unsplash.com/photos/an-aerial-view-of-the-ocean-and-rocks-THL9QZxEZJY" },
  { image: "/specimens/namibia.webp", author: "Rafael Peier", source: "https://unsplash.com/photos/a-massive-orange-sand-dune-with-a-lone-tree-l-JZ1oKyrvY" },
];

export function photoFor(name: string, offset = 0) {
  let index = 0;
  for (const char of name) index = (index * 33 + char.codePointAt(0)!) >>> 0;
  return photos[(index + offset) % photos.length];
}

// Resolves to null when no live photo is available, so callers can use the bundled deck.
export async function livePhoto(seen: string[]): Promise<LivePhoto | null> {
  try {
    const response = await fetch("/api/unsplash", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ seen }),
      signal: AbortSignal.timeout(6000),
    });
    if (response.ok) return (await response.json()).photo;
  } catch {
    // The bundled deck also works offline.
  }
  return null;
}

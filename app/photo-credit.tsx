import type { Photo } from "./specimen-photos";

export function PhotoCredit({ photo }: { photo: Photo }) {
  return <>Photo by <a href={photo.profile || photo.source} target="_blank" rel="noopener noreferrer">{photo.author}</a>
    {" "}on <a href={photo.source} target="_blank" rel="noopener noreferrer">Unsplash</a></>;
}

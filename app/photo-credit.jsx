export function PhotoCredit({ photo }) {
  return <>Photo by <a href={photo.profile || photo.source} target="_blank" rel="noopener noreferrer">{photo.author}</a>
    {" "}on <a href={photo.source} target="_blank" rel="noopener noreferrer">Unsplash</a></>;
}

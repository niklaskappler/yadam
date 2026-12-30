/** How far a picture is enlarged beyond fitting, and how far its center is moved, in pixels. */
export interface View {
  scale: number;
  x: number;
  y: number;
}

export interface Frame {
  /** The visible area. */
  width: number;
  height: number;
  /** The picture's own size. */
  naturalWidth: number;
  naturalHeight: number;
  /** Screen pixels per picture pixel when the whole picture fits. */
  fit: number;
}

export const fitted: View = { scale: 1, x: 0, y: 0 };

export function frameOf(width: number, height: number, naturalWidth: number, naturalHeight: number, enlarge: boolean, margin = 16): Frame {
  // Some browsers report no size for an SVG without dimensions.
  const size = { naturalWidth: naturalWidth || width, naturalHeight: naturalHeight || height };
  const fit = Math.min((width - 2 * margin) / size.naturalWidth, (height - 2 * margin) / size.naturalHeight, enlarge ? Infinity : 1);
  return { width, height, ...size, fit: Math.max(fit, .001) };
}

/** Eight times the fitted size, or four screen pixels per picture pixel if that is more. */
export const largest = (frame: Frame) => Math.max(8, 4 / frame.fit);

/** Keeps the scale in range and the picture in sight. */
export function settle(view: View, frame: Frame): View {
  const scale = Math.min(largest(frame), Math.max(1, view.scale));
  const keep = (offset: number, picture: number, visible: number) => {
    const room = Math.max(0, (picture * frame.fit * scale - visible) / 2);
    return Math.min(room, Math.max(-room, offset)) || 0;
  };
  return { scale, x: keep(view.x, frame.naturalWidth, frame.width), y: keep(view.y, frame.naturalHeight, frame.height) };
}

/** Changes the scale while the spot under the point stays in place. The point is measured from the center of the visible area. */
export function zoomAt(view: View, scale: number, point: { x: number; y: number }, frame: Frame): View {
  const next = Math.min(largest(frame), Math.max(1, scale));
  const ratio = next / view.scale;
  return settle({ scale: next, x: point.x - (point.x - view.x) * ratio, y: point.y - (point.y - view.y) * ratio }, frame);
}

/** What a click zooms to: actual size, or double size if the picture is already shown about that large. */
export const closer = (frame: Frame) => 1 / frame.fit > 1.5 ? 1 / frame.fit : 2;

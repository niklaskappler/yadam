"use client";

import { type PointerEvent, useEffect, useRef, useState } from "react";
import { closer, fitted, type Frame, frameOf, largest, settle, type View, zoomAt } from "./zoom";

const center = { x: 0, y: 0 };

/** Without enlarge, a small picture starts at its own size. Vectors have no own size, so their zoom is relative to fitting. */
export function ZoomImage({ src, alt, enlarge = true, vector = false }: { src: string; alt: string; enlarge?: boolean; vector?: boolean }) {
  const area = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [view, setView] = useState<View>(fitted);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const moved = useRef(false);

  function measure() {
    const picture = image.current;
    if (!area.current || !picture?.complete) return;
    const next = frameOf(area.current.clientWidth, area.current.clientHeight, picture.naturalWidth, picture.naturalHeight, enlarge);
    setFrame(next);
    setView((current) => settle(current, next));
  }
  useEffect(() => {
    const observer = new ResizeObserver(measure);
    observer.observe(area.current!);
    return () => observer.disconnect();
  }, []);

  function pointOf(event: { clientX: number; clientY: number }) {
    const bounds = area.current!.getBoundingClientRect();
    return { x: event.clientX - bounds.left - bounds.width / 2, y: event.clientY - bounds.top - bounds.height / 2 };
  }

  useEffect(() => {
    if (!frame) return;
    const element = area.current!;
    function wheel(event: WheelEvent) {
      // Browsers report a trackpad pinch as a wheel with the control key.
      const zooming = event.ctrlKey || event.metaKey;
      const lines = event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 16 : 1;
      if (zooming) {
        event.preventDefault();
        const point = pointOf(event);
        // A mouse wheel step is about ten times larger than a pinch step.
        const step = Math.max(-40, Math.min(40, event.deltaY * lines));
        setView((current) => zoomAt(current, current.scale * Math.exp(-step / 100), point, frame!));
      } else if (view.scale > 1) {
        event.preventDefault();
        setView((current) => settle({ ...current, x: current.x - event.deltaX * lines, y: current.y - event.deltaY * lines }, frame!));
      }
    }
    function key(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey || document.querySelectorAll("dialog[open]").length > 1
        || event.target instanceof Element && event.target.closest("input, textarea, select")) return;
      if (event.key === "+" || event.key === "=") setView((current) => zoomAt(current, current.scale * 1.5, center, frame!));
      else if (event.key === "-") setView((current) => zoomAt(current, current.scale / 1.5, center, frame!));
      else if (event.key === "0") setView(fitted);
    }
    // React listens to wheel events passively, so they could not be prevented there.
    element.addEventListener("wheel", wheel, { passive: false });
    document.addEventListener("keydown", key);
    return () => { element.removeEventListener("wheel", wheel); document.removeEventListener("keydown", key); };
  }, [frame, view.scale > 1]);

  function down(event: PointerEvent) {
    if (event.button) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    if (!pointers.current.size) moved.current = false;
    else moved.current = true;
    pointers.current.set(event.pointerId, pointOf(event));
  }
  function move(event: PointerEvent) {
    const before = pointers.current.get(event.pointerId);
    if (!before || !frame) return;
    const now = pointOf(event);
    // A click with a slightly unsteady hand is still a click.
    if (!moved.current && Math.hypot(now.x - before.x, now.y - before.y) < 4) return;
    moved.current = true;
    pointers.current.set(event.pointerId, now);
    const other = [...pointers.current].find(([id]) => id !== event.pointerId)?.[1];
    if (other) {
      const ratio = Math.hypot(now.x - other.x, now.y - other.y) / Math.max(1, Math.hypot(before.x - other.x, before.y - other.y));
      const middle = { x: (now.x + other.x) / 2, y: (now.y + other.y) / 2 };
      setView((current) => zoomAt(current, current.scale * ratio, middle, frame));
    } else setView((current) => settle({ ...current, x: current.x + now.x - before.x, y: current.y + now.y - before.y }, frame));
  }
  function up(event: PointerEvent) {
    if (!pointers.current.delete(event.pointerId) || moved.current || !frame || event.type === "pointercancel") return;
    const point = pointOf(event);
    setView((current) => current.scale > 1 ? fitted : zoomAt(current, closer(frame), point, frame));
  }

  const zoomed = view.scale > 1;
  const percent = frame ? Math.round(view.scale * (vector ? 1 : frame.fit) * 100) : 100;
  const zoom = (factor: number) => setView((current) => zoomAt(current, current.scale * factor, center, frame!));
  return <>
    <div ref={area} className={zoomed ? "zoom-area zoomed" : "zoom-area"} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}>
      <img ref={image} src={src} alt={alt} draggable={false} onLoad={measure} style={frame ? {
        width: frame.naturalWidth * frame.fit, height: frame.naturalHeight * frame.fit,
        transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`,
      } : { visibility: "hidden" }} />
    </div>
    {frame && <div className="zoom-bar" role="group" aria-label="Zoom">
      <button type="button" aria-label="Zoom out" disabled={!zoomed} onClick={() => zoom(1 / 1.5)}>−</button>
      <button type="button" aria-label={`${percent}%, fit to window`} disabled={!zoomed} onClick={() => setView(fitted)}>{percent}%</button>
      <button type="button" aria-label="Zoom in" disabled={view.scale >= largest(frame)} onClick={() => zoom(1.5)}>+</button>
    </div>}
  </>;
}

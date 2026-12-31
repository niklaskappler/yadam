"use client";

import { useEffect, useRef, useState } from "react";
import { messageOf } from "./api";

interface Controls {
  reset: () => void;
  zoom: (factor: number) => void;
  wireframe: (on: boolean) => void;
  play: (on: boolean) => void;
}

/** A 3D model that can be turned. Three.js is only loaded once someone opens one. */
export function ModelViewer({ id, name }: { id: string; name: string }) {
  const area = useRef<HTMLDivElement>(null);
  const [message, setMessage] = useState("Loading…");
  const [controls, setControls] = useState<Controls | null>(null);
  const [animated, setAnimated] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [wireframe, setWireframe] = useState(false);

  useEffect(() => {
    let active = true;
    let close = () => {};
    (async () => {
      const [{ Stage, openModel }, { OrbitControls }, { AnimationMixer, Timer }] = await Promise.all([import("./model-scene"), import("three/addons/controls/OrbitControls.js"), import("three")]);
      const model = await openModel(id);
      if (!active) return;
      // A canvas cannot be used again after its context is gone, so every visit gets a new one.
      const canvas = document.createElement("canvas");
      canvas.tabIndex = 0;
      canvas.setAttribute("role", "img");
      canvas.setAttribute("aria-label", `${name}, 3D model. Drag or use the arrow keys to turn it.`);
      const stage = new Stage(canvas);
      area.current!.append(canvas);
      const orbit = new OrbitControls(stage.camera, canvas);
      const mixer = new AnimationMixer(model.object);
      const timer = new Timer();
      let frame = 0;
      let running = false;
      // Nothing is drawn while nothing moves.
      const draw = () => {
        frame = 0;
        timer.update();
        if (running) { mixer.update(timer.getDelta()); request(); }
        stage.render();
      };
      const request = () => { frame ||= requestAnimationFrame(draw); };
      const home = () => { stage.fit(); orbit.target.copy(stage.center); orbit.update(); request(); };
      const observer = new ResizeObserver(([{ contentRect: { width, height } }]) => {
        if (width && height) { stage.resize(width, height, Math.min(2, devicePixelRatio)); request(); }
      });
      const turn = (event: KeyboardEvent) => {
        const [across, up] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key] ?? [0, 0];
        if (!across && !up) return;
        event.preventDefault();
        // Otherwise, the dialog would show the next asset.
        event.stopPropagation();
        orbit.rotateLeft(across * -.15);
        orbit.rotateUp(up * .15);
        orbit.update();
      };
      close = () => {
        observer.disconnect();
        cancelAnimationFrame(frame);
        orbit.dispose();
        stage.close();
        canvas.remove();
      };
      const { width, height } = area.current!.getBoundingClientRect();
      stage.resize(Math.max(1, width), Math.max(1, height), Math.min(2, devicePixelRatio));
      stage.show(model.object);
      orbit.addEventListener("change", request);
      canvas.addEventListener("keydown", turn);
      observer.observe(area.current!);
      home();
      setMessage("");
      setAnimated(model.animations.length > 0);
      setControls({
        reset: home,
        zoom: (factor) => { stage.camera.position.sub(orbit.target).multiplyScalar(1 / factor).add(orbit.target); orbit.update(); request(); },
        wireframe: (on) => { stage.wireframe(on); request(); },
        play: (on) => {
          running = on;
          timer.update();
          if (on && model.animations.length) mixer.clipAction(model.animations[0]).play();
          request();
        },
      });
    })().catch((error) => { if (active) setMessage(`This model could not be shown. ${messageOf(error)}`); });
    return () => { active = false; close(); };
  }, [id, name]);

  return <>
    <div ref={area} className="model-area" />
    {message && <p role="status">{message}</p>}
    {controls && <div className="zoom-bar" role="group" aria-label="View">
      {animated && <button type="button" aria-pressed={playing} onClick={() => { controls.play(!playing); setPlaying(!playing); }}>{playing ? "Pause" : "Play"}</button>}
      <button type="button" aria-pressed={wireframe} onClick={() => { controls.wireframe(!wireframe); setWireframe(!wireframe); }}>Wireframe</button>
      <button type="button" aria-label="Zoom out" onClick={() => controls.zoom(1 / 1.3)}>−</button>
      <button type="button" onClick={controls.reset}>Reset</button>
      <button type="button" aria-label="Zoom in" onClick={() => controls.zoom(1.3)}>+</button>
    </div>}
  </>;
}

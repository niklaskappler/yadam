import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { request } from "./api";
import { findPart, FOLDER } from "./model-parts";
import type { ModelFacts, ModelSource } from "./types";

export interface Model {
  object: THREE.Object3D;
  animations: THREE.AnimationClip[];
  facts: ModelFacts;
}

const NOTHING = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";
// 3D printing and older formats point up along Z.
const lying = new Set(["stl", "3mf", "3ds"]);

/** A manager that finds textures in the library, and never loads anything from another website. */
function managerFor(source: ModelSource) {
  const manager = new THREE.LoadingManager();
  let missing = 0;
  manager.setURLModifier((url) => {
    if (/^(blob|data):/.test(url)) return url;
    const part = findPart(source.parts, source.path, url);
    if (!part) { missing++; return NOTHING; }
    return (part.preview === "image" ? "/api/preview/" : "/api/download/") + part.id;
  });
  const settled = new Promise<void>((resolve) => {
    let started = false;
    manager.onStart = () => { started = true; };
    manager.onLoad = () => resolve();
    // Without textures, nothing ever starts.
    setTimeout(() => { if (!started) resolve(); }, 50);
    setTimeout(resolve, 20_000);
  });
  return { manager, settled, missing: () => missing };
}

function solid(geometry: THREE.BufferGeometry) {
  const colored = geometry.hasAttribute("color");
  if (!geometry.index && !geometry.hasAttribute("normal") && colored) return new THREE.Points(geometry, new THREE.PointsMaterial({ vertexColors: true, size: 2, sizeAttenuation: false }));
  if (!geometry.hasAttribute("normal")) geometry.computeVertexNormals();
  return new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: colored ? "#fff" : "#c9ccd1", vertexColors: colored, roughness: .6, side: THREE.DoubleSide }));
}

async function parse(data: ArrayBuffer, source: ModelSource, manager: THREE.LoadingManager): Promise<{ object: THREE.Object3D; animations?: THREE.AnimationClip[] }> {
  const text = () => new TextDecoder().decode(data);
  switch (source.ext) {
    case "glb": case "gltf": {
      const [{ GLTFLoader }, { MeshoptDecoder }] = await Promise.all([import("three/addons/loaders/GLTFLoader.js"), import("three/addons/libs/meshopt_decoder.module.js")]);
      const { scene, animations } = await new GLTFLoader(manager).setMeshoptDecoder(MeshoptDecoder).parseAsync(data, FOLDER);
      return { object: scene, animations };
    }
    case "fbx": {
      const { FBXLoader } = await import("three/addons/loaders/FBXLoader.js");
      const object = new FBXLoader(manager).parse(data, FOLDER);
      return { object, animations: object.animations };
    }
    case "obj": {
      const [{ OBJLoader }, { MTLLoader }] = await Promise.all([import("three/addons/loaders/OBJLoader.js"), import("three/addons/loaders/MTLLoader.js")]);
      const [loader, content] = [new OBJLoader(manager), text()];
      const library = content.match(/^mtllib\s+(.+?)\s*$/m)?.[1];
      const part = library && findPart(source.parts, source.path, library);
      if (part) {
        const response = await fetch("/api/download/" + part.id);
        if (response.ok) {
          const materials = new MTLLoader(manager).parse(await response.text(), FOLDER);
          materials.preload();
          loader.setMaterials(materials);
        }
      }
      return { object: loader.parse(content) };
    }
    case "dae": {
      const { ColladaLoader } = await import("three/addons/loaders/ColladaLoader.js");
      const collada = new ColladaLoader(manager).parse(text(), FOLDER);
      if (!collada) throw new Error("This file is damaged.");
      return { object: collada.scene, animations: collada.scene.animations };
    }
    case "stl": return { object: solid(new (await import("three/addons/loaders/STLLoader.js")).STLLoader(manager).parse(data)) };
    case "ply": return { object: solid(new (await import("three/addons/loaders/PLYLoader.js")).PLYLoader(manager).parse(data)) };
    case "3mf": return { object: new (await import("three/addons/loaders/3MFLoader.js")).ThreeMFLoader(manager).parse(data) };
    case "3ds": return { object: new (await import("three/addons/loaders/TDSLoader.js")).TDSLoader(manager).parse(data, FOLDER) };
    case "usdz": case "usd": case "usda": case "usdc": {
      const { USDLoader } = await import("three/addons/loaders/USDLoader.js");
      const object = new USDLoader(manager).parse(data, FOLDER);
      return { object, animations: object.animations };
    }
  }
  throw new Error(`Browsers cannot show ${source.ext.toUpperCase()} files.`);
}

const meshes = (object: THREE.Object3D) => {
  const found: (THREE.Mesh | THREE.Points | THREE.Line)[] = [];
  object.traverse((child) => { if (child instanceof THREE.Mesh || child instanceof THREE.Points || child instanceof THREE.Line) found.push(child); });
  return found;
};
const materialsOf = (object: THREE.Object3D) => new Set(meshes(object).flatMap(({ material }) => material));
const texturesOf = (material: THREE.Material) => (Object.entries(material) as [string, unknown][]).filter((entry): entry is [string, THREE.Texture] => entry[1] instanceof THREE.Texture);

export async function openModel(id: string): Promise<Model> {
  const source = await request<ModelSource>("models/" + id);
  const response = await fetch("/api/download/" + id);
  if (!response.ok) throw new Error("The model could not be loaded.");
  const { manager, settled, missing } = managerFor(source);
  const { object: content, animations = [] } = await parse(await response.arrayBuffer(), source, manager);
  await settled;
  const object = new THREE.Group();
  object.add(content);
  if (lying.has(source.ext)) content.rotation.x -= Math.PI / 2;
  object.updateMatrixWorld(true);
  const found = meshes(object);
  if (!found.length) throw new Error("There is nothing to show in this file.");
  const materials = materialsOf(object);
  // A surface without its texture would be black.
  if (missing()) for (const material of materials) {
    for (const [name, texture] of texturesOf(material)) if (!hasPicture(texture)) Object.assign(material, { [name]: null, needsUpdate: true });
  }
  let [triangles, vertices] = [0, 0];
  for (const { geometry } of found) {
    vertices += geometry.attributes.position?.count ?? 0;
    triangles += Math.floor((geometry.index?.count ?? geometry.attributes.position?.count ?? 0) / 3);
  }
  const size = new THREE.Box3().setFromObject(object).getSize(new THREE.Vector3());
  // Corners that are missing in the file have no position.
  if (!size.toArray().every(Number.isFinite)) throw new Error("This file is damaged.");
  return { object, animations, facts: { triangles, vertices, materials: materials.size, animations: animations.length, size: [size.x, size.y, size.z] } };
}

function hasPicture({ image }: THREE.Texture) {
  const picture = image as { width?: number } | undefined;
  return (picture?.width ?? 0) > 1;
}

function dispose(object: THREE.Object3D) {
  for (const material of materialsOf(object)) {
    for (const [, texture] of texturesOf(material)) texture.dispose();
    material.dispose();
  }
  for (const { geometry } of meshes(object)) geometry.dispose();
}

/** A room with soft light, and a camera that sees all of the model. */
export class Stage {
  readonly camera = new THREE.PerspectiveCamera(30);
  readonly center = new THREE.Vector3();
  private readonly renderer: THREE.WebGLRenderer;
  private readonly scene = new THREE.Scene();
  private model: THREE.Object3D | null = null;

  constructor(canvas: HTMLCanvasElement) {
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    const generator = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = generator.fromScene(new RoomEnvironment(), .04).texture;
    generator.dispose();
    const light = new THREE.DirectionalLight("#fff", 1.5);
    light.position.set(2, 4, 3);
    this.scene.add(light);
  }

  resize(width: number, height: number, ratio = 1) {
    this.renderer.setPixelRatio(ratio);
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
  }

  show(object: THREE.Object3D | null) {
    if (this.model) { this.scene.remove(this.model); dispose(this.model); }
    this.model = object;
    if (!object) return;
    this.scene.add(object);
    this.fit();
  }

  /** Looks from the front, a little from above and from the side. */
  fit() {
    if (!this.model) return;
    const ball = new THREE.Box3().setFromObject(this.model).getBoundingSphere(new THREE.Sphere());
    const radius = ball.radius || 1;
    const angle = THREE.MathUtils.degToRad(this.camera.fov / 2);
    const distance = radius / Math.sin(Math.min(angle, Math.atan(Math.tan(angle) * this.camera.aspect))) * 1.04;
    this.center.copy(ball.center);
    this.camera.position.copy(ball.center).add(new THREE.Vector3(.6, .4, 1).normalize().multiplyScalar(distance));
    this.camera.near = distance / 100;
    this.camera.far = distance * 20;
    this.camera.lookAt(ball.center);
    this.camera.updateProjectionMatrix();
  }

  wireframe(on: boolean) {
    if (this.model) for (const material of materialsOf(this.model)) if ("wireframe" in material) material.wireframe = on;
  }

  render() { this.renderer.render(this.scene, this.camera); }

  close() {
    this.show(null);
    this.scene.environment?.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
  }
}

// Molecular stage: real LAMMPS frames drawn as depth-correct sphere impostors (one draw call
// per system copy), rendered only when something changes. Simulation axes: x across the
// droplet, y along the periodic ridge, z up. Three.js axes: X = x, Y = z, Z = y.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { MarchingCubes } from "three/addons/objects/MarchingCubes.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";

// contact-angle overlay: thin lines drawn on top of the atoms
const FIT = 0xffd88a;

const STYLE = {
  0: { color: 0x86c9ff, r: 1.55 },   // water O
  2: { color: 0x8592ab, r: 1.95 },   // coating C
  4: { color: 0xa6e36b, r: 1.5 },    // F
  5: { color: 0xf0b35a, r: 1.95 },   // oil C
  7: { color: 0xd3dbea, r: 1.95 },   // chain-end CH3 in starting structures
};
const LIQUID = [0, 5];

const VERT = `
attribute float aR;
attribute float aKind;
attribute vec3 aColor;
uniform float uScale;
uniform float uHideLiquid;
varying vec3 vColor;
varying vec3 vCenter;
varying float vR;
varying float vWZ;
varying float vHide;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vColor = aColor; vCenter = mv.xyz; vR = aR;
  vWZ = (modelMatrix * vec4(position, 1.0)).z;
  vHide = (uHideLiquid > 0.5 && (aKind < 0.5 || abs(aKind - 5.0) < 0.5)) ? 1.0 : 0.0;
  gl_Position = projectionMatrix * mv;
  gl_PointSize = 2.0 * aR * uScale / -mv.z;
}`;
const FRAG = `
uniform mat4 projectionMatrix;
uniform vec3 uFog;
uniform float uFogNear;
uniform float uFogFar;
uniform float uCut;
varying vec3 vColor;
varying vec3 vCenter;
varying float vR;
varying float vWZ;
varying float vHide;
void main() {
  if (vHide > 0.5 || vWZ > uCut) discard;
  vec2 c = gl_PointCoord * 2.0 - 1.0; c.y = -c.y;
  float d = dot(c, c);
  if (d > 1.0) discard;
  vec3 n = vec3(c, sqrt(1.0 - d));
  vec3 p = vCenter + n * vR;
  vec4 clip = projectionMatrix * vec4(p, 1.0);
  gl_FragDepth = clip.z / clip.w * 0.5 + 0.5;
  vec3 L = normalize(vec3(-0.35, 0.65, 0.68));
  float diff = max(dot(n, L), 0.0);
  float spec = pow(max(dot(reflect(-L, n), vec3(0.0, 0.0, 1.0)), 0.0), 28.0);
  float rim = smoothstep(0.55, 1.0, d);
  vec3 col = vColor * (0.32 + 0.78 * diff) + vec3(spec * 0.38);
  col *= 1.0 - 0.38 * rim;
  float fog = smoothstep(uFogNear, uFogFar, -p.z);
  gl_FragColor = vec4(mix(col, uFog, fog * 0.82), 1.0);
}`;

// shader writes display colours directly, so keep sRGB values (no linear conversion)
const rgb = (h) => [((h >> 16) & 255) / 255, ((h >> 8) & 255) / 255, (h & 255) / 255];

export function decode(meta, buf) {
  const kinds = Uint8Array.from(atob(meta.kinds), (ch) => ch.charCodeAt(0));
  return { meta, kinds, q: new Int16Array(buf), n: meta.n_atoms, frames: meta.n_frames };
}

async function fetchBin(url) {
  // .bin on GitHub Pages; base64 text copy where binary files cannot be hosted
  try {
    const r = await fetch(`${url}.bin`);
    if (!r.ok) throw new Error(r.status);
    return await r.arrayBuffer();
  } catch {
    const r = await fetch(`${url}.b64.txt`);
    if (!r.ok) throw new Error(r.status);
    const t = (await r.text()).trim();
    return Uint8Array.from(atob(t), (ch) => ch.charCodeAt(0)).buffer;
  }
}
export async function loadSystem(base, name) {
  const [meta, buf] = await Promise.all([
    fetch(`${base}/${name}.json`).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }),
    fetchBin(`${base}/${name}`),
  ]);
  return decode(meta, buf);
}

// Starting geometry of a candidate monolayer, by the same rules as tools/build_surface.py:
// hexagonal anchor lattice at the grafting density, all-trans vertical chains.
export function buildStructure(chain, density, nFluoro = 0) {
  const area = 100 / density, d = Math.sqrt((2 * area) / Math.sqrt(3)), row = (d * Math.sqrt(3)) / 2;
  const nx = Math.max(2, Math.round(130 / d)), ny = Math.max(2, 2 * Math.round(50 / (2 * row)));
  const rcc = 1.529, half = ((112.7 / 2) * Math.PI) / 180;
  const dz = rcc * Math.sin(half), dx = (rcc * Math.cos(half)) / 2;
  const pos = [], kinds = [];
  const lx = nx * d, ly = ny * row;
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const x = (i + 0.5 * (j % 2) + 0.25) * d - lx / 2, y = (j + 0.5) * row - ly / 2;
    for (let k = 0; k < chain; k++) {
      pos.push(x + (k % 2 ? dx : -dx), y, 2 + k * dz); kinds.push(k === chain - 1 && !nFluoro ? 7 : 2);
      if (k >= chain - nFluoro) {
        const top = k === chain - 1;
        for (let a = 0; a < (top ? 3 : 2); a++) {
          const t = (a / (top ? 3 : 2)) * Math.PI * 2 + (k % 2) * 0.6;
          pos.push(x + 1.1 * Math.cos(t), y + 1.1 * Math.sin(t), 2 + k * dz + (top ? 0.5 : 0)); kinds.push(4);
        }
      }
    }
  }
  return { meta: { box: [lx, ly, 60], angle: null, times_ps: [0], t_equil_ps: 0, origin: [0, 0, 0] },
    kinds: Uint8Array.from(kinds), static: Float32Array.from(pos), n: kinds.length, frames: 1 };
}

export class Stage {
  constructor(canvas, { background = 0x070b14, controls = true, images = 1, preserve = false } = {}) {
    this.canvas = canvas;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: "high-performance", preserveDrawingBuffer: preserve });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    this.renderer.setClearColor(background, 1);
    this.renderer.localClippingEnabled = true;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(28, 1, 1, 4000);
    this.bg = new THREE.Vector3(...rgb(background));
    this.images = images;
    this.systems = [];
    this.overlays = new THREE.Group();
    this.scene.add(this.overlays);
    this.cut = 1e6;
    this.clip = new THREE.Plane(new THREE.Vector3(0, 0, -1), 1e6);
    this.surface = false;
    this.dirty = true;
    this.frame = 0;
    this.target = new THREE.Vector3();
    if (controls) {
      this.controls = new OrbitControls(this.camera, canvas);
      this.controls.enableDamping = true;
      this.controls.dampingFactor = 0.08;
      this.controls.addEventListener("change", () => (this.dirty = true));
    }
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(canvas);
    this.visible = true;
    this.io = new IntersectionObserver(([e]) => { this.visible = e.isIntersecting; if (this.visible) this.dirty = true; });
    this.io.observe(canvas);
    this.onTick = null;
    this.alive = true;
    const loop = (t) => {
      if (!this.alive) return;
      requestAnimationFrame(loop);
      if (!this.visible || document.hidden) return;
      if (this.onTick) this.onTick(t);
      if (this.controls) this.controls.update();
      if (this.dirty) this.render();
    };
    requestAnimationFrame(loop);
    this.resize();
  }

  render() { this.dirty = false; this.renderer.render(this.scene, this.camera); }

  resize() {
    const w = this.canvas.clientWidth || 1, h = this.canvas.clientHeight || 1;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    if (this.shift) this.camera.setViewOffset(w, h, -w * this.shift, 0, w, h);
    this.camera.updateProjectionMatrix();
    const scale = this.renderer.getDrawingBufferSize(new THREE.Vector2()).y * this.camera.projectionMatrix.elements[5] / 2;
    for (const s of this.systems) s.material.uniforms.uScale.value = scale;
    this.overlays.children.forEach((l) => l.material.resolution && l.material.resolution.set(w, h));
    this.dirty = true;
  }

  clear() {
    for (const s of this.systems) {
      s.group.removeFromParent(); s.geometry.dispose(); s.material.dispose();
      if (s.iso) { s.iso.group.removeFromParent(); s.iso.mc.geometry.dispose(); }
    }
    this.systems = [];
    this.overlays.clear();
  }

  add(sys, { offsetX = 0 } = {}) {
    const n = sys.n;
    const geometry = new THREE.BufferGeometry();
    const pos = new Float32Array(n * 3), col = new Float32Array(n * 3), rad = new Float32Array(n), kind = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const st = STYLE[sys.kinds[i]] || STYLE[2];
      col.set(rgb(st.color), i * 3);
      rad[i] = st.r;
      kind[i] = sys.kinds[i];
    }
    geometry.setAttribute("position", new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage));
    geometry.setAttribute("aColor", new THREE.BufferAttribute(col, 3));
    geometry.setAttribute("aR", new THREE.BufferAttribute(rad, 1));
    geometry.setAttribute("aKind", new THREE.BufferAttribute(kind, 1));
    const material = new THREE.ShaderMaterial({
      vertexShader: VERT, fragmentShader: FRAG,
      uniforms: { uScale: { value: 400 }, uFog: { value: this.bg }, uFogNear: { value: 200 }, uFogFar: { value: 700 },
        uCut: { value: this.cut }, uHideLiquid: { value: 0 } },
    });
    const group = new THREE.Group();
    const ly = sys.meta.box[1];
    for (let k = -1; k <= 1; k++) {
      const pts = new THREE.Points(geometry, material);
      pts.position.set(offsetX, 0, k * ly);
      pts.frustumCulled = false;
      pts.visible = Math.abs(k) <= this.images;
      group.add(pts);
    }
    this.scene.add(group);
    const entry = { sys, geometry, material, group, offsetX, f: 0 };
    this.systems.push(entry);
    this.setPositions(entry, 0);
    this.resize();
    return entry;
  }

  setImages(k) {
    this.images = k;
    for (const s of this.systems) {
      s.group.children.forEach((p, i) => (p.visible = Math.abs(i - 1) <= k));
      if (s.iso) s.iso.copies.forEach((m, i) => (m.visible = this.surface && Math.abs(i - 1) <= k));
    }
    this.dirty = true;
  }

  // f: fractional frame index; positions are linearly interpolated between saved frames,
  // except where an atom crossed the periodic boundary between them.
  setPositions(entry, f) {
    const { sys } = entry;
    entry.f = f;
    const arr = entry.geometry.attributes.position.array;
    if (sys.static) {
      const s = sys.static;
      for (let i = 0; i < sys.n; i++) { arr[i * 3] = s[i * 3]; arr[i * 3 + 1] = s[i * 3 + 2]; arr[i * 3 + 2] = s[i * 3 + 1]; }
    } else {
      const m = sys.meta, inv = 1 / m.scale, o = m.origin, n = sys.n;
      const f0 = Math.min(Math.floor(f), sys.frames - 1), f1 = Math.min(f0 + 1, sys.frames - 1), w = f - f0;
      const a = f0 * n * 3, b = f1 * n * 3, q = sys.q, hx = m.box[0] / 2, hy = m.box[1] / 2;
      for (let i = 0; i < n; i++) {
        const i3 = i * 3;
        let x = q[a + i3] * inv, y = q[a + i3 + 1] * inv, z = q[a + i3 + 2] * inv;
        if (w > 0) {
          const x1 = q[b + i3] * inv, y1 = q[b + i3 + 1] * inv, z1 = q[b + i3 + 2] * inv;
          if (Math.abs(x1 - x) < hx && Math.abs(y1 - y) < hy) { x += (x1 - x) * w; y += (y1 - y) * w; z += (z1 - z) * w; }
          else if (w > 0.5) { x = x1; y = y1; z = z1; }
        }
        arr[i3] = x + o[0]; arr[i3 + 1] = z + o[2]; arr[i3 + 2] = y + o[1];
      }
    }
    entry.geometry.attributes.position.needsUpdate = true;
    if (this.surface && entry.iso) this.scheduleIso(entry);
    this.dirty = true;
  }

  // ---- cutaway along the ridge (world Z) ----
  setCut(frac) {
    const ly = Math.max(...this.systems.map((s) => s.sys.meta.box[1]), 1);
    const span = ly * (2 * this.images + 1);
    this.cut = frac >= 0.999 ? 1e6 : -span / 2 + frac * span;
    this.clip.constant = this.cut;
    for (const s of this.systems) s.material.uniforms.uCut.value = this.cut;
    this.dirty = true;
  }

  // ---- liquid as a smooth surface: Gaussian density of liquid atoms, iso-surface by marching cubes ----
  setSurface(on) {
    this.surface = on;
    if (on && !this.scene.environment) {
      const pm = new THREE.PMREMGenerator(this.renderer);
      this.scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture;
      this.scene.add(new THREE.HemisphereLight(0xdfefff, 0x0b1221, 1.2));
      const d = new THREE.DirectionalLight(0xffffff, 1.4); d.position.set(-60, 120, 90); this.scene.add(d);
    }
    for (const s of this.systems) {
      if (s.sys.static) continue;
      const liquid = [...s.sys.kinds].some((k) => k === 0) ? 0 : 5;
      if (on && !s.iso) this.makeIso(s, liquid);
      s.material.uniforms.uHideLiquid.value = on ? 1 : 0;
      if (s.iso) { s.iso.copies.forEach((m, i) => (m.visible = on && Math.abs(i - 1) <= this.images)); if (on) this.updateIso(s); }
    }
    this.dirty = true;
  }
  makeIso(s, liquid) {
    const water = liquid === 0;
    const mat = new THREE.MeshPhysicalMaterial({
      color: water ? 0x6fbaf5 : 0xf2b257, roughness: 0.08, metalness: 0, transmission: 0.5, thickness: 12,
      ior: water ? 1.333 : 1.434, attenuationColor: water ? 0x1f6fc0 : 0xb8650f, attenuationDistance: 80,
      emissive: water ? 0x0b3a6b : 0x4a2606, emissiveIntensity: 0.4, clearcoat: 1, clearcoatRoughness: 0.05,
      side: THREE.DoubleSide, clippingPlanes: [this.clip] });
    const R = 64, mc = new MarchingCubes(R, mat, false, false, 300000);
    mc.isolation = 1.0;
    const group = new THREE.Group();
    const copies = [new THREE.Mesh(mc.geometry, mat), mc, new THREE.Mesh(mc.geometry, mat)];
    copies.forEach((m) => { m.frustumCulled = false; group.add(m); });
    this.scene.add(group);
    s.iso = { mc, R, group, copies, liquid, pending: false };
  }
  scheduleIso(s) {
    if (s.iso.pending) return;
    s.iso.pending = true;
    setTimeout(() => { s.iso.pending = false; if (this.alive && this.surface) this.updateIso(s); }, 60);
  }
  updateIso(s) {
    const { mc, R, liquid } = s.iso, m = s.sys.meta;
    const lx = m.box[0], ly = m.box[1];
    const zs = m.angle ? m.angle.z_surface : 14, zmin = zs - 4, zmax = zs + 76;
    const sx = lx / (R - 4), sy = (zmax - zmin) / (R - 4), sz = ly / (R - 4);
    const field = mc.field; field.fill(0);
    const sig = 1.7, inv2s2 = 1 / (2 * sig * sig), reach = 3 * sig;
    const rx = Math.ceil(reach / sx), ry = Math.ceil(reach / sy), rz = Math.ceil(reach / sz);
    const arr = s.geometry.attributes.position.array, kinds = s.sys.kinds;
    for (let i = 0; i < s.sys.n; i++) {
      if (kinds[i] !== liquid) continue;
      const X = arr[i * 3], Y = arr[i * 3 + 1], Z = arr[i * 3 + 2];
      if (Y < zmin || Y > zmax) continue;
      const gx = (X + lx / 2) / sx + 2, gy = (Y - zmin) / sy + 2, gz = (Z + ly / 2) / sz + 2;
      const ix = Math.round(gx), iy = Math.round(gy), iz = Math.round(gz);
      for (let a = ix - rx; a <= ix + rx; a++) {
        if (a < 1 || a > R - 2) continue;
        const dx = (a - gx) * sx;
        for (let c = iz - rz; c <= iz + rz; c++) {
          let cc = c;
          if (cc < 2) cc += R - 4; else if (cc > R - 3) cc -= R - 4;
          if (cc < 1 || cc > R - 2) continue;
          const dz = (c - gz) * sz;
          for (let b = iy - ry; b <= iy + ry; b++) {
            if (b < 1 || b > R - 2) continue;
            const dy = (b - gy) * sy, r2 = dx * dx + dy * dy + dz * dz;
            if (r2 < reach * reach) field[a + b * R + cc * R * R] += Math.exp(-r2 * inv2s2);
          }
        }
      }
    }
    const P = R - 4, layer = R * R;
    for (const [dst, src] of [[0, P], [1, P + 1], [R - 2, 2], [R - 1, 3]]) field.copyWithin(dst * layer, src * layer, src * layer + layer);
    mc.update();
    const half = new THREE.Vector3((lx * R) / (R - 4) / 2, ((zmax - zmin) * R) / (R - 4) / 2, (ly * R) / (R - 4) / 2);
    s.iso.copies.forEach((mesh, j) => {
      mesh.scale.copy(half);
      mesh.position.set(s.offsetX, (zmin + zmax) / 2, (j - 1) * ly);
    });
    this.dirty = true;
  }

  setFrame(f) { this.frame = f; for (const s of this.systems) if (!s.sys.static) this.setPositions(s, Math.min(f, s.sys.frames - 1)); }

  // Fitted contact-angle circle (tools/contact_angle.py): the circle, the surface baseline, the
  // tangent at the contact point and the angle arc, drawn on top of the atoms so nothing hides them.
  fatLine(points, width, opacity) {
    const g = new LineGeometry();
    g.setPositions(points.flatMap((p) => [p.x, p.y, p.z]));
    const m = new LineMaterial({ color: FIT, linewidth: width, transparent: true, opacity, depthTest: false, depthWrite: false });
    m.resolution.set(this.canvas.clientWidth || 1, this.canvas.clientHeight || 1);
    const l = new Line2(g, m);
    l.computeLineDistances();
    l.renderOrder = 10;
    l.frustumCulled = false;
    return l;
  }
  stroke(points, width = 1.8) {
    this.overlays.add(this.fatLine(points, width, 0.95));
  }
  drawAngles(on) {
    this.overlays.traverse((o) => { if (o.material) { o.geometry.dispose(); o.material.dispose(); } });
    this.overlays.clear();
    if (!on) { this.dirty = true; return; }
    const V = (x, y, z) => new THREE.Vector3(x, y, z);
    for (const s of this.systems) {
      const a = s.sys.meta.angle;
      if (!a) continue;
      const zf = (s.sys.meta.box[1] / 2) * (this.images * 2 + 1) + 2;
      const zs = a.z_surface, R = a.radius, xc = a.centre_x + s.offsetX, zc = a.centre_z;
      const dzs = zs - zc, half = Math.sqrt(Math.max(R * R - dzs * dzs, 0));
      const t0 = Math.atan2(dzs, -half), t1 = Math.atan2(dzs, half);
      const span = (t1 - t0 + Math.PI * 2) % (Math.PI * 2), circle = [];
      for (let k = 0; k <= 120; k++) { const t = t0 - (k / 120) * (Math.PI * 2 - span); circle.push(V(xc + R * Math.cos(t), zc + R * Math.sin(t), zf)); }
      this.stroke(circle);
      this.stroke([V(xc - half - 22, zs, zf), V(xc + half + 22, zs, zf)], 1.5);         // surface baseline
      // tangent at the right contact point, and the angle arc between baseline and tangent (through the liquid)
      const cx = xc + half, ux = -(zs - zc) / R, uz = half / R;                           // unit tangent, pointing up
      const len = 26;
      this.stroke([V(cx, zs, zf), V(cx + ux * len, zs + uz * len, zf)]);
      const th = Math.atan2(uz, ux), r = 11, arc = [];
      for (let k = 0; k <= 40; k++) { const t = th + (k / 40) * (Math.PI - th); arc.push(V(cx + r * Math.cos(t), zs + r * Math.sin(t), zf)); }
      this.stroke(arc, 1.5);
    }
    this.dirty = true;
  }

  frameView(mode = "side") {
    const box = new THREE.Box3();
    for (const s of this.systems) {
      const m = s.sys.meta;
      const zTop = s.sys.static ? 30 : Math.min(m.origin[2] + 75, m.origin[2] + m.box[2]);
      box.expandByPoint(new THREE.Vector3(s.offsetX - m.box[0] / 2, 0, -m.box[1] / 2));
      box.expandByPoint(new THREE.Vector3(s.offsetX + m.box[0] / 2, zTop, m.box[1] / 2));
    }
    const c = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3());
    const fov = (this.camera.fov * Math.PI) / 180;
    const fit = Math.max(size.y / 2 / Math.tan(fov / 2), size.x / 2 / Math.tan(fov / 2) / this.camera.aspect) * 1.12;
    const depth = (size.z / 2) * (2 * this.images + 1);
    const dir = mode === "side" ? new THREE.Vector3(0, 0.1, 1) : new THREE.Vector3(0.62, 0.42, 0.9);
    dir.normalize();
    this.camera.position.copy(c).addScaledVector(dir, fit + depth * (mode === "side" ? 1 : 0.55));
    this.camera.near = Math.max(1, fit / 20); this.camera.far = fit * 6;
    this.camera.updateProjectionMatrix();
    for (const s of this.systems) { s.material.uniforms.uFogNear.value = fit * 0.9; s.material.uniforms.uFogFar.value = fit * 2.4; }
    this.target = c.clone();
    if (this.controls) { this.controls.target.copy(c); this.controls.update(); }
    else this.camera.lookAt(c);
    this.resize();
  }

  // three.js world point -> pixel position on the canvas
  project(x, y, z) {
    const p = new THREE.Vector3(x, y, z).applyMatrix4(this.scene.matrixWorld).project(this.camera);
    return { x: ((p.x + 1) / 2) * this.canvas.clientWidth, y: ((1 - p.y) / 2) * this.canvas.clientHeight };
  }

  dispose() {
    this.alive = false;
    this.clear();
    this.ro.disconnect();
    this.io.disconnect();
    if (this.controls) this.controls.dispose();
    this.renderer.dispose();
  }
}

// One shared off-screen renderer that turns a system into a still picture (gallery cards).
let thumbStage = null;
export function snapshot(sys, w = 640, h = 400) {
  if (!thumbStage) {
    const cv = document.createElement("canvas");
    cv.style.cssText = `position:fixed;left:-10000px;top:0;width:${w}px;height:${h}px`;
    document.body.appendChild(cv);
    thumbStage = new Stage(cv, { controls: false, images: 1, preserve: true, background: 0x0a1222 });
    thumbStage.alive = false; // no animation loop; rendered on demand
  }
  const st = thumbStage;
  st.clear();
  st.resize();
  st.add(sys);
  if (!sys.static) st.setFrame(sys.frames - 1);
  st.frameView("persp");
  st.render();
  return st.canvas.toDataURL("image/jpeg", 0.82);
}

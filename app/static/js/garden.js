// Photographs that answer the voice: mist that opens with distance, rings on water, leaves in
// a breeze.  One small shader each, drawn over the still photograph in one shared canvas.
//
// Nothing here is needed to practise.  Without WebGL, on slow machines and in calm mode
// ``garden`` returns null, and scene.js uses the still photograph instead.
import { ease } from "./api.js";

const FRAME = 1000 / 30;
const SLOW = 120; // ms between two pictures: below 8 a second it looks broken, and buttons begin to answer late
const DROPS = 6;
const CORNERS = "attribute vec2 p; varying vec2 at; void main() { at = vec2(p.x, -p.y) * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); }";
const HEAD = `precision highp float; varying vec2 at; uniform sampler2D photo, far, cloud; uniform vec2 scale, origin; uniform float time;
  const vec3 AIR = vec3(0.969, 0.949, 0.906);`;

const EFFECTS = {
  // ``reach`` 0..1.2: how far one can see.  ``haze``: a thin veil over everything.  ``light``: the sun on what is open.
  mist: `uniform float reach, haze, light;
    void main() {
      vec2 uv = origin + at * scale;
      vec3 seen = texture2D(photo, uv).rgb;
      float away = texture2D(far, uv).r;
      float wisp = texture2D(cloud, uv * vec2(0.9, 1.6) + vec2(time * 0.007, time * 0.0015)).r * 0.66 + texture2D(cloud, uv * vec2(2.1, 2.7) - vec2(time * 0.012, 0.0)).r * 0.34;
      float mist = smoothstep(-0.13, 0.15, away - reach + (wisp - 0.5) * 0.42);
      mist = clamp(max(mist * 0.975, haze * (0.62 + 0.5 * wisp)), 0.0, 0.98);
      seen += light * vec3(0.055, 0.040, 0.012) * (0.4 + away);
      gl_FragColor = vec4(mix(seen, AIR, mist), 1.0);
    }`,
  // ``drops``: where a ring started (x, y), its age in seconds, its force.
  water: `uniform vec4 drops[${DROPS}];
    void main() {
      vec2 uv = origin + at * scale;
      vec2 push = vec2(sin(uv.y * 74.0 + time * 1.2) * 0.05, 0.0);
      float shine = 0.0;
      for (int i = 0; i < ${DROPS}; i++) {
        vec4 drop = drops[i];
        vec2 v = (uv - drop.xy) * vec2(1.0, 3.3);
        float r = length(v) + 0.0001, edge = drop.z * 0.15, wide = 0.026 + drop.z * 0.012;
        float wave = sin((r - edge) * 118.0) * exp(-pow((r - edge) / wide, 2.0)) * drop.w * exp(-drop.z * 0.75) * smoothstep(0.0, 0.15, drop.z);
        push += v / r * wave;
        shine += wave * (0.5 - v.y / r * 0.5);
      }
      vec3 seen = texture2D(photo, uv + push * vec2(0.011, 0.0055)).rgb;
      gl_FragColor = vec4(seen + shine * vec3(0.17, 0.155, 0.125), 1.0);
    }`,
  // ``gust``: 0 still air .. 1 a breeze.  What is near moves, what is far stands still.
  breeze: `uniform float gust;
    void main() {
      vec2 uv = origin + at * scale;
      float near = 1.0 - texture2D(far, uv).r, force = near * (0.16 + gust);
      uv.x += (sin(time * 1.9 + uv.y * 5.0) + 0.45 * sin(time * 4.3 + uv.x * 8.0)) * force * 0.0085;
      uv.y += cos(time * 1.5 + uv.x * 6.0) * force * 0.0045;
      gl_FragColor = vec4(texture2D(photo, uv).rgb, 1.0);
    }`,
};
const MIPS = new Set(["photo"]);

let engine;

/** Soft clouds that repeat without a seam. */
function clouds(size = 128) {
  const sum = new Float32Array(size * size);
  let seed = 7;
  const random = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  for (const [cells, weight] of [[4, 0.52], [8, 0.3], [16, 0.18]]) {
    const grid = Float32Array.from({ length: cells * cells }, random);
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      const gx = (x / size) * cells, gy = (y / size) * cells, ix = Math.floor(gx), iy = Math.floor(gy);
      const fx = (gx - ix) ** 2 * (3 - 2 * (gx - ix)), fy = (gy - iy) ** 2 * (3 - 2 * (gy - iy));
      const v = (a, b) => grid[((iy + b) % cells) * cells + ((ix + a) % cells)];
      sum[y * size + x] += weight * ((v(0, 0) * (1 - fx) + v(1, 0) * fx) * (1 - fy) + (v(0, 1) * (1 - fx) + v(1, 1) * fx) * fy);
    }
  }
  const low = Math.min(...sum), high = Math.max(...sum);
  return Uint8Array.from(sum, (v) => ((v - low) / (high - low)) * 255);
}

function start() {
  const canvas = document.createElement("canvas");
  canvas.setAttribute("aria-hidden", "true");
  const wish = { alpha: false, antialias: false, depth: false, failIfMajorPerformanceCaveat: true, powerPreference: "low-power" };
  const gl = canvas.getContext("webgl2", wish) || canvas.getContext("webgl", wish);
  if (!gl) return null;
  const two = "WebGL2RenderingContext" in window && gl instanceof WebGL2RenderingContext;
  const programs = {};
  const textures = new Map();
  let lost = false;

  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);

  function program(effect) {
    if (programs[effect]) return programs[effect];
    const made = gl.createProgram();
    for (const [type, text] of [[gl.VERTEX_SHADER, CORNERS], [gl.FRAGMENT_SHADER, HEAD + EFFECTS[effect]]]) {
      const part = gl.createShader(type);
      gl.shaderSource(part, text);
      gl.compileShader(part);
      gl.attachShader(made, part);
    }
    gl.bindAttribLocation(made, 0, "p");
    gl.linkProgram(made);
    if (!gl.getProgramParameter(made, gl.LINK_STATUS)) throw new Error("shader");
    const places = {};
    return (programs[effect] = { made, at: (name) => (places[name] ??= gl.getUniformLocation(made, name)) });
  }

  function texture(kind, source) {
    const made = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, made);
    const mips = two && MIPS.has(kind);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, mips ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    const wrap = kind === "cloud" ? gl.REPEAT : gl.CLAMP_TO_EDGE;
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrap);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrap);
    if (kind === "cloud") gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, 128, 128, 0, gl.LUMINANCE, gl.UNSIGNED_BYTE, source);
    else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, source);
    if (mips) gl.generateMipmap(gl.TEXTURE_2D);
    return made;
  }
  const cloud = texture("cloud", clouds());

  async function load(kind, address) {
    if (!textures.has(address)) {
      const image = new Image();
      image.src = address;
      await image.decode();
      if (textures.size > 7) { // keep the last few: a visit goes round the same five places
        const [oldest, old] = textures.entries().next().value;
        gl.deleteTexture(old.made);
        textures.delete(oldest);
      }
      textures.set(address, { made: texture(kind, image), ratio: image.naturalWidth / image.naturalHeight });
    }
    return textures.get(address);
  }

  /** From here on this page shows the still photographs. */
  const away = () => { lost = true; engine = null; canvas.parentElement?.classList.remove("alive"); canvas.remove(); };
  canvas.addEventListener("webglcontextlost", away);
  return { canvas, gl, program, load, cloud, lost: () => lost, away, fine: 1 };
}

export const still = () => ease.calm || matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * node: the box with the still photograph in it.  effect: "mist", "water" or "breeze".
 * focus: the point of the photograph that stays in view, as in CSS object-position.
 * Returns null when this device should keep the still photograph.
 */
export function garden(node, { name, effect, focus = [0.5, 0.5], large = 1300, far = `${name}-far`, wide = false, values = {}, ambient = true }) {
  if (still()) return null;
  if (engine === undefined) try { engine = start(); } catch { engine = null; }
  if (!engine) return null;
  const { canvas, gl, load } = engine;
  const now = { reach: 0, haze: 0, light: 0, gust: 0, ...values };
  const goal = { ...now };
  const speed = { reach: [5, 1.6], haze: [2.2, 1.2], light: [1.6, 1], gust: [5, 0.55] }; // per second: rising, falling
  let drops = [];
  let ready = null;
  let last = 0;
  let began = performance.now();
  let visible = true;
  let asked = 0;
  let flowing = false; // the picture before this one asked for it
  let late = 0;

  const watching = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; if (visible) wake(); });
  const mine = () => canvas.parentElement === node && node.isConnected && !engine?.lost();

  Promise.all([load("photo", `/img/${name}-${wide ? "wide" : node.clientWidth * Math.min(2, devicePixelRatio) > 900 ? large : 820}.webp`), effect === "water" ? null : load("far", `/img/${far}.webp`)])
    .then(([photo, depth]) => {
      if (!node.isConnected) return; // the person has gone on, and the canvas may already be at work on the next page
      ready = { photo, depth, ...engine.program(effect) };
      node.append(canvas);
      watching.observe(node);
      draw(performance.now());
      node.classList.add("alive");
      wake();
    })
    .catch(() => { /* the still photograph stays */ });

  function wake() {
    if (!asked && ready) asked = requestAnimationFrame(step);
  }
  function step(time) {
    asked = 0;
    if (!mine()) return void watching.disconnect();
    if (!visible || document.hidden) return void (flowing = false);
    if (time - last < FRAME - 4) return wake();
    late = flowing && time - last > SLOW ? late + 1 : 0;
    if (late > 8) { // this phone cannot keep up: a coarser picture first, and then the still photograph
      late = 0;
      if (engine.fine < 1) return engine.away();
      engine.fine = 0.62;
    }
    const passed = Math.min(0.1, (time - last) / 1000);
    last = time;
    let moving = ambient || drops.length > 0;
    for (const key of Object.keys(goal)) {
      const gap = goal[key] - now[key];
      if (Math.abs(gap) < 0.002) { now[key] = goal[key]; continue; }
      now[key] += gap * (1 - Math.exp(-passed * speed[key][gap > 0 ? 0 : 1]));
      moving = true;
    }
    if (goal.gust > 0) goal.gust = Math.max(0, goal.gust - passed * 0.7); // a breeze passes
    drops = drops.filter((d) => time - d.at < 5200);
    draw(time);
    flowing = moving;
    if (moving) wake();
  }
  function draw(time) {
    const width = node.clientWidth, height = node.clientHeight;
    if (!width || !height) return;
    const sharp = Math.min(devicePixelRatio || 1, 1100 / Math.max(width, height), 2) * engine.fine; // enough for a photograph, cheap enough for a phone
    const w = Math.round(width * sharp), t = Math.round(height * sharp);
    if (canvas.width !== w || canvas.height !== t) { canvas.width = w; canvas.height = t; }
    gl.viewport(0, 0, w, t);
    gl.useProgram(ready.made);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    [ready.photo.made, ready.depth?.made ?? engine.cloud, engine.cloud].forEach((texture, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, texture); });
    gl.uniform1i(ready.at("photo"), 0);
    gl.uniform1i(ready.at("far"), 1);
    gl.uniform1i(ready.at("cloud"), 2);
    const box = width / height, part = box > ready.photo.ratio ? [1, ready.photo.ratio / box] : [box / ready.photo.ratio, 1]; // as object-fit: cover
    gl.uniform2f(ready.at("scale"), ...part);
    gl.uniform2f(ready.at("origin"), (1 - part[0]) * focus[0], (1 - part[1]) * focus[1]);
    gl.uniform1f(ready.at("time"), (time - began) / 1000);
    for (const key of ["reach", "haze", "light", "gust"]) gl.uniform1f(ready.at(key), now[key]);
    if (effect === "water") {
      const flat = new Float32Array(DROPS * 4);
      drops.slice(-DROPS).forEach((d, i) => flat.set([d.x, d.y, (time - d.at) / 1000, d.force], i * 4));
      gl.uniform4fv(ready.at("drops"), flat);
    }
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  new ResizeObserver(() => ready && mine() && (draw(performance.now()), wake())).observe(node);
  document.addEventListener("visibilitychange", function again() { if (!node.isConnected) return document.removeEventListener("visibilitychange", again); if (!document.hidden) wake(); });

  return {
    set(values) { Object.assign(goal, values); wake(); },
    jump(values) { Object.assign(goal, values); Object.assign(now, values); wake(); },
    drop(x, y, force = 1) { drops.push({ x, y, force, at: performance.now() }); wake(); },
  };
}

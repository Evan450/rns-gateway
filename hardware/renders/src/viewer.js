// viewer.js - the rns-gateway's boxes and mounts in 3D, from meshes build.py exported.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Plain WebGL2, no libraries: the page has to open from disk with no network.
// Frames: each box's .scad frame has x up (when mounted), y across (right is -y
// seen from the front) and z out of the front. The mount frame is the box's frame
// moved to the socket (on_back()), and it's the world's origin here. World: y up,
// x right, z towards the viewer.
(() => {
'use strict';
const $ = (s) => document.querySelector(s);
const SCENE = JSON.parse($('#scene').textContent);
const MD = SCENE.mount;

// ---- what the attachments and materials are ---------------------------------------------------
const MOUNTS = [
  { id: 'pole', head: 'Pole', name: 'Pole clamp',
    blurb: 'Pole clamp: two stainless hose clamps, up to 12.7 mm wide, through its slots and round a pole, post, ' +
           'railing or downpipe. Its 90° V-groove centres a round pole and seats a square post on its corners. ' +
           'Drawn here on a 48.3 mm (1½-inch) pipe.' },
  { id: 'wall', head: 'Wall', name: 'Wall plate',
    blurb: 'Wall plate: four countersunk 4 mm wood screws into a wall, fence board, window frame or the side of a ' +
           'shelf. They sit outside the socket, so they can be reached until the box goes on.' },
  { id: 'stand', head: 'Sill', name: 'Sill stand',
    blurb: 'Sill stand: holds the box upright on a windowsill, shelf or desk, its back to the glass. Each box prints ' +
           'its own, because each box\'s bottom sits a different distance below its socket.' },
  { id: 'none', head: 'Alone', name: 'Box alone',
    blurb: 'The box by itself. The dovetail socket on its back takes any of the three attachments: the box is ' +
           'lowered onto the tongue until the socket\'s closed end sits on it, so gravity seats it.' },
];
const ICONS = {
  pole: '<svg viewBox="0 0 26 26"><rect x="14" y="1" width="5" height="24" rx="1" fill="currentColor" opacity=".45"/><rect x="6" y="7" width="8" height="12" rx="1.5" fill="currentColor"/><path d="M5 9.5h16M5 16.5h16" stroke="currentColor" stroke-width="1.6"/></svg>',
  wall: '<svg viewBox="0 0 26 26"><path d="M18 1v24" stroke="currentColor" stroke-width="3" opacity=".45"/><path d="M19.5 4l4 3M19.5 10l4 3M19.5 16l4 3" stroke="currentColor" stroke-width="1.2" opacity=".45"/><rect x="6" y="7" width="9" height="12" rx="1.5" fill="currentColor"/><path d="M15.5 9.5h2M15.5 16.5h2" stroke="currentColor" stroke-width="1.6"/></svg>',
  stand: '<svg viewBox="0 0 26 26"><path d="M1 23h24" stroke="currentColor" stroke-width="2.4" opacity=".45"/><rect x="7" y="4" width="9" height="13" rx="1.5" fill="currentColor"/><path d="M17.5 4v17.5H5" stroke="currentColor" stroke-width="1.8" fill="none"/></svg>',
  none: '<svg viewBox="0 0 26 26"><rect x="8" y="5" width="10" height="15" rx="1.5" fill="currentColor"/><path d="M18 8h2v6h-2" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>',
};
const MATS = {
  print:     { hex: '#e9e5dc', rough: 0.62, metal: 0, name: 'Printed plastic' },
  print_lid: { hex: '#dcd7cc', rough: 0.6, metal: 0, name: 'Printed plastic' },
  print2:    { hex: '#a8bccd', rough: 0.6, metal: 0, name: 'Printed plastic' },
  mount:     { hex: '#e2803c', rough: 0.55, metal: 0, name: 'Printed plastic' },
  tpu:       { hex: '#3b3e43', rough: 0.85, metal: 0, name: 'TPU 95A' },
  pcb:       { hex: '#1d6a3c', hex2: '#2b2d32', rough: 0.42, metal: 0, name: 'Board and parts (KiCad export)', noEdges: true, noCap: true },
  steel:     { hex: '#b9c0c8', rough: 0.3, metal: 1, name: 'Stainless steel' },
  brass:     { hex: '#c9a24a', rough: 0.3, metal: 1, name: 'Brass' },
  nylon:     { hex: '#27292d', rough: 0.6, metal: 0, name: 'Nylon / PVC' },
  rubber:    { hex: '#1c1d20', rough: 0.55, metal: 0, name: 'Rubber-sleeved antenna' },
  cell:      { hex: '#2f6fb6', rough: 0.32, metal: 0, name: 'Cell wrap' },
  module:    { hex: '#5b8fc1', rough: 0.5, metal: 0, name: 'Envelope block' },
  pelican:   { hex: '#3c4148', rough: 0.5, metal: 0, name: 'Polycarbonate (bought)' },
  clear:     { hex: '#e6f0f7', rough: 0.08, metal: 0, alpha: 0.2, name: 'Clear polycarbonate (bought)' },
  // the surroundings
  pole:      { hex: '#a4abb2', rough: 0.4, metal: 0.7 },
  clamp:     { hex: '#c6ccd2', rough: 0.28, metal: 1 },
  siding:    { hex: '#c3cbcd', rough: 0.85, metal: 0 },
  backer:    { hex: '#7b8487', rough: 0.9, metal: 0 },
  wood:      { hex: '#b48a5e', rough: 0.68, metal: 0 },
  frame:     { hex: '#f1f0ec', rough: 0.55, metal: 0 },
  glass:     { hex: '#d4e6f0', rough: 0.05, metal: 0, alpha: 0.14 },
};
const POLE_D = 48.3;            // illustrative: 1 1/2 in pipe
const SLIDE = 75;               // how far the box lifts off the tongue when exploded (the socket is 64.5 long)
const FOV = 32 * Math.PI / 180;
const HL = [0.14, 0.42, 1.0];   // highlight tint

const srgb = (h) => [1, 3, 5].map((i) => Math.pow(parseInt(h.slice(i, i + 2), 16) / 255, 2.2));
for (const m of Object.values(MATS)) { m.col = srgb(m.hex); m.col2 = srgb(m.hex2 || m.hex); }

// ---- vectors and column-major 4x4 matrices ----------------------------------------------------
const V = {
  add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
  sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  mul: (a, s) => [a[0] * s, a[1] * s, a[2] * s],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  len: (a) => Math.hypot(a[0], a[1], a[2]),
  norm: (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; },
  lerp: (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t],
};
const M = {
  I() { const m = new Float32Array(16); m[0] = m[5] = m[10] = m[15] = 1; return m; },
  mul(a, b) {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
      o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
    }
    return o;
  },
  T(x, y, z) { const m = M.I(); m[12] = x; m[13] = y; m[14] = z; return m; },
  Rx(a) { const c = Math.cos(a), s = Math.sin(a), m = M.I(); m[5] = c; m[6] = s; m[9] = -s; m[10] = c; return m; },
  persp(f, asp, n, fa) {
    const t = 1 / Math.tan(f / 2), m = new Float32Array(16);
    m[0] = t / asp; m[5] = t; m[10] = (fa + n) / (n - fa); m[11] = -1; m[14] = 2 * fa * n / (n - fa); return m;
  },
  ortho(l, r, b, t, n, f) {
    const m = M.I();
    m[0] = 2 / (r - l); m[5] = 2 / (t - b); m[10] = -2 / (f - n);
    m[12] = -(r + l) / (r - l); m[13] = -(t + b) / (t - b); m[14] = -(f + n) / (f - n); return m;
  },
  look(e, c, up) {
    const z = V.norm(V.sub(e, c)), x = V.norm(V.cross(up, z)), y = V.cross(z, x);
    return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0,
      -V.dot(x, e), -V.dot(y, e), -V.dot(z, e), 1]);
  },
  xf(m, p) {
    return [m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12], m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13],
            m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14]];
  },
  clip(m, p) {
    const w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15];
    return [(m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12]) / w, (m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) / w, w];
  },
};
// box frame -> world: box x is up, box y is left, box z is towards the viewer
const R = new Float32Array([0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);

// ---- meshes: unpacking, normals with a crease angle, feature edges ------------------------------
let BUF = null;
const MESH = Object.fromEntries(SCENE.meshes.map((m) => [m.id, m]));

async function unpack() {
  const s = atob($('#meshes').textContent.trim());
  const u = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
  if (u[0] !== 0x1f || u[1] !== 0x8b) return u.buffer;
  if (typeof DecompressionStream === 'undefined') throw new Error('this browser has no DecompressionStream');
  const ds = new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'));
  return new Response(ds).arrayBuffer();
}

function meshArrays(m) {
  const q = new Uint16Array(BUF, m.o, m.nv * 3);
  const P = new Float32Array(m.nv * 3);
  for (let i = 0; i < m.nv; i++) for (let k = 0; k < 3; k++) P[i * 3 + k] = m.org[k] + q[i * 3 + k] * m.scl[k];
  const io = m.o + Math.ceil(m.nv * 6 / 4) * 4;
  const I = m.w ? new Uint32Array(BUF, io, m.nt * 3) : new Uint16Array(BUF, io, m.nt * 3);
  return { P, I };
}

// Non-indexed triangles with angle-weighted normals that don't smooth across a crease,
// the feature edges (where faces meet at more than `edge` degrees) as line pairs, and
// for a board, which faces are the board itself (tone 0) and which its parts (tone 1).
function geometry(P, I, o = {}) {
  const nt = I.length / 3, nv = P.length / 3;
  const fn = new Float32Array(nt * 3), ang = new Float32Array(nt * 3);
  const angle = (ux, uy, uz, vx, vy, vz) => {
    const d = Math.hypot(ux, uy, uz) * Math.hypot(vx, vy, vz);
    return d > 0 ? Math.acos(Math.max(-1, Math.min(1, (ux * vx + uy * vy + uz * vz) / d))) : 0;
  };
  for (let f = 0; f < nt; f++) {
    const a = I[3 * f] * 3, b = I[3 * f + 1] * 3, c = I[3 * f + 2] * 3;
    const abx = P[b] - P[a], aby = P[b + 1] - P[a + 1], abz = P[b + 2] - P[a + 2];
    const acx = P[c] - P[a], acy = P[c + 1] - P[a + 1], acz = P[c + 2] - P[a + 2];
    const bcx = P[c] - P[b], bcy = P[c + 1] - P[b + 1], bcz = P[c + 2] - P[b + 2];
    const nx = aby * acz - abz * acy, ny = abz * acx - abx * acz, nz = abx * acy - aby * acx;
    const l = Math.hypot(nx, ny, nz);
    if (l > 0) { fn[3 * f] = nx / l; fn[3 * f + 1] = ny / l; fn[3 * f + 2] = nz / l; }
    ang[3 * f] = angle(abx, aby, abz, acx, acy, acz);
    ang[3 * f + 1] = angle(-abx, -aby, -abz, bcx, bcy, bcz);
    ang[3 * f + 2] = angle(-acx, -acy, -acz, -bcx, -bcy, -bcz);
  }
  const start = new Uint32Array(nv + 1);
  for (let i = 0; i < I.length; i++) start[I[i] + 1]++;
  for (let v = 0; v < nv; v++) start[v + 1] += start[v];
  const fill = start.slice(0, nv), list = new Uint32Array(I.length);
  for (let i = 0; i < I.length; i++) list[fill[I[i]]++] = i;

  const cosT = Math.cos((o.crease || 32) * Math.PI / 180);
  const pos = new Float32Array(nt * 9), nor = new Float32Array(nt * 9);
  for (let f = 0; f < nt; f++) {
    const fx = fn[3 * f], fy = fn[3 * f + 1], fz = fn[3 * f + 2];
    for (let k = 0; k < 3; k++) {
      const v = I[3 * f + k];
      let sx = 0, sy = 0, sz = 0;
      for (let j = start[v]; j < start[v + 1]; j++) {
        const ci = list[j], g = (ci / 3) | 0;
        const gx = fn[3 * g], gy = fn[3 * g + 1], gz = fn[3 * g + 2];
        if (fx * gx + fy * gy + fz * gz >= cosT) { const w = ang[ci]; sx += gx * w; sy += gy * w; sz += gz * w; }
      }
      let l = Math.hypot(sx, sy, sz);
      if (l < 1e-9) { sx = fx; sy = fy; sz = fz; l = Math.hypot(sx, sy, sz) || 1; }
      const q = 9 * f + 3 * k;
      pos[q] = P[3 * v]; pos[q + 1] = P[3 * v + 1]; pos[q + 2] = P[3 * v + 2];
      nor[q] = sx / l; nor[q + 1] = sy / l; nor[q + 2] = sz / l;
    }
  }
  let edges = null;
  if (o.edge) {
    const cosE = Math.cos(o.edge * Math.PI / 180), seen = new Map(), out = [];
    for (let f = 0; f < nt; f++) for (let k = 0; k < 3; k++) {
      const a = I[3 * f + k], b = I[3 * f + (k + 1) % 3];
      const key = a < b ? a * nv + b : b * nv + a;
      const g = seen.get(key);
      if (g === undefined) { seen.set(key, f); continue; }
      if (g < 0) continue;
      seen.set(key, -1);
      if (fn[3 * f] * fn[3 * g] + fn[3 * f + 1] * fn[3 * g + 1] + fn[3 * f + 2] * fn[3 * g + 2] < cosE) {
        out.push(P[3 * a], P[3 * a + 1], P[3 * a + 2], P[3 * b], P[3 * b + 1], P[3 * b + 2]);
      }
    }
    edges = new Float32Array(out);
  }
  let tone = null;
  if (o.tone) {
    const [z0, z1] = [o.tone[0] - 0.02, o.tone[1] + 0.02];
    tone = new Float32Array(nt * 3);
    for (let f = 0; f < nt; f++) {
      let on = true;
      for (let k = 0; k < 3; k++) { const z = P[3 * I[3 * f + k] + 2]; if (z < z0 || z > z1) on = false; }
      tone[3 * f] = tone[3 * f + 1] = tone[3 * f + 2] = on ? 0 : 1;
    }
  }
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < nv; i++) for (let k = 0; k < 3; k++) {
    const x = P[3 * i + k]; if (x < lo[k]) lo[k] = x; if (x > hi[k]) hi[k] = x;
  }
  return { pos, nor, tone, edges, count: nt * 3, lo, hi };
}

// ---- WebGL ---------------------------------------------------------------------------------------
const canvas = $('#gl');
const gl = canvas.getContext('webgl2', { antialias: true, alpha: false });
if (!gl) { fail('This page needs WebGL2, which this browser does not offer.'); return; }

function shader(vs, fs) {
  const mk = (type, src) => {
    const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  };
  const p = gl.createProgram();
  gl.attachShader(p, mk(gl.VERTEX_SHADER, vs)); gl.attachShader(p, mk(gl.FRAGMENT_SHADER, fs));
  gl.bindAttribLocation(p, 0, 'aPos'); gl.bindAttribLocation(p, 1, 'aNor'); gl.bindAttribLocation(p, 2, 'aTone');
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const u = {};
  for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) {
    const name = gl.getActiveUniform(p, i).name; u[name] = gl.getUniformLocation(p, name);
  }
  return { p, u };
}
const CLIP = `uniform vec4 uClip; uniform float uClipOn;
  bool clipped(vec3 w) { return uClipOn > 0.5 && dot(uClip.xyz, w) > uClip.w; }`;
const PMAIN = shader(`#version 300 es
  in vec3 aPos; in vec3 aNor; in float aTone;
  uniform mat4 uModel, uVP, uLVP;
  out vec3 vW; out vec3 vN; out float vTone; out vec4 vL;
  void main() {
    vec4 w = uModel * vec4(aPos, 1.0);
    vW = w.xyz; vN = mat3(uModel) * aNor; vTone = aTone; vL = uLVP * w;
    gl_Position = uVP * w;
  }`, `#version 300 es
  precision highp float; precision highp sampler2DShadow;
  in vec3 vW; in vec3 vN; in float vTone; in vec4 vL;
  uniform vec3 uCol, uCol2, uEye, uKey, uFill, uRim;
  uniform float uRough, uMetal, uAlpha, uHi, uCap, uShadowOn;
  uniform sampler2DShadow uShadow;
  ${CLIP}
  out vec4 o;
  const float PI = 3.14159265;
  vec3 aces(vec3 x) { return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }
  float shade(vec4 lp, float ndl) {
    vec3 p = lp.xyz / lp.w * 0.5 + 0.5;
    if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0 || p.z > 1.0) return 1.0;
    vec2 ts = 1.0 / vec2(textureSize(uShadow, 0));
    float bias = 0.0003 + 0.0012 * (1.0 - ndl), s = 0.0;
    for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++)
      s += texture(uShadow, vec3(p.xy + vec2(i, j) * ts * 1.25, p.z - bias));
    return s / 9.0;
  }
  vec3 brdf(vec3 N, vec3 V, vec3 L, vec3 base) {
    vec3 H = normalize(V + L);
    float nh = max(dot(N, H), 0.0), nv = max(dot(N, V), 1e-3), nl = max(dot(N, L), 1e-3), vh = max(dot(V, H), 0.0);
    float a = max(uRough * uRough, 0.02), a2 = a * a, d = nh * nh * (a2 - 1.0) + 1.0;
    float D = a2 / (PI * d * d), k = (uRough + 1.0) * (uRough + 1.0) / 8.0;
    float G = nl / (nl * (1.0 - k) + k) * nv / (nv * (1.0 - k) + k);
    vec3 F0 = mix(vec3(0.04), base, uMetal), F = F0 + (1.0 - F0) * pow(1.0 - vh, 5.0);
    return ((1.0 - F) * (1.0 - uMetal) * base / PI + D * G * F / (4.0 * nl * nv)) * PI;
  }
  void main() {
    if (clipped(vW)) discard;
    vec3 base = mix(uCol, uCol2, vTone);
    vec3 N = normalize(vN);
    if (!gl_FrontFacing) {
      if (uCap > 0.5) {                       // the inside of a cut solid: draw it as the cut face
        vec3 c = mix(base, vec3(0.75, 0.16, 0.10), 0.35) * 0.75;
        c = mix(c, HLC, uHi * 0.5);
        o = vec4(pow(aces(c * 1.1), vec3(1.0 / 2.2)), 1.0); return;
      }
      N = -N;
    }
    vec3 Vd = normalize(uEye - vW);
    vec3 L = normalize(uKey), Lf = normalize(uFill), Lr = normalize(uRim);
    float ndl = max(dot(N, L), 0.0);
    float sh = uShadowOn > 0.5 ? shade(vL, ndl) : 1.0;
    vec3 c = brdf(N, Vd, L, base) * ndl * sh * 2.35
           + brdf(N, Vd, Lf, base) * max(dot(N, Lf), 0.0) * 0.55
           + brdf(N, Vd, Lr, base) * max(dot(N, Lr), 0.0) * 0.45;
    vec3 amb = mix(vec3(0.30, 0.29, 0.28), vec3(0.66, 0.70, 0.76), N.y * 0.5 + 0.5);
    c += base * (1.0 - uMetal) * amb * 0.42;
    vec3 Rv = reflect(-Vd, N);
    vec3 env = mix(vec3(0.22, 0.21, 0.20), vec3(1.0, 1.02, 1.06), smoothstep(-0.35, 0.75, Rv.y));
    vec3 F0 = mix(vec3(0.04), base, uMetal);
    float fr = pow(1.0 - max(dot(N, Vd), 0.0), 5.0);
    vec3 F = F0 + (max(vec3(1.0 - uRough), F0) - F0) * fr;
    c += env * F * mix(1.0, 0.3, uRough);
    c = mix(c, HLC * 0.9 + c * 0.5, uHi * 0.5);
    float a = uAlpha < 1.0 ? clamp(uAlpha + fr * 0.5, 0.0, 1.0) : 1.0;
    o = vec4(pow(aces(c * 0.95), vec3(1.0 / 2.2)), a);
  }`.replace(/HLC/g, `vec3(${HL.join(',')})`));
const PDEPTH = shader(`#version 300 es
  in vec3 aPos; uniform mat4 uModel, uLVP; out vec3 vW;
  void main() { vec4 w = uModel * vec4(aPos, 1.0); vW = w.xyz; gl_Position = uLVP * w; }`, `#version 300 es
  precision highp float; in vec3 vW; ${CLIP} out vec4 o;
  void main() { if (clipped(vW)) discard; o = vec4(1.0); }`);
const PPICK = shader(`#version 300 es
  in vec3 aPos; uniform mat4 uModel, uVP; out vec3 vW;
  void main() { vec4 w = uModel * vec4(aPos, 1.0); vW = w.xyz; gl_Position = uVP * w; }`, `#version 300 es
  precision highp float; in vec3 vW; uniform vec3 uId; ${CLIP} out vec4 o;
  void main() { if (clipped(vW)) discard; o = vec4(uId, 1.0); }`);
const PLINE = shader(`#version 300 es
  in vec3 aPos; uniform mat4 uModel, uVP; out vec3 vW;
  void main() { vec4 w = uModel * vec4(aPos, 1.0); vW = w.xyz; gl_Position = uVP * w; }`, `#version 300 es
  precision highp float; in vec3 vW; uniform vec4 uLine; ${CLIP} out vec4 o;
  void main() { if (clipped(vW)) discard; o = uLine; }`);
const PBG = shader(`#version 300 es
  out vec2 vUv;
  void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); vUv = p; gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }`, `#version 300 es
  precision highp float; in vec2 vUv; out vec4 o;
  void main() {
    vec3 top = vec3(0.958, 0.962, 0.968), bot = vec3(0.835, 0.851, 0.868);
    vec3 c = mix(bot, top, smoothstep(0.0, 1.0, vUv.y));
    c *= 1.0 - 0.10 * pow(length(vUv - vec2(0.5, 0.58)), 2.0);
    o = vec4(c, 1.0);
  }`);

function upload(g) {
  const buf = (loc, data, n) => {
    const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, n, gl.FLOAT, false, 0, 0);
  };
  const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
  buf(0, g.pos, 3); buf(1, g.nor, 3); if (g.tone) buf(2, g.tone, 1);
  let evao = null;
  if (g.edges && g.edges.length) { evao = gl.createVertexArray(); gl.bindVertexArray(evao); buf(0, g.edges, 3); }
  gl.bindVertexArray(null);
  return { vao, count: g.count, evao, ecount: g.edges ? g.edges.length / 3 : 0, tone: !!g.tone, lo: g.lo, hi: g.hi };
}

const GEO = new Map();
function partGeo(p, mat) {
  const toneLocal = p.pcb ? [p.pcb[0] - p.off[2], p.pcb[1] - p.off[2]] : null;
  const key = p.mesh + (toneLocal ? ':' + toneLocal.map((x) => x.toFixed(2)).join(',') : '');
  if (!GEO.has(key)) {
    const { P, I } = meshArrays(MESH[p.mesh]);
    GEO.set(key, upload(geometry(P, I, { crease: 32, edge: mat.noEdges ? 0 : 38, tone: toneLocal })));
  }
  return GEO.get(key);
}

// shadow map
const SHADOW = 2048;
const shadowTex = gl.createTexture();
gl.bindTexture(gl.TEXTURE_2D, shadowTex);
gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, SHADOW, SHADOW);
gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL);
const shadowFbo = gl.createFramebuffer();
gl.bindFramebuffer(gl.FRAMEBUFFER, shadowFbo);
gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, shadowTex, 0);
gl.drawBuffers([gl.NONE]); gl.readBuffer(gl.NONE);
// picking buffer, sized with the canvas
let pickFbo = null, pickTex = null, pickDepth = null, pickW = 0, pickH = 0;
function pickTarget(w, h) {
  if (pickFbo && w === pickW && h === pickH) return;
  if (pickFbo) { gl.deleteFramebuffer(pickFbo); gl.deleteTexture(pickTex); gl.deleteRenderbuffer(pickDepth); }
  pickW = w; pickH = h;
  pickTex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, pickTex); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, w, h);
  pickDepth = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, pickDepth);
  gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, w, h);
  pickFbo = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, pickFbo);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, pickTex, 0);
  gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, pickDepth);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
}

// ---- surroundings, built here in the mount frame from the attachments' own numbers ---------------
function G() { return { p: [], i: [] }; }
function vtx(g, p) { g.p.push(p[0], p[1], p[2]); return g.p.length / 3 - 1; }
function tri(g, a, b, c, out) {             // wind a triangle so its normal points along `out`
  const P = (i) => [g.p[3 * i], g.p[3 * i + 1], g.p[3 * i + 2]];
  const n = V.cross(V.sub(P(b), P(a)), V.sub(P(c), P(a)));
  if (V.dot(n, out) < 0) g.i.push(a, c, b); else g.i.push(a, b, c);
}
function quad(g, a, b, c, d, out) {
  const ia = vtx(g, a), ib = vtx(g, b), ic = vtx(g, c), id = vtx(g, d);
  tri(g, ia, ib, ic, out); tri(g, ia, ic, id, out);
}
// a box from its centre and three half-axes (any orientation)
function obox(g, c, ax) {
  const pt = (s) => V.add(c, V.add(V.mul(ax[0], s[0]), V.add(V.mul(ax[1], s[1]), V.mul(ax[2], s[2]))));
  for (let k = 0; k < 3; k++) for (const s of [-1, 1]) {
    const u = (k + 1) % 3, w = (k + 2) % 3, f = (a, b) => { const v = [0, 0, 0]; v[k] = s; v[u] = a; v[w] = b; return pt(v); };
    quad(g, f(-1, -1), f(1, -1), f(1, 1), f(-1, 1), V.mul(ax[k], s));
  }
}
function cuboid(g, x0, x1, y0, y1, z0, z1) {
  obox(g, [(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [[(x1 - x0) / 2, 0, 0], [0, (y1 - y0) / 2, 0], [0, 0, (z1 - z0) / 2]]);
}
// a cylinder along x, axis at (y, z) = (cy, cz)
function cylX(g, r, x0, x1, cy, cz, seg = 72) {
  const ring = (x) => { const a = []; for (let s = 0; s < seg; s++) { const t = s / seg * 2 * Math.PI; a.push(vtx(g, [x, cy + r * Math.cos(t), cz + r * Math.sin(t)])); } return a; };
  const r0 = ring(x0), r1 = ring(x1);
  for (let s = 0; s < seg; s++) {
    const t = (s + 0.5) / seg * 2 * Math.PI, out = [0, Math.cos(t), Math.sin(t)], n = (s + 1) % seg;
    tri(g, r0[s], r0[n], r1[n], out); tri(g, r0[s], r1[n], r1[s], out);
  }
  for (const [x, sgn] of [[x0, -1], [x1, 1]]) {
    const c = vtx(g, [x, cy, cz]), rr = ring(x);
    for (let s = 0; s < seg; s++) tri(g, c, rr[s], rr[(s + 1) % seg], [sgn, 0, 0]);
  }
}
// a thin band round a closed loop in the y-z plane, `w` wide along x about x = xc
function band(g, loop, h, xc, w) {
  const n = loop.length, nrm = [];
  for (let i = 0; i < n; i++) {
    const a = loop[(i - 1 + n) % n], b = loop[i], c = loop[(i + 1) % n];
    const t1 = V.norm([0, b[0] - a[0], b[1] - a[1]]), t2 = V.norm([0, c[0] - b[0], c[1] - b[1]]);
    const n1 = [0, -t1[2], t1[1]], n2 = [0, -t2[2], t2[1]];
    const m = V.norm(V.add(n1, n2)), k = 1 / Math.max(0.5, V.dot(m, n1));
    nrm.push(V.mul(m, k));
  }
  const P = (i, side, x) => [x, loop[i][0] + nrm[i][1] * h * side, loop[i][1] + nrm[i][2] * h * side];
  const x0 = xc - w / 2, x1 = xc + w / 2;
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n, out = V.norm(V.add(nrm[i], nrm[j]));
    quad(g, P(i, 1, x0), P(j, 1, x0), P(j, 1, x1), P(i, 1, x1), out);
    quad(g, P(i, -1, x0), P(j, -1, x0), P(j, -1, x1), P(i, -1, x1), V.mul(out, -1));
    quad(g, P(i, 1, x0), P(j, 1, x0), P(j, -1, x0), P(i, -1, x0), [-1, 0, 0]);
    quad(g, P(i, 1, x1), P(j, 1, x1), P(j, -1, x1), P(i, -1, x1), [1, 0, 0]);
  }
}

function surroundings(mount, box) {
  const out = [];
  const add = (label, mat, g, note) => out.push({ label, mat, g, note });
  if (mount === 'pole') {
    // the pole rests on the groove's mouth edges, or in it if it's slim enough
    const r = POLE_D / 2, v = MD.pc_v, t = MD.pc_t;
    const zc = r <= v ? -t + v - r * Math.SQRT2 : -t - Math.sqrt(r * r - v * v);
    const g = G(); cylX(g, r, -520, 640, 0, zc, 96);
    add(`Pole, ${POLE_D} mm`, 'pole', g, 'Illustrative: a 1½-inch pipe. The clamp takes a pole, post, railing or downpipe.');
    // a hose clamp through each slot: out of the slot, down the plate's side, round the back of the pole
    const hw = 0.3, zs = MD.pc_slot_z - MD.pc_slot[1] / 2, W = MD.pc_w / 2 + hw, zb = -t - hw, rb = r + hw;
    const d = Math.hypot(W, zb - zc), phi = Math.atan2(zb - zc, W), thR = phi - Math.acos(rb / d);
    const loop = [[-W, zs], [W, zs], [W, zb]];
    const steps = 64, span = Math.PI + 2 * thR;
    for (let s = 0; s <= steps; s++) { const a = thR - span * s / steps; loop.push([rb * Math.cos(a), zc + rb * Math.sin(a)]); }
    loop.push([-W, zb]);
    const tR = [rb * Math.cos(thR), zc + rb * Math.sin(thR)];
    const u = V.norm([0, tR[0] - W, tR[1] - zb]), nOut = [0, -u[2], u[1]];
    for (const xs of MD.pc_slot_xs) {
      const gb = G(); band(gb, loop, hw, xs, 12.7);
      const mid = [xs, (W + tR[0]) / 2, (zb + tR[1]) / 2];
      obox(gb, V.add(mid, V.mul(nOut, hw + 3.4)), [[7.4, 0, 0], V.mul(u, 6.5), V.mul(nOut, 3.4)]);
      add('Hose clamp', 'clamp', gb, 'Illustrative: stainless worm-drive clamp, 12.7 mm band, the widest the slots take.');
    }
  } else if (mount === 'wall') {
    const face = -MD.wp_t, g = G(), gb = G(), pitch = 150;
    for (let x = -560; x < 700; x += pitch) cuboid(g, x, x + pitch - 4, -520, 520, face - 16, face);
    cuboid(gb, -560, 700, -520, 520, face - 22, face - 12);
    add('Wall', 'siding', g, 'Illustrative: painted board siding. The plate goes on a wall, fence board, window frame or shelf side.');
    add('Wall', 'backer', gb, 'Illustrative.');
  } else if (mount === 'stand') {
    const fx = box.dims.foot_x, depth = box.dims.mount_depth;
    const sill = G(); cuboid(sill, fx - 30, fx, -430, 430, -95, Math.max(230, depth + 90));
    add('Windowsill', 'wood', sill, 'Illustrative: a sill, shelf or desk. The stand holds the box upright, its back to the glass.');
    const fr = G(), zg = -31, top = fx + 820;
    cuboid(fr, fx, fx + 45, -430, 430, -80, zg + 4);
    cuboid(fr, top - 45, top, -430, 430, -80, zg + 4);
    for (const s of [-1, 1]) cuboid(fr, fx, top, s > 0 ? 385 : -430, s > 0 ? 430 : -385, -80, zg + 4);
    add('Window frame', 'frame', fr, 'Illustrative.');
    const gl2 = G(); cuboid(gl2, fx + 45, top - 45, -385, 385, zg - 4, zg);
    add('Window glass', 'glass', gl2, 'Illustrative.');
  }
  return out;
}
const ENV = new Map();
function envObjs(mount, box, boxId) {
  const key = mount + ':' + boxId;
  if (!ENV.has(key)) {
    ENV.set(key, surroundings(mount, box).map((e) => ({
      label: e.label, mat: e.mat, note: e.note,
      geo: upload(geometry(new Float32Array(e.g.p), new Uint32Array(e.g.i), { crease: 30, edge: 0 })),
    })));
  }
  return ENV.get(key);
}

// ---- state --------------------------------------------------------------------------------------
const BOX_IDS = Object.keys(SCENE.boxes);
const S = {
  box: 'outdoor', mount: 'pole', cell: 'holder', lock: true, xray: false, env: true, edges: true, callouts: true,
  explode: 0, lid: 0, section: 0, hover: null, sel: null, isolate: false,
};
let anim = null;          // explode animation
let objs = [];            // what's drawn
const cam = { target: [0, 0, 0], yaw: -0.6, pitch: 0.32, dist: 600 };
const goal = { target: [0, 0, 0], yaw: -0.6, pitch: 0.32, dist: 600 };
let dirty = true;
const redraw = () => { dirty = true; };

const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const ease = (t) => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;

function lidAxis(box) {
  if (box.lid === 'hinge') return [box.dims.hinge_axis[0], box.dims.hinge_axis[1]];
  if (box.lid === 'pelican') return [box.dims.interior[1] / 2 - box.dims.case_out[1] / 2, box.dims.base_depth];
  return null;
}

function rebuild() {
  const box = SCENE.boxes[S.box];
  const W = M.mul(R, M.T(-box.origin[0], -box.origin[1], -box.origin[2]));
  objs = [];
  let id = 1;
  for (const p of box.parts) {
    if (p.variant && p.variant !== S.cell) continue;
    if (p.mount && !p.mount.includes(S.mount)) continue;
    if (p.lock && !S.lock) continue;
    const mat = MATS[p.mat];
    objs.push({ kind: 'part', p, mat, geo: partGeo(p, mat), W, id: id++, label: p.label, model: M.I() });
  }
  if (S.env && S.mount !== 'none') {
    for (const e of envObjs(S.mount, box, S.box)) {
      objs.push({ kind: 'env', p: null, mat: MATS[e.mat], geo: e.geo, W: R, id: id++, label: e.label, note: e.note, model: R });
    }
  }
  if (S.sel && !objs.includes(S.sel)) {
    const same = objs.find((o) => o.p && S.sel.p && o.p.id === S.sel.p.id);
    S.sel = same || null;
  }
  S.hover = null;
  updateModels();
  listParts();
  showInfo();
  redraw();
}

function updateModels() {
  const box = SCENE.boxes[S.box];
  const t = S.explode, ts = S.mount === 'none' ? 0 : smooth(0, 0.45, t), te = smooth(0.2, 1, t);
  const ax = lidAxis(box);
  const lidM = ax && S.lid > 0
    ? M.mul(M.T(0, ax[0], ax[1]), M.mul(M.Rx(S.lid * Math.PI / 180), M.T(0, -ax[0], -ax[1]))) : null;
  for (const o of objs) {
    if (o.kind !== 'part') continue;
    const p = o.p, slide = p.fixed ? 0 : SLIDE * ts;
    let m = M.T(p.ex[0] * te + slide, p.ex[1] * te, p.ex[2] * te);
    if (p.lid && lidM) m = M.mul(m, lidM);
    m = M.mul(m, M.T(p.off[0], p.off[1], p.off[2]));
    o.model = M.mul(o.W, m);
  }
}

// world-space bounds of an object as drawn now, from its mesh's box
function bounds(o) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let k = 0; k < 8; k++) {
    const q = M.xf(o.model, [k & 1 ? o.geo.hi[0] : o.geo.lo[0], k & 2 ? o.geo.hi[1] : o.geo.lo[1], k & 4 ? o.geo.hi[2] : o.geo.lo[2]]);
    for (let i = 0; i < 3; i++) { lo[i] = Math.min(lo[i], q[i]); hi[i] = Math.max(hi[i], q[i]); }
  }
  return { lo, hi };
}
function unionBounds(list) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (const o of list) { const b = bounds(o); for (let i = 0; i < 3; i++) { lo[i] = Math.min(lo[i], b.lo[i]); hi[i] = Math.max(hi[i], b.hi[i]); } }
  return { lo, hi };
}
const partsOnly = () => objs.filter((o) => o.kind === 'part');

// bounds with the explode set to `t` (for fitting the camera to where things will be)
function boundsAt(t) {
  const keep = S.explode; S.explode = t; updateModels();
  const b = unionBounds(partsOnly());
  S.explode = keep; updateModels();
  return b;
}

// ---- camera -----------------------------------------------------------------------------------------
function freeArea() {
  const r = canvas.getBoundingClientRect();
  if (window.innerWidth < 900) return { x0: 0, x1: r.width, y0: 44, y1: r.height - 50 };
  const L = $('#left').getBoundingClientRect(), Rt = $('#right').getBoundingClientRect();
  return { x0: L.right + 8, x1: Rt.left - 8, y0: 56, y1: r.height - 60 };
}
function fit(b, animate = true) {
  const c = V.mul(V.add(b.lo, b.hi), 0.5), rad = V.len(V.sub(b.hi, b.lo)) / 2;
  const r = canvas.getBoundingClientRect(), fa = freeArea();
  const tv = Math.tan(FOV / 2) * (fa.y1 - fa.y0) / r.height, th = Math.tan(FOV / 2) * (fa.x1 - fa.x0) / r.height;
  const half = Math.atan(Math.min(tv, th));
  goal.target = c; goal.dist = rad / Math.sin(half) * 0.92;   // the bounding sphere is generous: its corners seldom all reach the edges
  if (!animate) Object.assign(cam, { target: goal.target.slice(), dist: goal.dist });
  redraw();
}
const VIEWS = { front: [0, 0.02], side: [-Math.PI / 2, 0.02], back: [Math.PI, 0.02], top: [0, 1.5], iso: [-0.62, 0.34] };
function view(name) {
  if (name === 'fit') { fit(unionBounds(partsOnly())); return; }
  const [y, p] = VIEWS[name];
  // turn the short way round
  let dy = y - goal.yaw; dy -= Math.round(dy / (2 * Math.PI)) * 2 * Math.PI;
  goal.yaw += dy; goal.pitch = p;
  fit(unionBounds(partsOnly()));
}
function eye() {
  const cp = Math.cos(cam.pitch);
  return V.add(cam.target, V.mul([Math.sin(cam.yaw) * cp, Math.sin(cam.pitch), Math.cos(cam.yaw) * cp], cam.dist));
}
function matrices() {
  const r = canvas.getBoundingClientRect(), fa = freeArea();
  const e = eye(), up = Math.abs(Math.cos(cam.pitch)) < 1e-3 ? [0, 0, -1] : [0, 1, 0];
  const Vw = M.look(e, cam.target, up);
  const P = M.persp(FOV, r.width / r.height, Math.max(0.5, cam.dist * 0.02), cam.dist * 8 + 4000);
  // shift the image into the space between the panels
  const sx = ((fa.x0 + fa.x1) / 2 - r.width / 2) / (r.width / 2), sy = -((fa.y0 + fa.y1) / 2 - r.height / 2) / (r.height / 2);
  for (const k of [0, 1, 2, 3]) { P[k * 4] += sx * P[k * 4 + 3]; P[k * 4 + 1] += sy * P[k * 4 + 3]; }
  return { VP: M.mul(P, Vw), eye: e };
}
function stepCamera() {
  const k = 0.2; let moving = false;
  const near = (a, b, eps) => Math.abs(a - b) < eps;
  for (const key of ['yaw', 'pitch']) { if (!near(cam[key], goal[key], 1e-4)) { cam[key] += (goal[key] - cam[key]) * k; moving = true; } else cam[key] = goal[key]; }
  if (!near(cam.dist, goal.dist, cam.dist * 1e-4)) { cam.dist += (goal.dist - cam.dist) * k; moving = true; } else cam.dist = goal.dist;
  if (V.len(V.sub(cam.target, goal.target)) > cam.dist * 1e-4) { cam.target = V.lerp(cam.target, goal.target, k); moving = true; } else cam.target = goal.target.slice();
  return moving;
}

// ---- drawing ------------------------------------------------------------------------------------
const KEY = V.norm([-0.48, 0.82, 0.62]), FILL = V.norm([0.75, 0.25, 0.45]), RIM = V.norm([0.2, 0.45, -0.85]);
let clipPlane = [1, 0, 0, 1e9], clipOn = false;

function isXray(o) { return S.xray && o.p && o.p.xray; }
function ghosted(o) { return S.isolate && S.sel && o !== S.sel && o.kind === 'part'; }
function alphaOf(o) {
  if (ghosted(o)) return 0.07;
  if (isXray(o)) return 0.13;
  return o.mat.alpha || 1;
}

function sectionPlane() {
  clipOn = S.section > 0;
  if (!clipOn) return;
  // cut away the left (the antenna side), which faces the default three-quarter view
  const b = unionBounds(partsOnly().filter((o) => !o.p.fixed));
  clipPlane = [-1, 0, 0, -(b.lo[0] + (b.hi[0] - b.lo[0]) * S.section)];
}

function setClip(prog, o) {
  gl.uniform4fv(prog.u.uClip, clipPlane);
  gl.uniform1f(prog.u.uClipOn, clipOn && o.kind === 'part' ? 1 : 0);
}

function draw() {
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const r = canvas.getBoundingClientRect();
  const w = Math.max(1, Math.round(r.width * dpr)), h = Math.max(1, Math.round(r.height * dpr));
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  updateModels();
  sectionPlane();
  const { VP, eye: E } = matrices();

  // the shadow's frustum hugs the box and its mount
  const fb = unionBounds(partsOnly());
  const c = V.mul(V.add(fb.lo, fb.hi), 0.5), rad = V.len(V.sub(fb.hi, fb.lo)) * 0.62 + 40;
  const LVP = M.mul(M.ortho(-rad, rad, -rad, rad, rad * 0.2, rad * 5), M.look(V.add(c, V.mul(KEY, rad * 2.5)), c, [0, 1, 0]));

  gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL);
  gl.bindFramebuffer(gl.FRAMEBUFFER, shadowFbo);
  gl.viewport(0, 0, SHADOW, SHADOW); gl.clear(gl.DEPTH_BUFFER_BIT);
  gl.useProgram(PDEPTH.p); gl.uniformMatrix4fv(PDEPTH.u.uLVP, false, LVP);
  gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(2, 4);
  for (const o of objs) {
    if (alphaOf(o) < 1) continue;
    setClip(PDEPTH, o); gl.uniformMatrix4fv(PDEPTH.u.uModel, false, o.model);
    gl.bindVertexArray(o.geo.vao); gl.drawArrays(gl.TRIANGLES, 0, o.geo.count);
  }

  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  gl.viewport(0, 0, w, h);
  gl.disable(gl.DEPTH_TEST); gl.disable(gl.POLYGON_OFFSET_FILL);
  gl.useProgram(PBG.p); gl.bindVertexArray(null); gl.drawArrays(gl.TRIANGLES, 0, 3);
  gl.enable(gl.DEPTH_TEST); gl.clear(gl.DEPTH_BUFFER_BIT);

  const U = PMAIN.u;
  gl.useProgram(PMAIN.p);
  gl.uniformMatrix4fv(U.uVP, false, VP); gl.uniformMatrix4fv(U.uLVP, false, LVP);
  gl.uniform3fv(U.uEye, E); gl.uniform3fv(U.uKey, KEY); gl.uniform3fv(U.uFill, FILL); gl.uniform3fv(U.uRim, RIM);
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, shadowTex); gl.uniform1i(U.uShadow, 0);
  gl.uniform1f(U.uShadowOn, 1);
  const drawMesh = (o, a) => {
    const m = o.mat;
    gl.uniformMatrix4fv(U.uModel, false, o.model);
    gl.uniform3fv(U.uCol, m.col); gl.uniform3fv(U.uCol2, m.col2);
    gl.uniform1f(U.uRough, m.rough); gl.uniform1f(U.uMetal, m.metal); gl.uniform1f(U.uAlpha, a);
    const hot = o === S.sel ? 1 : o === S.hover ? 0.6 : 0;
    gl.uniform1f(U.uHi, hot);
    gl.uniform1f(U.uCap, clipOn && o.kind === 'part' && !m.noCap && a >= 1 ? 1 : 0);
    setClip(PMAIN, o);
    gl.bindVertexArray(o.geo.vao);
    if (!o.geo.tone) gl.vertexAttrib1f(2, 0);
    gl.drawArrays(gl.TRIANGLES, 0, o.geo.count);
  };
  gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1);
  const trans = [];
  for (const o of objs) { const a = alphaOf(o); if (a < 1) trans.push(o); else drawMesh(o, 1); }
  gl.disable(gl.POLYGON_OFFSET_FILL);

  if (S.edges) {
    gl.useProgram(PLINE.p); gl.uniformMatrix4fv(PLINE.u.uVP, false, VP);
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
    for (const o of objs) {
      if (!o.geo.evao || alphaOf(o) < 1) continue;
      const hot = o === S.sel || o === S.hover;
      gl.uniform4fv(PLINE.u.uLine, hot ? [HL[0] * 0.6, HL[1] * 0.6, 0.9, 0.85] : [0.07, 0.08, 0.09, 0.34]);
      gl.uniformMatrix4fv(PLINE.u.uModel, false, o.model); setClip(PLINE, o);
      gl.bindVertexArray(o.geo.evao); gl.drawArrays(gl.LINES, 0, o.geo.ecount);
    }
    gl.depthMask(true); gl.disable(gl.BLEND);
  }

  if (trans.length) {
    const depth = (o) => { const b = bounds(o); return V.len(V.sub(V.mul(V.add(b.lo, b.hi), 0.5), E)); };
    trans.sort((a, b) => depth(b) - depth(a));
    gl.useProgram(PMAIN.p);
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
    gl.enable(gl.CULL_FACE);
    for (const o of trans) {
      const a = alphaOf(o);
      gl.cullFace(gl.FRONT); drawMesh(o, a);      // far side first, then the near side over it
      gl.cullFace(gl.BACK); drawMesh(o, a);
    }
    gl.disable(gl.CULL_FACE); gl.depthMask(true); gl.disable(gl.BLEND);
  }
  gl.bindVertexArray(null);
  frameVP = VP;
  drawCallouts(VP);
}
let frameVP = null;

function pickAt(px, py) {
  const dpr = canvas.width / canvas.getBoundingClientRect().width;
  pickTarget(canvas.width, canvas.height);
  gl.bindFramebuffer(gl.FRAMEBUFFER, pickFbo);
  gl.viewport(0, 0, canvas.width, canvas.height);
  const x = Math.round(px * dpr), y = canvas.height - 1 - Math.round(py * dpr);
  gl.enable(gl.SCISSOR_TEST); gl.scissor(x, y, 1, 1);
  gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.enable(gl.DEPTH_TEST);
  gl.useProgram(PPICK.p); gl.uniformMatrix4fv(PPICK.u.uVP, false, frameVP || matrices().VP);
  for (const o of objs) {
    if (alphaOf(o) < 1) continue;
    gl.uniform3f(PPICK.u.uId, (o.id & 255) / 255, ((o.id >> 8) & 255) / 255, 0);
    gl.uniformMatrix4fv(PPICK.u.uModel, false, o.model); setClip(PPICK, o);
    gl.bindVertexArray(o.geo.vao); gl.drawArrays(gl.TRIANGLES, 0, o.geo.count);
  }
  const px4 = new Uint8Array(4);
  gl.readPixels(x, y, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px4);
  gl.disable(gl.SCISSOR_TEST); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.bindVertexArray(null);
  const id = px4[0] + (px4[1] << 8);
  return id ? objs.find((o) => o.id === id) || null : null;
}

// ---- callouts: labelled leader lines in two columns, when exploded -----------------------------------
const SVGNS = 'http://www.w3.org/2000/svg';
const callSvg = $('#callouts');
function drawCallouts(VP) {
  callSvg.textContent = '';
  const show = S.callouts ? smooth(0.35, 0.7, S.explode) : 0;
  if (show <= 0) return;
  const r = canvas.getBoundingClientRect(), fa = freeArea();
  const items = [];
  for (const o of objs) {
    if (o.kind !== 'part' || !o.p.callout || ghosted(o)) continue;
    const b = bounds(o), c = M.clip(VP, V.mul(V.add(b.lo, b.hi), 0.5));
    if (c[2] <= 0) continue;
    items.push({ o, x: (c[0] * 0.5 + 0.5) * r.width, y: (0.5 - c[1] * 0.5) * r.height });
  }
  const mid = (fa.x0 + fa.x1) / 2;
  const cols = [items.filter((i) => i.x < mid), items.filter((i) => i.x >= mid)];
  const g = document.createElementNS(SVGNS, 'g'); g.setAttribute('opacity', show.toFixed(3));
  cols.forEach((col, side) => {
    col.sort((a, b) => a.y - b.y);
    const gap = 19, top = fa.y0 + 14, bot = fa.y1 - 10;
    let y = -Infinity;
    for (const it of col) { it.ly = Math.max(it.y, y + gap, top); y = it.ly; }
    let over = y - bot;
    for (let i = col.length - 1; i >= 0 && over > 0; i--) {
      const next = i < col.length - 1 ? col[i + 1].ly - gap : bot;
      col[i].ly = Math.min(col[i].ly, next);
    }
    const colX = side === 0 ? fa.x0 + 16 : fa.x1 - 16;
    for (const it of col) {
      const hot = it.o === S.sel || it.o === S.hover;
      const elbow = side === 0 ? Math.min(it.x - 14, colX + 140) : Math.max(it.x + 14, colX - 140);
      const path = document.createElementNS(SVGNS, 'path');
      path.setAttribute('d', `M${it.x.toFixed(1)},${it.y.toFixed(1)} L${elbow.toFixed(1)},${it.ly.toFixed(1)} L${(side === 0 ? colX + 4 : colX - 4).toFixed(1)},${it.ly.toFixed(1)}`);
      if (hot) path.setAttribute('class', 'hot');
      const dot = document.createElementNS(SVGNS, 'circle');
      dot.setAttribute('cx', it.x.toFixed(1)); dot.setAttribute('cy', it.y.toFixed(1)); dot.setAttribute('r', hot ? 3.2 : 2.4);
      if (hot) dot.setAttribute('class', 'hot');
      const tx = document.createElementNS(SVGNS, 'text');
      tx.setAttribute('x', colX.toFixed(1)); tx.setAttribute('y', (it.ly + 4).toFixed(1));
      tx.setAttribute('text-anchor', side === 0 ? 'start' : 'end');
      tx.textContent = it.o.label;
      if (hot) tx.setAttribute('class', 'hot');
      g.append(path, dot, tx);
    }
  });
  callSvg.append(g);
}

// ---- the panels -------------------------------------------------------------------------------------
function buildMatrix() {
  const mx = $('#matrix');
  mx.append(Object.assign(document.createElement('div'), { className: 'mh' }));
  for (const m of MOUNTS) mx.append(Object.assign(document.createElement('div'), { className: 'mh', textContent: m.head }));
  for (const bid of BOX_IDS) {
    const b = SCENE.boxes[bid];
    mx.append(Object.assign(document.createElement('div'), { className: 'rh', textContent: b.short }));
    for (const m of MOUNTS) {
      const btn = document.createElement('button');
      btn.className = 'cell'; btn.dataset.box = bid; btn.dataset.mount = m.id;
      const checked = m.id !== 'none' && b.checks[m.id];
      btn.title = `${b.label} · ${m.name}` + (m.id === 'none' ? '' : checked ? ' (fit-checked in build.sh)' : ' (no fit check in build.sh)');
      btn.innerHTML = ICONS[m.id] + (m.id === 'none' ? '' : `<span class="dot ${checked ? 'yes' : 'no'}"></span>`);
      btn.addEventListener('click', () => choose(bid, m.id));
      mx.append(btn);
    }
  }
  const lg = document.createElement('div');
  lg.className = 'legend';
  lg.innerHTML = '<span><i style="background:var(--ok)"></i>fit-checked in build.sh</span><span><i style="border:1.5px solid #b4bcc5"></i>no check</span>';
  mx.after(lg);
}

function choose(boxId, mountId, keepCamera = false) {
  const changedMount = mountId !== S.mount;
  S.box = boxId; S.mount = mountId;
  if (changedMount || !keepCamera) S.lock = mountId === 'pole' || mountId === 'wall';
  $('#tLock').checked = S.lock;
  for (const b of document.querySelectorAll('#matrix .cell')) b.setAttribute('aria-pressed', String(b.dataset.box === boxId && b.dataset.mount === mountId));
  const box = SCENE.boxes[boxId], m = MOUNTS.find((x) => x.id === mountId);
  $('#blurb').innerHTML = `<b>${box.label}.</b> ${esc(box.blurb)}`;
  $('#mountblurb').textContent = m.blurb;
  const ch = box.checks[mountId];
  $('#checks').innerHTML = mountId === 'none' ? '' : ch
    ? `Fit-checked in <code>${esc(box.file.split('/')[0])}/build.sh</code>: ${ch.map((c) => `<code>${esc(c)}</code>`).join(' ')}`
    : `<code>${esc(box.file.split('/')[0])}/build.sh</code> has no fit check for this pairing. The box's README says it takes this attachment: the socket is the shared one.`;
  const ax = lidAxis(box);
  $('#lidRow').classList.toggle('disabled', !ax);
  if (!ax) { S.lid = 0; $('#lid').value = 0; }
  $('#lidOut').textContent = !ax ? 'screwed' : S.lid ? `${S.lid}°` : 'shut';
  rebuild();
  if (!keepCamera) fit(boundsAt(Math.max(S.explode, anim ? anim.to : 0)));
  saveHash();
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

function listParts() {
  const ul = $('#parts'); ul.textContent = '';
  const groups = new Map();
  for (const o of objs) {
    const g = o.kind === 'env' ? 'Surroundings' : o.p.group || 'Other';
    if (!groups.has(g)) groups.set(g, []);
    // the env's two wall slabs, the two clamps: one row each kind
    if (o.kind === 'env' && groups.get(g).some((x) => x.label === o.label)) continue;
    groups.get(g).push(o);
  }
  const order = ['Shell', 'Inside', 'Electronics', 'Hardware', 'Outside', 'Mount', 'Surroundings'];
  let n = 0;
  for (const g of order) {
    if (!groups.has(g)) continue;
    ul.append(Object.assign(document.createElement('li'), { className: 'grp', textContent: g }));
    for (const o of groups.get(g)) {
      const li = document.createElement('li');
      li.className = 'item'; li._o = o;
      const tags = [];
      if (o.p && o.p.standin) tags.push('stand-in');
      if (o.kind === 'env') tags.push('illustrative');
      li.innerHTML = `<span class="sw" style="background:${o.mat.hex}"></span><span class="nm">${esc(o.label)}</span>` +
        tags.map((t) => `<span class="tag">${t}</span>`).join('');
      li.addEventListener('mouseenter', () => { S.hover = o; markList(); redraw(); });
      li.addEventListener('mouseleave', () => { if (S.hover === o) { S.hover = null; markList(); redraw(); } });
      li.addEventListener('click', () => select(S.sel === o ? null : o));
      li.addEventListener('dblclick', () => focusOn(o));
      ul.append(li); n++;
    }
  }
  $('#count').textContent = `${partsOnly().length} in view`;
  markList();
}
function markList() {
  for (const li of document.querySelectorAll('#parts li.item')) {
    li.classList.toggle('sel', li._o === S.sel);
    li.classList.toggle('hot', li._o === S.hover);
  }
}
function select(o) {
  S.sel = o; if (!o) S.isolate = false;
  markList(); showInfo(); redraw();
  if (o) { const li = [...document.querySelectorAll('#parts li.item')].find((x) => x._o === o); if (li) li.scrollIntoView({ block: 'nearest' }); }
}
function showInfo() {
  const box = $('#info'), o = S.sel;
  if (!o) { box.hidden = true; return; }
  box.hidden = false;
  const p = o.p;
  const rows = [];
  if (p) {
    rows.push(['Source', `<code>${esc(p.src)}</code>`]);
    rows.push(['Material', esc(o.mat.name || '')]);
    if (p.vol) rows.push(['Printed', `${p.vol.toLocaleString('en')} mm³`]);
    rows.push(['Mesh', `${p.tris.toLocaleString('en')} triangles`]);
  }
  box.innerHTML = `<h3>${esc(o.label)}${p && p.standin ? '<span class="badge">stand-in</span>' : ''}${o.kind === 'env' ? '<span class="badge">illustrative</span>' : ''}</h3>` +
    `<p>${esc(p ? p.note : o.note || '')}</p>` +
    (rows.length ? `<dl>${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>` : '') +
    `<div class="acts"><button class="small" id="iFocus">Focus</button>` +
    (o.kind === 'part' ? `<button class="small${S.isolate ? ' on' : ''}" id="iIso">Isolate</button>` : '') +
    `<button class="small" id="iClose">Close</button></div>`;
  $('#iFocus').onclick = () => focusOn(o);
  if ($('#iIso')) $('#iIso').onclick = () => { S.isolate = !S.isolate; showInfo(); redraw(); };
  $('#iClose').onclick = () => select(null);
}
function focusOn(o) {
  const b = bounds(o), c = V.mul(V.add(b.lo, b.hi), 0.5), rad = V.len(V.sub(b.hi, b.lo)) / 2;
  goal.target = c; goal.dist = Math.max(60, rad / Math.sin(FOV / 2) * 1.3); redraw();
}

function footer() {
  $('#foot').innerHTML =
    `<p><b>Where this is from.</b> rns-gateway is an open design, GPL-3.0, for a small ESP32-S3 + LoRa box. It passes ` +
    `Reticulum traffic between a LoRa radio network and WiFi, and doubles as a free public "phone booth": anyone nearby ` +
    `can join its WiFi and send messages from a web page it serves, with no app or account. It is still a design: ` +
    `nothing here has been printed or built yet, and the firmware so far runs in an emulator. The source, firmware, ` +
    `circuit boards and print files are at ` +
    `<a href="https://github.com/Evan450/rns-gateway" target="_blank" rel="noopener">github.com/Evan450/rns-gateway</a>.</p>` +
    `<p>Every part is OpenSCAD's own render of the module named under <b>Source</b>, placed as the .scad files place it, ` +
    `exported by <code>hardware/renders/build.py</code> with OpenSCAD ${esc(SCENE.openscad)} on ${esc(SCENE.generated)}. Boards are KiCad's 3D export. <i>Stand-ins</i> are bought ` +
    `parts the design hasn't measured yet; the pole, wall and window are only there for scale. Explode directions ` +
    `are chosen for clarity: the box lifts off its tongue, then its parts come out of the front.</p>` +
    `<p><kbd>drag</kbd> orbit · <kbd>right-drag</kbd> pan · <kbd>wheel</kbd> zoom · <kbd>double-click</kbd> focus · ` +
    `<kbd>E</kbd> explode · <kbd>X</kbd> x-ray · <kbd>F</kbd> fit · <kbd>1</kbd>–<kbd>5</kbd> views</p>`;
}

// ---- input ----------------------------------------------------------------------------------------
const pointers = new Map();
let drag = null, pickReq = null, downAt = null;
canvas.addEventListener('contextmenu', (e) => e.preventDefault());
canvas.addEventListener('pointerdown', (e) => {
  canvas.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  drag = { pan: e.button === 2 || e.button === 1 || e.shiftKey, x: e.clientX, y: e.clientY };
  downAt = { x: e.clientX, y: e.clientY, t: performance.now() };
  canvas.classList.add('dragging');
  $('#tip').hidden = true;
});
canvas.addEventListener('pointermove', (e) => {
  const r = canvas.getBoundingClientRect();
  if (!pointers.has(e.pointerId)) {
    pickReq = { x: e.clientX - r.left, y: e.clientY - r.top }; redraw(); return;
  }
  const prev = pointers.get(e.pointerId);
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (pointers.size === 2) {
    const [a, b] = [...pointers.values()];
    const other = [...pointers.entries()].find(([id]) => id !== e.pointerId)[1];
    const d0 = Math.hypot(prev.x - other.x, prev.y - other.y), d1 = Math.hypot(a.x - b.x, a.y - b.y);
    if (d0 > 0) goal.dist = cam.dist = Math.max(20, Math.min(8000, cam.dist * d0 / d1));
    pan((e.clientX - prev.x) / 2, (e.clientY - prev.y) / 2);
  } else if (drag && drag.pan) {
    pan(e.clientX - prev.x, e.clientY - prev.y);
  } else {
    goal.yaw -= (e.clientX - prev.x) * 0.0065;
    goal.pitch = Math.max(-1.52, Math.min(1.52, goal.pitch + (e.clientY - prev.y) * 0.0065));
    cam.yaw = goal.yaw; cam.pitch = goal.pitch;
  }
  redraw();
});
const up = (e) => {
  pointers.delete(e.pointerId);
  if (!pointers.size) { drag = null; canvas.classList.remove('dragging'); }
  if (downAt && Math.hypot(e.clientX - downAt.x, e.clientY - downAt.y) < 4 && performance.now() - downAt.t < 400 && e.button === 0) {
    const r = canvas.getBoundingClientRect();
    const o = pickAt(e.clientX - r.left, e.clientY - r.top);
    select(o);
  }
  downAt = null;
};
canvas.addEventListener('pointerup', up);
canvas.addEventListener('pointercancel', up);
canvas.addEventListener('pointerleave', () => { if (S.hover && !pointers.size) { S.hover = null; markList(); $('#tip').hidden = true; redraw(); } });
canvas.addEventListener('dblclick', (e) => {
  const r = canvas.getBoundingClientRect();
  const o = pickAt(e.clientX - r.left, e.clientY - r.top);
  if (o) focusOn(o);
});
canvas.addEventListener('wheel', (e) => {
  e.preventDefault();
  const k = Math.exp(e.deltaY * (e.deltaMode === 1 ? 0.05 : 0.0015));
  goal.dist = Math.max(20, Math.min(8000, goal.dist * k));
  redraw();
}, { passive: false });
function pan(dx, dy) {
  const r = canvas.getBoundingClientRect();
  const s = 2 * cam.dist * Math.tan(FOV / 2) / r.height;
  const fwd = V.norm(V.sub(cam.target, eye())), right = V.norm(V.cross(fwd, [0, 1, 0])), upv = V.cross(right, fwd);
  const d = V.add(V.mul(right, -dx * s), V.mul(upv, dy * s));
  goal.target = V.add(goal.target, d); cam.target = V.add(cam.target, d);
}

function hoverPick() {
  if (!pickReq || pointers.size) return;
  const { x, y } = pickReq; pickReq = null;
  const o = pickAt(x, y);
  const tip = $('#tip');
  canvas.classList.toggle('over', !!o);
  if (o) { tip.hidden = false; tip.textContent = o.label; tip.style.left = x + 'px'; tip.style.top = y + 'px'; } else tip.hidden = true;
  if (o !== S.hover) { S.hover = o; markList(); dirty = true; }
}

function startExplode(to) {
  anim = { from: S.explode, to, t0: performance.now(), dur: 1100 * Math.max(0.25, Math.abs(to - S.explode)) };
  if (to > S.explode) fit(boundsAt(to)); else fit(boundsAt(0));
  $('#explodeBtn').textContent = to > 0 ? 'Assemble' : 'Explode';
  $('#explodeBtn').classList.toggle('on', to > 0);
}
function stepExplode(now) {
  if (!anim) return false;
  const k = Math.min(1, (now - anim.t0) / anim.dur);
  S.explode = anim.from + (anim.to - anim.from) * ease(k);
  $('#explode').value = Math.round(S.explode * 1000);
  if (k >= 1) { anim = null; saveHash(); }
  return true;
}

function wire() {
  $('#explode').addEventListener('input', (e) => {
    anim = null; S.explode = e.target.value / 1000;
    $('#explodeBtn').textContent = S.explode > 0.5 ? 'Assemble' : 'Explode';
    $('#explodeBtn').classList.toggle('on', S.explode > 0.5);
    redraw();
  });
  $('#explode').addEventListener('change', saveHash);
  $('#explodeBtn').addEventListener('click', () => startExplode((anim ? anim.to : S.explode) > 0.5 ? 0 : 1));
  $('#lid').addEventListener('input', (e) => { S.lid = +e.target.value; $('#lidOut').textContent = S.lid ? `${S.lid}°` : 'shut'; redraw(); });
  $('#section').addEventListener('input', (e) => {
    S.section = e.target.value / 1000 * 0.98;
    $('#sectionOut').textContent = S.section ? `${Math.round(S.section * 100)} %` : 'off';
    redraw();
  });
  for (const b of document.querySelectorAll('#cellSeg button')) {
    b.addEventListener('click', () => { S.cell = b.dataset.v; markSeg(); rebuild(); saveHash(); });
  }
  const tog = (id, key, fn) => $(id).addEventListener('change', (e) => { S[key] = e.target.checked; (fn || redraw)(); });
  tog('#tLock', 'lock', rebuild);
  tog('#tXray', 'xray');
  tog('#tEnv', 'env', rebuild);
  tog('#tEdges', 'edges');
  tog('#tCallouts', 'callouts');
  for (const b of document.querySelectorAll('#views button')) b.addEventListener('click', () => view(b.dataset.view));
  window.addEventListener('keydown', (e) => {
    if (e.target.closest && e.target.closest('input, textarea')) { if (e.target.type !== 'range' && e.target.type !== 'checkbox') return; }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (k === 'e') $('#explodeBtn').click();
    else if (k === 'x') { $('#tXray').click(); }
    else if (k === 'f') view('fit');
    else if ('12345'.includes(k) && k) view(['front', 'side', 'back', 'top', 'iso'][+k - 1]);
    else if (k === 'escape') select(null);
    else return;
    e.preventDefault();
  });
  new ResizeObserver(redraw).observe(canvas);
  window.addEventListener('hashchange', loadHash);
}
function markSeg() { for (const b of document.querySelectorAll('#cellSeg button')) b.setAttribute('aria-checked', String(b.dataset.v === S.cell)); }

function saveHash() {
  const h = `#${S.box}/${S.mount}` + (S.explode > 0.5 ? '/exploded' : '') + (S.cell === 'longlife' ? '/longlife' : '');
  if (location.hash !== h) history.replaceState(null, '', h);
}
function loadHash() {
  const seg = location.hash.slice(1).split('/');
  const b = BOX_IDS.includes(seg[0]) ? seg[0] : S.box, m = MOUNTS.some((x) => x.id === seg[1]) ? seg[1] : S.mount;
  S.cell = seg.includes('longlife') ? 'longlife' : 'holder'; markSeg();
  const ex = seg.includes('exploded') ? 1 : 0;
  if (ex !== S.explode) { S.explode = ex; $('#explode').value = ex * 1000; $('#explodeBtn').textContent = ex ? 'Assemble' : 'Explode'; $('#explodeBtn').classList.toggle('on', !!ex); }
  choose(b, m);
}

// ---- go -----------------------------------------------------------------------------------------
function fail(msg) { const l = $('#loading'); l.textContent = msg; l.classList.add('err'); }
function loop(now) {
  requestAnimationFrame(loop);
  const a = stepExplode(now), c = stepCamera();
  hoverPick();
  if (a || c || dirty) { dirty = false; draw(); }
}
unpack().then((buf) => {
  BUF = buf;
  buildMatrix(); footer(); wire(); markSeg();
  goal.yaw = cam.yaw = VIEWS.iso[0]; goal.pitch = cam.pitch = VIEWS.iso[1];
  loadHash();
  Object.assign(cam, { target: goal.target.slice(), dist: goal.dist });
  requestAnimationFrame(loop);
  setTimeout(() => $('#loading').classList.add('gone'), 60);
  window.__viewer = { S, objs: () => objs, choose, view, startExplode, cam, goal };
}).catch((e) => { console.error(e); fail('Could not unpack the meshes: ' + e.message); });
})();

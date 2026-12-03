import React, { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { BrandMark } from './BrandMark';
import './PixelFooter.css';

const W = 360;
const H = 135;
const HORIZON_Y = 86;

const BAYER = [
  [0, 8, 2, 10],
  [12, 4, 14, 6],
  [3, 11, 1, 9],
  [15, 7, 13, 5],
];

const PALETTES = {
  light: {
    skyStops: [
      [250, 248, 245, 0.0],
      [250, 224, 190, 0.45],
      [244, 178, 130, 0.85],
      [222, 126, 94, 1.0],
      [176, 86, 82, 1.0],
    ],
    sunCore: '#fff6db',
    sunRim: '#ffd48a',
    distantHill: '#8c4952',
    waterBase: '#7d414e',
    waterWarm: '#e08665',
    waterSun: '#ffe5b4',
    ripple: '#f7b288',
    canopy: ['#59160c', '#82240e', '#bd440b', '#e06812', '#f2931d', '#f7be38'],
    barkDark: '#211015',
    barkRim: '#4a2124',
    ground: '#1f1016',
    groundMottle: '#361b22',
    bench: '#170b10',
    benchRim: '#3d1e24',
    parcelMain: '#ba7a43',
    parcelShade: '#825027',
    parcelTape: '#edd0a3',
    lanternGlow: '#ffd166',
    bargeHull: '#26131a',
    bargeContainers: ['#c8562b', '#3b6d8c', '#d99826'],
    bargeLight: '#ffe89e',
    groundLeaves: ['#bd440b', '#e06812', '#f2931d', '#f7be38'],
    particles: ['#e06812', '#f2931d', '#f7be38'],
  },
  dark: {
    skyStops: [
      [14, 19, 31, 0.0],
      [19, 27, 46, 0.45],
      [26, 38, 66, 0.85],
      [33, 49, 84, 1.0],
      [40, 58, 96, 1.0],
    ],
    sunCore: '#e8f0ff',
    sunRim: '#8ca6d6',
    distantHill: '#19243d',
    waterBase: '#141e33',
    waterWarm: '#273b63',
    waterSun: '#c4d8f7',
    ripple: '#4b6699',
    canopy: ['#0d101d', '#161b30', '#212742', '#2f3252', '#403859', '#54415e'],
    barkDark: '#090c14',
    barkRim: '#182033',
    ground: '#080b12',
    groundMottle: '#111826',
    bench: '#06080e',
    benchRim: '#1a2338',
    parcelMain: '#47536e',
    parcelShade: '#2d3547',
    parcelTape: '#7989ab',
    lanternGlow: '#ffd97d',
    bargeHull: '#090d17',
    bargeContainers: ['#314466', '#4a3e66', '#295259'],
    bargeLight: '#ffd97d',
    groundLeaves: ['#161b30', '#212742', '#2f3252', '#403859'],
    particles: ['#ffe28a', '#9ee6ff', '#ffd166'],
  },
};

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function sampleSky(stops, t) {
  const s = Math.max(0, Math.min(1, t)) * (stops.length - 1);
  const i = Math.floor(s);
  const f = s - i;
  const c1 = stops[i];
  const c2 = stops[Math.min(i + 1, stops.length - 1)];
  return [
    Math.round(lerp(c1[0], c2[0], f)),
    Math.round(lerp(c1[1], c2[1], f)),
    Math.round(lerp(c1[2], c2[2], f)),
    lerp(c1[3], c2[3], f),
  ];
}

function px(tCtx, x, y, w, h, col) {
  tCtx.fillStyle = col;
  tCtx.fillRect(Math.floor(x), Math.floor(y), Math.floor(w), Math.floor(h));
}

function hash2(x, y) {
  const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453123;
  return n - Math.floor(n);
}

function getGroundY(x) {
  return Math.round(112 + (x / W) * 5 + Math.sin(x * 0.045) * 0.7);
}

function drawBranch(tCtx, x0, y0, x1, y1, r0, r1, col, rim) {
  const dist = Math.hypot(x1 - x0, y1 - y0);
  const steps = Math.max(1, Math.ceil(dist));
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const bx = Math.round(x0 + (x1 - x0) * t);
    const by = Math.round(y0 + (y1 - y0) * t);
    const rad = Math.max(1, Math.round(r0 + (r1 - r0) * t));
    px(tCtx, bx - Math.floor(rad / 2), by - Math.floor(rad / 2), rad, rad, col);
    if (rim && rad >= 2 && i % 2 === 0) {
      px(tCtx, bx - Math.floor(rad / 2), by + Math.ceil(rad / 2) - 1, rad, 1, rim);
    }
  }
}

function paintFoliageCluster(tCtx, cx, cy, rx, ry, seed, bias, pal) {
  for (let dy = -ry; dy <= ry; dy++) {
    for (let dx = -rx; dx <= rx; dx++) {
      const norm = (dx * dx) / (rx * rx) + (dy * dy) / (ry * ry);
      const n1 = hash2(cx + dx + seed * 13, cy + dy + seed * 7);
      const n2 = hash2(Math.floor((cx + dx) / 2) + seed, Math.floor((cy + dy) / 2));
      const noise = (n1 - 0.5) * 0.5 + (n2 - 0.5) * 0.3;

      if (norm + noise <= 1.0) {
        let idx = 2 + bias;
        if (dx < -rx * 0.25 || dy < -ry * 0.25) idx += 1;
        if (dy > ry * 0.35) idx -= 1;
        if (n1 > 0.72) idx += 1;
        else if (n1 < 0.26) idx -= 1;

        idx = Math.max(0, Math.min(pal.length - 1, idx));
        px(tCtx, cx + dx, cy + dy, 1, 1, pal[idx]);
      }
    }
  }
}

function detectDocumentTheme() {
  if (typeof document === 'undefined') return 'light';
  const el = document.documentElement;
  const bd = document.body;
  const isDark =
    el.getAttribute('data-theme') === 'dark' ||
    el.classList.contains('dark') ||
    (bd && bd.classList.contains('dark'));
  return isDark ? 'dark' : 'light';
}

export function PixelFooter() {
  const { user } = useAuth();
  const canvasRef = useRef(null);
  const footerRef = useRef(null);
  const currentYear = new Date().getFullYear();

  useEffect(() => {
    const canvas = canvasRef.current;
    const footerEl = footerRef.current;
    if (!canvas) return undefined;

    const ctx = canvas.getContext('2d', { alpha: true });
    if (!ctx) return undefined;
    ctx.imageSmoothingEnabled = false;

    const motionQuery =
      typeof window.matchMedia === 'function'
        ? window.matchMedia('(prefers-reduced-motion: reduce)')
        : null;

    const state = {
      theme: detectDocumentTheme(),
      cursorWind: true,
      breeze: 1.0,
      particleCount: 15,
      fps: 12,
      pointer: { x: -999, y: -999, vx: 0, vy: 0, active: false },
      tick: 0,
      bargeX: 152,
      inView: true,
      tabVisible: document.visibilityState === 'visible',
      reducedMotion: Boolean(motionQuery && motionQuery.matches),
    };

    const bgCanvas = document.createElement('canvas');
    bgCanvas.width = W;
    bgCanvas.height = H;
    const bgCtx = bgCanvas.getContext('2d', { alpha: true });
    bgCtx.imageSmoothingEnabled = false;

    const fgCanvas = document.createElement('canvas');
    fgCanvas.width = W;
    fgCanvas.height = H;
    const fgCtx = fgCanvas.getContext('2d', { alpha: true });
    fgCtx.imageSmoothingEnabled = false;

    function rebuildSceneLayers() {
      const P = PALETTES[state.theme];
      bgCtx.clearRect(0, 0, W, H);
      fgCtx.clearRect(0, 0, W, H);

      // 1. Transparent top-fading sky with Bayer 4x4 dithering
      for (let y = 0; y < HORIZON_Y; y++) {
        const t = y / HORIZON_Y;
        const [r, g, b, alpha] = sampleSky(P.skyStops, t);
        if (alpha <= 0.01) continue;

        for (let x = 0; x < W; x++) {
          if (y < 32) {
            const threshold = (BAYER[y & 3][x & 3] + 0.5) / 16;
            if (alpha < threshold) continue;
          }
          bgCtx.fillStyle = `rgba(${r},${g},${b},${alpha.toFixed(3)})`;
          bgCtx.fillRect(x, y, 1, 1);
        }
      }

      // Sun (Evening) or Crescent Moon (Night)
      if (state.theme === 'light') {
        const sx = 118;
        const sy = 83;
        const sr = 12;
        for (let dy = -sr; dy <= HORIZON_Y - sy; dy++) {
          for (let dx = -sr; dx <= sr; dx++) {
            const d = Math.hypot(dx, dy);
            if (d <= sr) {
              px(bgCtx, sx + dx, sy + dy, 1, 1, d > sr - 1.3 ? P.sunRim : P.sunCore);
            }
          }
        }
      } else {
        const mx = 114;
        const my = 46;
        const mr = 7;
        for (let dy = -mr; dy <= mr; dy++) {
          for (let dx = -mr; dx <= mr; dx++) {
            const d1 = Math.hypot(dx, dy);
            const d2 = Math.hypot(dx - 3, dy + 1.5);
            if (d1 <= mr && d2 > mr - 1.2) {
              px(bgCtx, mx + dx, my + dy, 1, 1, P.sunCore);
            }
          }
        }
      }

      // Distant hill silhouette along horizon
      for (let x = 0; x < W; x++) {
        const hillH = Math.max(
          1,
          Math.round(2.5 + Math.sin(x * 0.025) * 2.2 + Math.cos(x * 0.06) * 1.2)
        );
        px(bgCtx, x, HORIZON_Y - hillH, 1, hillH, P.distantHill);
      }

      // 2. Lake water & horizon glow
      px(bgCtx, 0, HORIZON_Y, W, H - HORIZON_Y, P.waterBase);
      for (let y = HORIZON_Y + 2; y <= 114; y++) {
        const dy = (y - 98) / 16;
        const env = Math.max(0, 1 - dy * dy);
        const jitter = Math.round(Math.sin(y * 1.5) * 4);
        const x0 = Math.round(72 - env * 22 + jitter);
        const x1 = Math.round(162 + env * 24 - jitter * 0.6);
        if (x1 > x0) {
          px(bgCtx, x0, y, x1 - x0, 1, P.waterWarm);
        }
      }

      // 3. Full-canopy autumn tree (crown begins ~y=24..26, grounded y=117)
      for (let y = 44; y <= 117; y++) {
        const curve = Math.sin(y * 0.05) * 2;
        const baseFlare = y > 104 ? Math.pow((y - 104) / 13, 1.4) * 5 : 0;
        const xLeft = Math.round(292 + curve - baseFlare * 0.5);
        const width = Math.round(8 + baseFlare);
        px(fgCtx, xLeft, y, width, 1, P.barkDark);
        if (y % 2 === 0) px(fgCtx, xLeft, y, 1, 1, P.barkRim);
      }

      drawBranch(fgCtx, 294, 62, 246, 46, 3, 2, P.barkDark, P.barkRim);
      drawBranch(fgCtx, 246, 46, 214, 52, 2, 1, P.barkDark, null);
      drawBranch(fgCtx, 296, 56, 274, 38, 3, 1, P.barkDark, P.barkRim);
      drawBranch(fgCtx, 298, 60, 336, 46, 3, 1, P.barkDark, null);
      drawBranch(fgCtx, 286, 70, 232, 66, 2, 1, P.barkDark, null);

      const treeClusters = [
        { x: 266, y: 34, rx: 16, ry: 8, b: 1 },
        { x: 292, y: 31, rx: 18, ry: 8, b: 1 },
        { x: 316, y: 35, rx: 15, ry: 8, b: 0 },
        { x: 236, y: 44, rx: 18, ry: 9, b: 2 },
        { x: 264, y: 44, rx: 20, ry: 10, b: 1 },
        { x: 294, y: 44, rx: 20, ry: 10, b: 1 },
        { x: 324, y: 46, rx: 17, ry: 9, b: 0 },
        { x: 216, y: 56, rx: 15, ry: 8, b: 2 },
        { x: 246, y: 58, rx: 18, ry: 9, b: 2 },
        { x: 278, y: 58, rx: 18, ry: 9, b: 1 },
        { x: 312, y: 58, rx: 18, ry: 9, b: 0 },
        { x: 336, y: 60, rx: 13, ry: 8, b: -1 },
        { x: 224, y: 68, rx: 9, ry: 5, b: 2 },
        { x: 256, y: 70, rx: 10, ry: 5, b: 2 },
        { x: 326, y: 71, rx: 10, ry: 5, b: 1 },
      ];
      treeClusters.forEach((c, idx) => {
        paintFoliageCluster(fgCtx, c.x, c.y, c.rx, c.ry, idx + 11, c.b, P.canopy);
      });

      // Water reeds
      [124, 127, 132].forEach((rx, idx) => {
        const topY = 92 + (idx % 2) * 4;
        px(fgCtx, rx, topY, idx === 1 ? 2 : 1, 114 - topY, P.ground);
      });

      // 4. Foreground ground slope
      for (let x = 0; x < W; x++) {
        const gy = getGroundY(x);
        px(fgCtx, x, gy, 1, H - gy, P.ground);
        if (hash2(x, 123) > 0.65) px(fgCtx, x, gy + 3, 2, 1, P.groundMottle);
        if (x % 5 === 0 && hash2(x, 87) > 0.45) px(fgCtx, x, gy - 1, 1, 1, P.ground);
      }

      // 5. Lakeside wooden park bench
      const bx = 46;
      const by = 99;
      const bw = 58;
      px(fgCtx, bx + 4, by, 2, 15, P.bench);
      px(fgCtx, bx + 52, by, 2, 15, P.bench);
      px(fgCtx, bx + 8, by + 9, 2, 6, P.bench);
      px(fgCtx, bx + 48, by + 9, 2, 6, P.bench);
      [1, 5, 9].forEach((dy, idx) => {
        const sw = idx === 2 ? bw + 2 : bw;
        const sx = idx === 2 ? bx - 1 : bx;
        px(fgCtx, sx, by + dy, sw, 2, P.bench);
        px(fgCtx, sx + 1, by + dy, sw - 2, 1, P.benchRim);
      });

      // 6. Stacked taped parcels beside bench
      px(fgCtx, 29, 106, 10, 7, P.parcelMain);
      px(fgCtx, 36, 106, 3, 7, P.parcelShade);
      px(fgCtx, 33, 106, 2, 7, P.parcelTape);
      px(fgCtx, 31, 101, 7, 5, P.parcelMain);
      px(fgCtx, 36, 101, 2, 5, P.parcelShade);
      px(fgCtx, 34, 101, 1, 5, P.parcelTape);

      // Post lantern
      px(fgCtx, 259, 97, 1, 18, P.barkDark);
      px(fgCtx, 257, 97, 5, 1, P.barkDark);
      px(fgCtx, 258, 93, 3, 4, P.lanternGlow);
      px(fgCtx, 257, 92, 5, 1, P.barkDark);

      // Fallen autumn leaf bed
      for (let i = 0; i < 85; i++) {
        const rx =
          i < 50
            ? 258 + Math.floor(hash2(i, 7) * 82)
            : 20 + Math.floor(hash2(i, 13) * 225);
        const ry =
          getGroundY(Math.min(W - 1, rx)) + 1 + Math.floor(hash2(i, 19) * 14);
        if (ry < H - 1) {
          px(fgCtx, rx, ry, i % 3 === 0 ? 2 : 1, 1, P.groundLeaves[i % P.groundLeaves.length]);
        }
      }
    }

    const stars = Array.from({ length: 24 }, (_, i) => ({
      x: Math.floor(hash2(i, 3) * 210) + 12,
      y: Math.floor(hash2(i, 5) * 44) + 26,
      phase: hash2(i, 9) * Math.PI * 2,
    }));

    function spawnParticle(randomY = false) {
      const P = PALETTES[state.theme];
      return {
        x: 210 + Math.random() * 130,
        y: randomY ? 34 + Math.random() * 75 : 34 + Math.random() * 26,
        vx: -0.15 - Math.random() * 0.16,
        vy: 0.18 + Math.random() * 0.18,
        phase: Math.random() * Math.PI * 2,
        freq: 0.05 + Math.random() * 0.03,
        amp: 0.25 + Math.random() * 0.3,
        colorIdx: Math.floor(Math.random() * P.particles.length),
      };
    }

    const particles = Array.from({ length: state.particleCount }, () =>
      spawnParticle(true)
    );

    function drawDynamicWaterAndSky(step, P, advance) {
      if (state.theme === 'dark') {
        stars.forEach((s) => {
          const bright = Math.sin(step * 0.18 + s.phase) > 0.15;
          px(ctx, s.x, s.y, 1, 1, bright ? '#dce8ff' : '#4d5f8a');
        });
        const pulse = step % 6 < 3 ? 1 : 0;
        px(ctx, 256 - pulse, 92, 7 + pulse * 2, 6, 'rgba(255, 217, 125, 0.20)');
      }

      if (advance) {
        state.bargeX += 0.12 * state.breeze;
        if (state.bargeX > W + 12) state.bargeX = -32;
      }

      const bx = Math.round(state.bargeX);
      const by = HORIZON_Y + 2;
      px(ctx, bx, by + 2, 26, 2, P.bargeHull);
      px(ctx, bx + 2, by + 4, 22, 1, P.bargeHull);
      px(ctx, bx + 4, by, 5, 2, P.bargeContainers[0]);
      px(ctx, bx + 10, by, 5, 2, P.bargeContainers[1]);
      px(ctx, bx + 16, by, 4, 2, P.bargeContainers[2]);
      px(ctx, bx + 21, by - 1, 3, 3, P.bargeHull);
      px(ctx, bx + 22, by - 2, 1, 1, P.bargeLight);
      px(ctx, bx - 5, by + 4, 4, 1, P.ripple);

      const refX = 118;
      for (let y = 89; y <= 112; y++) {
        const prog = (y - 89) / 23;
        const hw = Math.round(7 - prog * 3 + Math.sin(y * 0.75 + step * 0.25) * 2);
        const shift = Math.round(Math.cos(y * 0.55 - step * 0.2) * 1.8);
        if (hw > 0) {
          px(ctx, refX - hw + shift, y, hw * 2, 1, P.waterSun);
        }
      }

      [
        { x: 58, y: 94, w: 14, s: 0.15 },
        { x: 80, y: 103, w: 18, s: -0.14 },
        { x: 182, y: 95, w: 20, s: 0.12 },
        { x: 204, y: 105, w: 16, s: -0.13 },
      ].forEach((r, idx) => {
        const dx = Math.round(Math.sin(step * r.s + idx * 1.7) * 2.5);
        px(ctx, r.x + dx, r.y, r.w, 1, P.ripple);
      });
    }

    function drawSeatedPerson(step, windBoost, P) {
      const sx = 86;
      const sy = 90;
      px(ctx, sx + 1, sy, 4, 5, P.bench);
      px(ctx, sx, sy + 1, 6, 4, P.bench);
      px(ctx, sx + 5, sy + 1, 1, 3, P.benchRim);
      px(ctx, sx - 2, sy + 5, 8, 9, P.bench);
      px(ctx, sx - 2, sy + 11, 9, 4, P.bench);
      px(ctx, sx - 1, sy + 15, 2, 9, P.bench);
      px(ctx, sx + 2, sy + 15, 2, 9, P.bench);

      const sway = Math.sin(step * 0.22 * state.breeze) + windBoost * 1.3;
      const drift = Math.round(Math.max(-1, Math.min(2, sway)));
      for (let r = 0; r < 7; r++) {
        const tf = r / 6;
        const hx = sx - 2 - Math.floor(r * 0.3) + Math.round(drift * tf);
        px(ctx, hx, sy + 3 + r, Math.max(1, 3 - Math.floor(r * 0.3)), 1, P.bench);
      }
    }

    function updateAndDrawParticles(P, advance) {
      const spd = state.breeze;
      particles.forEach((pt) => {
        if (advance) {
          pt.phase += pt.freq * spd;
          let vx = (pt.vx + Math.sin(pt.phase) * pt.amp) * spd;
          let vy =
            (state.theme === 'dark'
              ? Math.cos(pt.phase * 0.9) * 0.15
              : pt.vy + Math.cos(pt.phase) * 0.05) * spd;

          if (state.cursorWind && state.pointer.active) {
            const dx = pt.x - state.pointer.x;
            const dy = pt.y - state.pointer.y;
            const dSq = dx * dx + dy * dy;
            const rad = 38;
            if (dSq < rad * rad && dSq > 0.1) {
              const d = Math.sqrt(dSq);
              const f = (1 - d / rad) * 1.4;
              vx += (dx / d) * f + state.pointer.vx * 0.12;
              vy += (dy / d) * f * 0.65 + state.pointer.vy * 0.08;
            }
          }

          pt.x += vx;
          pt.y += vy;

          const gLimit = getGroundY(Math.max(0, Math.min(W - 1, pt.x))) + 2;
          if (pt.y > gLimit || pt.y < 24 || pt.x < -6 || pt.x > W + 6) {
            Object.assign(pt, spawnParticle(false));
          }
        }

        const col = P.particles[pt.colorIdx % P.particles.length];
        const lx = Math.round(pt.x);
        const ly = Math.round(pt.y);

        if (state.theme === 'dark') {
          const blink = Math.sin(pt.phase * 2) > -0.3;
          px(ctx, lx, ly, blink ? 2 : 1, 1, col);
        } else {
          px(ctx, lx, ly, 2, 1, col);
          px(ctx, lx + 1, ly + 1, 1, 1, col);
        }
      });
    }

    function paintFrame(advance) {
      const P = PALETTES[state.theme];
      let personWind = 0;
      if (advance && state.cursorWind && state.pointer.active) {
        const dist = Math.hypot(state.pointer.x - 86, state.pointer.y - 99);
        if (dist < 44) personWind = (1 - dist / 44) * 1.25;
      }

      ctx.imageSmoothingEnabled = false;
      ctx.clearRect(0, 0, W, H);
      ctx.drawImage(bgCanvas, 0, 0);
      drawDynamicWaterAndSky(state.tick, P, advance);
      ctx.drawImage(fgCanvas, 0, 0);
      drawSeatedPerson(state.tick, personWind, P);
      updateAndDrawParticles(P, advance);

      if (advance) {
        state.pointer.vx *= 0.6;
        state.pointer.vy *= 0.6;
      }
    }

    function applyFooterTheme(mode) {
      const normalized = mode === 'dark' ? 'dark' : 'light';
      if (normalized === state.theme) return;
      state.theme = normalized;
      rebuildSceneLayers();
      paintFrame(false);
    }

    rebuildSceneLayers();
    paintFrame(false);

    window.setFooterTheme = applyFooterTheme;

    const mutationObserver = new MutationObserver(() => {
      applyFooterTheme(detectDocumentTheme());
    });
    mutationObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme', 'class'],
    });

    let rafId = null;
    let lastFrameTime = 0;

    const canAnimate = () =>
      !state.reducedMotion && state.inView && state.tabVisible;

    function tick(now) {
      if (!canAnimate()) {
        rafId = null;
        return;
      }
      rafId = requestAnimationFrame(tick);

      const interval = 1000 / state.fps;
      if (now - lastFrameTime < interval) return;
      lastFrameTime = now;
      state.tick += 1;
      paintFrame(true);
    }

    function syncLoop() {
      if (canAnimate()) {
        if (rafId === null) {
          lastFrameTime = performance.now();
          rafId = requestAnimationFrame(tick);
        }
      } else if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
    }

    let intersectionObserver = null;
    if (footerEl && typeof IntersectionObserver !== 'undefined') {
      intersectionObserver = new IntersectionObserver(
        (entries) => {
          if (entries[0]) {
            state.inView = entries[0].isIntersecting;
            syncLoop();
          }
        },
        { threshold: 0.01 }
      );
      intersectionObserver.observe(footerEl);
    }

    const handleVisibilityChange = () => {
      state.tabVisible = document.visibilityState === 'visible';
      syncLoop();
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);

    const handleMotionChange = (e) => {
      state.reducedMotion = e.matches;
      syncLoop();
    };
    if (motionQuery) {
      if (typeof motionQuery.addEventListener === 'function') {
        motionQuery.addEventListener('change', handleMotionChange);
      } else if (typeof motionQuery.addListener === 'function') {
        motionQuery.addListener(handleMotionChange);
      }
    }

    const handleResize = () => {
      ctx.imageSmoothingEnabled = false;
      paintFrame(false);
    };
    window.addEventListener('resize', handleResize);

    function updatePointer(clientX, clientY) {
      const rect = canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const nx = ((clientX - rect.left) / rect.width) * W;
      const ny = ((clientY - rect.top) / rect.height) * H;
      if (state.pointer.active) {
        state.pointer.vx = nx - state.pointer.x;
        state.pointer.vy = ny - state.pointer.y;
      }
      state.pointer.x = nx;
      state.pointer.y = ny;
      state.pointer.active = true;
    }

    const onMouseMove = (e) => updatePointer(e.clientX, e.clientY);
    const onPointerLeave = () => {
      state.pointer.active = false;
    };
    const onTouchStart = (e) => {
      if (e.touches.length) updatePointer(e.touches[0].clientX, e.touches[0].clientY);
    };
    const onTouchMove = (e) => {
      if (e.touches.length) updatePointer(e.touches[0].clientX, e.touches[0].clientY);
    };

    canvas.addEventListener('mousemove', onMouseMove);
    canvas.addEventListener('mouseleave', onPointerLeave);
    canvas.addEventListener('touchstart', onTouchStart, { passive: true });
    canvas.addEventListener('touchmove', onTouchMove, { passive: true });
    canvas.addEventListener('touchend', onPointerLeave);

    syncLoop();

    return () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      mutationObserver.disconnect();
      if (intersectionObserver) intersectionObserver.disconnect();
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      window.removeEventListener('resize', handleResize);
      if (motionQuery) {
        if (typeof motionQuery.removeEventListener === 'function') {
          motionQuery.removeEventListener('change', handleMotionChange);
        } else if (typeof motionQuery.removeListener === 'function') {
          motionQuery.removeListener(handleMotionChange);
        }
      }
      canvas.removeEventListener('mousemove', onMouseMove);
      canvas.removeEventListener('mouseleave', onPointerLeave);
      canvas.removeEventListener('touchstart', onTouchStart);
      canvas.removeEventListener('touchmove', onTouchMove);
      canvas.removeEventListener('touchend', onPointerLeave);
      if (window.setFooterTheme === applyFooterTheme) {
        delete window.setFooterTheme;
      }
    };
  }, []);

  return (
    <footer ref={footerRef} className="pixel-footer">
      <div className="pixel-footer-scene">
        <div className="pixel-footer-mask">
          <canvas
            ref={canvasRef}
            id="seamlessFooterCanvas"
            width={W}
            height={H}
            aria-hidden="true"
            role="presentation"
            className="pixel-footer-canvas"
          />
        </div>
      </div>

      <div className="footer-ground-bar">
        <div className="footer-ground-inner">
          <div className="footer-brand-block">
            <BrandMark size={32} inverted />
            <div className="footer-brand-copy">
              <span className="footer-brand-title">Procurement Portal</span>
              <p className="footer-brand-tagline">
                Internal Purchase Requisitions, Approvals &amp; Receiving · &copy; {currentYear}{' '}
                Procurement Portal
              </p>
            </div>
          </div>

          <nav aria-label="Footer" className="footer-nav">
            {user ? (
              <>
                <Link to="/" className="footer-pill-link">
                  Dashboard
                </Link>
                <Link to="/requisitions" className="footer-pill-link">
                  Requisitions
                </Link>
                <Link to="/alerts" className="footer-pill-link">
                  Overdue Alerts
                </Link>
                {user.role === 'requester' && (
                  <Link to="/requisitions/new" className="footer-pill-link">
                    New Requisition
                  </Link>
                )}
              </>
            ) : (
              <>
                <Link to="/" className="footer-pill-link">
                  Home
                </Link>
                <Link to="/login" className="footer-pill-link">
                  Sign in
                </Link>
              </>
            )}
          </nav>
        </div>
      </div>
    </footer>
  );
}

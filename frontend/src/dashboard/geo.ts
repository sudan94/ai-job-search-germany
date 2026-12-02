import { GERMANY_OUTLINE } from "./germanyOutline";

/** Dashboard colours: orange / blue / grey are colour-blind safe (red / green are not). */
export const LANGUAGE_COLORS = {
  german: "#E0662F",
  english: "#2F6FD6",
  unknown: "#B4B4B4",
} as const;

/** The map's SVG viewBox. */
export const MAP_WIDTH = 300;
export const MAP_HEIGHT = 400;
const PADDING = 12;

/** Equirectangular, with x shrunk by cos(51°) so Germany keeps its shape at its mid-latitude. */
const X_SCALE = Math.cos((51 * Math.PI) / 180);

const xs = GERMANY_OUTLINE.map(([lon]) => lon * X_SCALE);
const ys = GERMANY_OUTLINE.map(([, lat]) => lat);
const minX = Math.min(...xs);
const maxX = Math.max(...xs);
const minY = Math.min(...ys);
const maxY = Math.max(...ys);
const scale = Math.min(
  (MAP_WIDTH - 2 * PADDING) / (maxX - minX),
  (MAP_HEIGHT - 2 * PADDING) / (maxY - minY),
);
// Centre the outline in the viewBox.
const offsetX = (MAP_WIDTH - (maxX - minX) * scale) / 2;
const offsetY = (MAP_HEIGHT - (maxY - minY) * scale) / 2;

/** [lon, lat] -> SVG [x, y] inside the 300×400 viewBox (north up). */
export function project(lon: number, lat: number): [number, number] {
  return [offsetX + (lon * X_SCALE - minX) * scale, offsetY + (maxY - lat) * scale];
}

/** The outline as an SVG path. */
export const GERMANY_PATH =
  GERMANY_OUTLINE.map(([lon, lat], i) => {
    const [x, y] = project(lon, lat);
    return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
  }).join("") + "Z";

export const DOT_RADIUS = 2.1;

/** n dot centres on a golden-angle spiral around (cx, cy), densest in the middle. */
export function dotPositions(cx: number, cy: number, n: number): [number, number][] {
  const points: [number, number][] = [];
  for (let i = 0; i < n; i++) {
    const r = 2.2 * Math.sqrt(i + 1);
    const angle = i * 2.4;
    points.push([cx + r * Math.cos(angle), cy + r * Math.sin(angle)]);
  }
  return points;
}

/** A small seeded PRNG (mulberry32), so a city's dot order is the same on every load. */
function seededRandom(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hashString(text: string): number {
  let hash = 2166136261;
  for (let i = 0; i < text.length; i++) {
    hash = Math.imul(hash ^ text.charCodeAt(i), 16777619);
  }
  return hash >>> 0;
}

/** Fisher–Yates shuffle of a copy, seeded by `key`. */
export function seededShuffle<T>(items: T[], key: string): T[] {
  const random = seededRandom(hashString(key));
  const copy = [...items];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

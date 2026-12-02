import { useMemo } from "react";

import type { BarrierCity } from "../types";
import {
  DOT_RADIUS,
  GERMANY_PATH,
  LANGUAGE_COLORS,
  MAP_HEIGHT,
  MAP_WIDTH,
  dotPositions,
  project,
  seededShuffle,
} from "./geo";

type Kind = keyof typeof LANGUAGE_COLORS;

interface Props {
  cities: BarrierCity[];
  width?: number;
}

/** Germany with one dot per job, spiralled around its city. */
export default function GermanyMap({ cities, width = 300 }: Props) {
  const clusters = useMemo(
    () =>
      // Biggest first, so small neighbouring clusters are drawn on top and stay visible.
      [...cities]
        .sort((a, b) => b.german + b.english + b.unknown - (a.german + a.english + a.unknown))
        .map((city) => {
          const kinds: Kind[] = [
            ...Array<Kind>(city.german).fill("german"),
            ...Array<Kind>(city.english).fill("english"),
            ...Array<Kind>(city.unknown).fill("unknown"),
          ];
          const order = seededShuffle(kinds, city.city);
          const [cx, cy] = project(city.lon, city.lat);
          const points = dotPositions(cx, cy, order.length);
          return { city, dots: order.map((kind, i) => ({ kind, x: points[i][0], y: points[i][1] })) };
        }),
    [cities],
  );

  return (
    <svg
      viewBox={`0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`}
      width={width}
      height={(width * MAP_HEIGHT) / MAP_WIDTH}
      role="img"
      aria-label="Map of Germany with one dot per job"
      style={{ display: "block" }}
    >
      <path d={GERMANY_PATH} fill="#f1efe9" stroke="#b9b4a8" strokeWidth={1.2} strokeLinejoin="round" />
      {clusters.map(({ city, dots }) => (
        <g key={city.city}>
          <title>
            {`${city.city}: ${city.german} German required, ${city.english} English OK, ${city.unknown} unknown`}
          </title>
          {dots.map((dot, i) => (
            <circle
              key={i}
              cx={dot.x.toFixed(1)}
              cy={dot.y.toFixed(1)}
              r={DOT_RADIUS}
              fill={LANGUAGE_COLORS[dot.kind]}
              fillOpacity={0.85}
            />
          ))}
        </g>
      ))}
    </svg>
  );
}

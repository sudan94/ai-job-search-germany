import { Box, Typography } from "@mui/material";

import type { BarrierCity } from "../types";
import { LANGUAGE_COLORS } from "./geo";

const TOP = 8;
const BAR_HEIGHT = 10;

interface Props {
  cities: BarrierCity[];
}

/** "{pct}%" German required among the city's decided jobs, or "—" when none were decided. */
function germanPct(city: BarrierCity): string {
  const decided = city.german + city.english;
  return decided ? `${Math.round((100 * city.german) / decided)}%` : "—";
}

/** Top cities by job count: a stacked German / English / unknown bar and the % German required. */
export default function CityBars({ cities }: Props) {
  const rows = [...cities]
    .sort((a, b) => b.german + b.english + b.unknown - (a.german + a.english + a.unknown))
    .slice(0, TOP);

  if (rows.length === 0) {
    return (
      <Typography variant="body2" color="text.secondary">
        No jobs with a city yet.
      </Typography>
    );
  }

  return (
    <Box>
      {rows.map((city) => {
        const total = city.german + city.english + city.unknown;
        const segments = [
          { kind: "german" as const, value: city.german },
          { kind: "english" as const, value: city.english },
          { kind: "unknown" as const, value: city.unknown },
        ];
        let x = 0;
        return (
          <Box
            key={city.city}
            title={`${city.city}: ${total} jobs · ${city.german} German required, ${city.english} English OK, ${city.unknown} unknown`}
            sx={{ display: "flex", alignItems: "center", gap: 1, my: 0.75, fontSize: 12 }}
          >
            <Box component="span" sx={{ width: 120, flexShrink: 0, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
              {city.city}
            </Box>
            <Box sx={{ flex: 1, minWidth: 0, borderRadius: `${BAR_HEIGHT / 2}px`, overflow: "hidden", lineHeight: 0 }}>
              <svg width="100%" height={BAR_HEIGHT} viewBox={`0 0 100 ${BAR_HEIGHT}`} preserveAspectRatio="none">
                {segments.map(({ kind, value }) => {
                  const width = total ? (100 * value) / total : 0;
                  const rect = <rect key={kind} x={x} y={0} width={width} height={BAR_HEIGHT} fill={LANGUAGE_COLORS[kind]} />;
                  x += width;
                  return rect;
                })}
              </svg>
            </Box>
            <Box component="span" sx={{ width: 34, flexShrink: 0, textAlign: "right", color: "text.secondary" }}>
              {germanPct(city)}
            </Box>
            <Box component="span" sx={{ width: 56, flexShrink: 0, textAlign: "right", color: "text.disabled" }}>
              {total} jobs
            </Box>
          </Box>
        );
      })}
    </Box>
  );
}

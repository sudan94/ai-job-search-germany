import { useEffect, useState } from "react";
import { Alert, Box, CircularProgress, Paper, Typography } from "@mui/material";

import { api } from "../api";
import type { Barrier, BarrierSource } from "../types";
import CityBars from "../dashboard/CityBars";
import GermanyMap from "../dashboard/GermanyMap";
import { LANGUAGE_COLORS } from "../dashboard/geo";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Readable names for the backend's source keys; JSearch publishers come through as given. */
const SOURCE_LABELS: Record<string, string> = {
  arbeitsagentur: "Bundesagentur für Arbeit",
  arbeitnow: "Arbeitnow",
  greenhouse: "Greenhouse",
  ashby: "Ashby",
  jsearch: "JSearch",
  lever: "Lever",
  adzuna: "Adzuna",
};

/** "2026-09-29T08:12:00" (UTC when zone-less) -> "29 Sep 2026"; null -> "—". */
function formatDate(value: string | null): string {
  if (!value) return "—";
  const zoned = /Z$|[+-]\d\d:?\d\d$/.test(value) ? value : `${value}Z`;
  const date = new Date(zoned);
  if (Number.isNaN(date.getTime())) return "—";
  return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}`;
}

/**
 * Evidence is a cut-out snippet that may start or end mid-word, so mark it with "…".
 * A snippet that already ends a sentence gets no trailing "…" (no "….").
 */
function quoteText(text: string): string {
  const tail = /[.!?]$/.test(text) ? "" : "…";
  return `“…${text}${tail}”`;
}

function sourceNames(sources: BarrierSource[]): string {
  return sources.length ? sources.map((s) => SOURCE_LABELS[s.name] ?? s.name).join(", ") : "—";
}

function Dot({ color }: { color: string }) {
  return (
    <Box
      component="span"
      sx={{ display: "inline-block", width: 10, height: 10, borderRadius: "50%", bgcolor: color, flexShrink: 0 }}
    />
  );
}

function Tile({ value, label, color }: { value: number; label: string; color?: string }) {
  return (
    <Box sx={{ flex: 1, minWidth: 140, px: 1.75, py: 1.5, border: "1px solid #e4e1da", borderRadius: "10px" }}>
      <Typography sx={{ fontSize: 24, fontWeight: 600, lineHeight: 1.2 }}>{value}</Typography>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, fontSize: 12, color: "#666" }}>
        {color && <Dot color={color} />}
        {label}
      </Box>
    </Box>
  );
}

function SectionTitle({ children }: { children: string }) {
  return <Typography sx={{ fontSize: 13, fontWeight: 600, mb: 0.75 }}>{children}</Typography>;
}

/** `refreshKey` changes when a run finishes, so the numbers reload. */
export default function DashboardPage({ refreshKey }: { refreshKey: number }) {
  const [data, setData] = useState<Barrier | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // A reload started by a newer refreshKey wins; a stale response is dropped.
    let ignore = false;
    setError(null);
    api
      .barrier()
      .then((loaded) => {
        if (ignore) return;
        setData(loaded);
        setError(null);
      })
      .catch((err: Error) => {
        if (!ignore) setError(err.message);
      });
    return () => {
      ignore = true;
    };
  }, [refreshKey]);

  if (error) return <Alert severity="error">Could not load the dashboard: {error}</Alert>;
  if (!data) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  const pct = data.german_share === null ? "—" : `${Math.round(data.german_share * 100)}%`;
  const dateRange =
    data.first_seen_min || data.first_seen_max
      ? `${formatDate(data.first_seen_min)} – ${formatDate(data.first_seen_max)}`
      : "—";

  return (
    <Paper
      variant="outlined"
      sx={{ maxWidth: 980, mx: "auto", p: { xs: 2, sm: 3 }, color: "#1d1d1d", borderColor: "#e4e1da" }}
    >
      <Typography sx={{ fontSize: 12, color: "#888", letterSpacing: "0.04em", textTransform: "uppercase" }}>
        German language barrier · {dateRange}
      </Typography>
      <Typography component="h1" sx={{ fontSize: 30, fontWeight: 650, lineHeight: 1.15, mt: 0.75, mb: 2 }}>
        <Box component="span" sx={{ color: LANGUAGE_COLORS.german }}>
          {pct}
        </Box>{" "}
        of jobs in my search require fluent German
      </Typography>

      <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1.25, mb: 2.5 }}>
        <Tile value={data.total} label="Jobs analysed" />
        <Tile value={data.german} label="German required" color={LANGUAGE_COLORS.german} />
        <Tile value={data.english} label="English OK" color={LANGUAGE_COLORS.english} />
        <Tile value={data.unknown} label="Unknown" color={LANGUAGE_COLORS.unknown} />
      </Box>

      <Box sx={{ display: "flex", flexWrap: "wrap", gap: 3, alignItems: "flex-start" }}>
        <Box sx={{ width: 300, flexShrink: 0 }}>
          <GermanyMap cities={data.cities} />
          <Box sx={{ display: "flex", gap: 2, fontSize: 12, color: "#444", mt: 0.75 }}>
            {(
              [
                ["German required", LANGUAGE_COLORS.german],
                ["English OK", LANGUAGE_COLORS.english],
                ["Unknown", LANGUAGE_COLORS.unknown],
              ] as const
            ).map(([label, color]) => (
              <Box key={label} sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
                <Dot color={color} />
                {label}
              </Box>
            ))}
          </Box>
          <Typography sx={{ fontSize: 12, color: "#888", mt: 0.75 }}>
            {data.no_city} jobs without a city (remote or nationwide)
          </Typography>
        </Box>

        <Box sx={{ flex: 1, minWidth: 280 }}>
          <SectionTitle>By city</SectionTitle>
          <CityBars cities={data.cities} />

          <Box sx={{ mt: 2.5 }}>
            <SectionTitle>What the postings say</SectionTitle>
            {data.quotes.length === 0 && (
              <Typography sx={{ fontSize: 12, color: "#888" }}>No quotes yet.</Typography>
            )}
            {data.quotes.map((quote, i) => (
              <Box
                key={i}
                sx={{ borderLeft: `3px solid ${LANGUAGE_COLORS.german}`, px: 1, py: 0.25, my: 1, fontSize: 12 }}
              >
                <Box sx={{ color: "#444" }}>{quoteText(quote.text)}</Box>
                <Box sx={{ color: "#999", fontSize: 11, mt: 0.25 }}>
                  — {quote.title}, {quote.company}
                </Box>
              </Box>
            ))}
          </Box>
        </Box>
      </Box>

      <Typography sx={{ fontSize: 11, color: "#999", mt: 2 }}>
        Source: {data.total} postings from {sourceNames(data.sources)}, {dateRange}. Only roles matching my title
        filter. German requirement detected from the posting text (phrase rules + AI review).
      </Typography>
    </Paper>
  );
}

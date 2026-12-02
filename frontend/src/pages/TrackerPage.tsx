import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Box,
  Chip,
  LinearProgress,
  Paper,
  Stack,
  Typography,
} from "@mui/material";

import { api } from "../api";
import { STATUS_LABELS, type Job, type Stats, type Status } from "../types";
import { scoreColor } from "../theme";
import { daysSince } from "../dates";
import JobDrawer from "../components/JobDrawer";
import PageHeader from "../components/PageHeader";

/** The statuses that make up an application's life after triage. */
const COLUMNS: Status[] = ["applied", "rejected"];

interface Props {
  refreshKey: number;
}

function JobCard({
  job,
  passMark,
  onOpen,
}: {
  job: Job;
  passMark: number;
  onOpen: () => void;
}) {
  const application = job.application;
  const appliedAgo = daysSince(application.applied_date);

  return (
    <Paper
      variant="outlined"
      draggable
      onDragStart={(event) => {
        event.dataTransfer.setData("text/plain", String(job.id));
        event.dataTransfer.effectAllowed = "move";
      }}
      onClick={onOpen}
      sx={{
        p: 1.5,
        cursor: "grab",
        "&:hover": { bgcolor: "action.hover" },
      }}
    >
      <Stack direction="row" spacing={1} alignItems="flex-start">
        <Box sx={{ flexGrow: 1, minWidth: 0 }}>
          <Typography variant="body2" fontWeight={600} noWrap title={job.title}>
            {job.title}
          </Typography>
          <Typography variant="caption" color="text.secondary" noWrap component="div">
            {job.company || "Unnamed company"}
            {job.location ? ` · ${job.location}` : ""}
          </Typography>
        </Box>
        {job.analysis?.score !== null && job.analysis?.score !== undefined && (
          <Chip size="small" label={job.analysis.score} color={scoreColor(job.analysis.score, passMark)} />
        )}
      </Stack>
      {appliedAgo !== null && (
        <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
          Applied {appliedAgo === 0 ? "today" : `${appliedAgo}d ago`}
        </Typography>
      )}
    </Paper>
  );
}

export default function TrackerPage({ refreshKey }: Props) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [dropTarget, setDropTarget] = useState<Status | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [list, statsResult] = await Promise.all([
        api.jobs({
          status: COLUMNS,
          sort: "status_changed_at",
          order: "desc",
          limit: 500,
        }),
        api.stats(),
      ]);
      setJobs(list.items);
      setStats(statsResult);
    } catch (loadError) {
      setError((loadError as Error).message);
    } finally {
      setLoading(false);
    }
  }, [refreshKey]);

  useEffect(() => {
    load();
  }, [load]);

  const byStatus = useMemo(() => {
    const groups: Record<string, Job[]> = {};
    COLUMNS.forEach((status) => (groups[status] = []));
    jobs.forEach((job) => groups[job.application.status]?.push(job));
    return groups;
  }, [jobs]);

  const move = async (jobId: number, status: Status) => {
    const job = jobs.find((item) => item.id === jobId);
    if (!job || job.application.status === status) return;
    // Optimistic: the card moves now, and a failed call puts it back on reload.
    setJobs((current) =>
      current.map((item) =>
        item.id === jobId ? { ...item, application: { ...item.application, status } } : item,
      ),
    );
    try {
      await api.setStatus(jobId, status);
    } catch (moveError) {
      setError((moveError as Error).message);
    }
    load();
  };

  const passMark = stats?.min_score ?? 65;

  return (
    <Stack spacing={3}>
      <PageHeader title="Tracker" />

      {error && <Alert severity="error">{error}</Alert>}
      {loading && <LinearProgress />}

      {jobs.length === 0 ? (
        !loading && (
          <Paper variant="outlined" sx={{ py: 6, textAlign: "center" }}>
            <Typography color="text.secondary">No applications yet</Typography>
          </Paper>
        )
      ) : (
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: { xs: "1fr", md: `repeat(${COLUMNS.length}, minmax(0, 1fr))` },
            gap: 2,
            alignItems: "start",
          }}
        >
          {COLUMNS.map((status) => {
            const items = byStatus[status] ?? [];
            return (
              <Paper
                key={status}
                variant="outlined"
                onDragOver={(event) => {
                  event.preventDefault();
                  setDropTarget(status);
                }}
                onDragLeave={() => setDropTarget(null)}
                onDrop={(event) => {
                  event.preventDefault();
                  setDropTarget(null);
                  const id = Number(event.dataTransfer.getData("text/plain"));
                  if (id) move(id, status);
                }}
                sx={{
                  p: 1.5,
                  minHeight: 240,
                  bgcolor: dropTarget === status ? "action.selected" : "grey.50",
                  transition: "background-color 120ms",
                }}
              >
                <Stack direction="row" alignItems="baseline" spacing={1} sx={{ mb: 1.5 }}>
                  <Typography variant="subtitle1" fontWeight={600}>
                    {STATUS_LABELS[status]}
                  </Typography>
                  <Typography variant="body2" color="text.secondary">
                    {items.length}
                  </Typography>
                </Stack>
                <Stack spacing={1}>
                  {items.map((job) => (
                    <JobCard key={job.id} job={job} passMark={passMark} onOpen={() => setSelected(job.id)} />
                  ))}
                  {!loading && items.length === 0 && (
                    <Typography variant="body2" color="text.secondary" sx={{ py: 2, textAlign: "center" }}>
                      None
                    </Typography>
                  )}
                </Stack>
              </Paper>
            );
          })}
        </Box>
      )}

      <JobDrawer
        jobId={selected}
        onClose={() => setSelected(null)}
        onChanged={load}
        llmEnabled={stats?.llm_enabled ?? false}
        passMark={passMark}
      />
    </Stack>
  );
}

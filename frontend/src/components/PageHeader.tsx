import type { ReactNode } from "react";
import { Stack, Typography } from "@mui/material";

/** Page title on the left, the page's main action on the right. */
export default function PageHeader({ title, action }: { title: string; action?: ReactNode }) {
  return (
    <Stack direction="row" alignItems="center" spacing={2} sx={{ minHeight: 40 }}>
      <Typography variant="h5" component="h1" sx={{ flexGrow: 1 }}>
        {title}
      </Typography>
      {action}
    </Stack>
  );
}

"use client";

import { useState } from "react";

import { ACTION_LABELS, ACTOR_LABELS } from "@/components/dashboard/ActivityFeed";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { useActivity, useJobRuns } from "@/hooks/useAccount";

const PAGE_SIZE = 50;

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function HistoryView() {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const activity = useActivity(query, offset);
  const jobs = useJobRuns();
  const total = activity.data?.total ?? 0;

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <h1 className="text-xl font-semibold">History</h1>
      <Card title="Activity" titleId="history-title">
        <input
          type="search"
          aria-label="Search history"
          placeholder="Search"
          maxLength={100}
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            setOffset(0);
          }}
          className="mb-2 min-h-11 w-full rounded-md border border-border bg-background px-3 text-base"
        />
        {activity.error ? (
          <p role="alert" className="text-sm text-critical">
            {activity.error.message}
          </p>
        ) : null}
        {activity.data?.items.length === 0 ? <EmptyState message="Nothing found." /> : null}
        <ul className="flex flex-col divide-y divide-border">
          {activity.data?.items.map((entry) => (
            <li key={entry.id} className="py-2 text-sm">
              <p className="break-words">
                <span className="font-medium">{ACTOR_LABELS[entry.actor] ?? entry.actor}:</span>{" "}
                {ACTION_LABELS[entry.action] ?? entry.action}
                {typeof entry.details.title === "string" ? ` “${entry.details.title}”` : ""}
              </p>
              <p className="text-xs text-muted">{dateTime.format(new Date(entry.created_at))}</p>
            </li>
          ))}
        </ul>
        {total > PAGE_SIZE ? (
          <div className="mt-3 flex gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset(offset - PAGE_SIZE)}
              className="min-h-11 rounded-md border border-border px-4 text-sm disabled:opacity-60"
            >
              Newer
            </button>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= total}
              onClick={() => setOffset(offset + PAGE_SIZE)}
              className="min-h-11 rounded-md border border-border px-4 text-sm disabled:opacity-60"
            >
              Older
            </button>
          </div>
        ) : null}
      </Card>
      <Card title="Scheduled jobs" titleId="job-runs-title">
        {jobs.data?.items.length === 0 ? <EmptyState message="No job has run yet." /> : null}
        <ul className="flex flex-col gap-1 text-sm">
          {jobs.data?.items.map((run) => (
            <li key={run.job_name} className="flex flex-wrap justify-between gap-2">
              <span>{run.job_name}</span>
              <span className="text-muted">
                {run.status} · {dateTime.format(new Date(run.started_at))}
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

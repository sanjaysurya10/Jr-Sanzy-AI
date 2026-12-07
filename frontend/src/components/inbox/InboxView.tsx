"use client";

import Link from "next/link";

import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { useEmailItems, useGmailStatus, useSyncEmail } from "@/hooks/useEmail";
import type { EmailItemRead } from "@/lib/api/types";
import { formatDue } from "@/lib/format";

const CATEGORY_LABELS: Record<EmailItemRead["category"], string> = {
  job_opportunity: "Job",
  interview: "Interview",
  deadline: "Deadline",
  other: "Other",
};

function EmailRow({ item }: { item: EmailItemRead }) {
  return (
    <li className="py-3">
      <div className="flex items-start justify-between gap-3">
        <p className="min-w-0 break-words font-medium">{item.subject || "(no subject)"}</p>
        <span className="shrink-0 rounded-md bg-accent-soft px-2 text-sm font-semibold">
          {item.relevance}
        </span>
      </div>
      <p className="break-words text-xs text-muted">
        {item.sender} · {formatDue(item.received_at)} · {CATEGORY_LABELS[item.category]}
        {item.triage_status === "scored" ? "" : " · rules only"}
        {item.user_label ? ` · ${item.user_label}` : ""}
      </p>
      {item.snippet ? <p className="mt-1 break-words text-sm">{item.snippet}</p> : null}
      {item.reasons.length > 0 ? (
        <p className="mt-1 text-xs text-muted">{item.reasons.join("; ")}</p>
      ) : null}
    </li>
  );
}

export function InboxView() {
  const emails = useEmailItems();
  const gmail = useGmailStatus();
  const sync = useSyncEmail();
  const isConnected = gmail.data?.status === "connected";
  const errorMessage = emails.error?.message ?? sync.error?.message ?? null;

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <h1 className="text-xl font-semibold">Inbox</h1>
      {gmail.data && !isConnected ? (
        <p className="text-sm text-muted">
          Gmail is not connected.{" "}
          <Link href="/settings" className="font-medium text-accent underline">
            Open Settings
          </Link>
        </p>
      ) : null}
      <Card
        title="Job emails"
        titleId="inbox-title"
        action={
          isConnected ? (
            <button
              type="button"
              onClick={() => sync.mutate()}
              disabled={sync.isPending}
              className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
            >
              {sync.isPending ? "Checking…" : "Check now"}
            </button>
          ) : null
        }
      >
        {sync.data ? (
          <p role="status" className="text-sm text-ok">
            {sync.data.stored} new, {sync.data.decisions} waiting for approval.
          </p>
        ) : null}
        {errorMessage !== null ? (
          <p role="alert" className="text-sm text-critical">
            {errorMessage}
          </p>
        ) : null}
        {emails.data?.items.length === 0 ? <EmptyState message="No job emails yet." /> : null}
        <ul className="divide-y divide-border">
          {emails.data?.items.map((item) => <EmailRow key={item.id} item={item} />)}
        </ul>
      </Card>
    </div>
  );
}

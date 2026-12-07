"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { useDecide, useDecisions } from "@/hooks/useDecisions";
import { PRIORITY_LABELS, PRIORITY_ORDER } from "@/lib/api/types";
import type { DecisionRead, TaskPriority } from "@/lib/api/types";
import { formatDue, fromDateTimeLocalValue, toDateTimeLocalValue } from "@/lib/format";

const INPUT_CLASS =
  "min-h-11 w-full min-w-0 rounded-md border border-border bg-background px-3 text-base";
const SECONDARY_CLASS = "min-h-11 rounded-md border border-border px-4 text-sm font-medium";

function PendingDecision({ decision }: { decision: DecisionRead }) {
  const [isEditing, setIsEditing] = useState(false);
  const [title, setTitle] = useState(decision.payload.title);
  const [priority, setPriority] = useState<TaskPriority>(decision.payload.priority ?? "normal");
  const [due, setDue] = useState(toDateTimeLocalValue(decision.payload.due_at ?? null));
  const decide = useDecide();

  function handleApprove(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    decide.mutate({
      id: decision.id,
      action: "approve",
      payload: { title: title.trim(), priority, due_at: fromDateTimeLocalValue(due) },
    });
  }

  return (
    <li className="py-3">
      <form onSubmit={handleApprove} className="flex flex-col gap-2">
        {isEditing ? (
          <>
            <label className="text-xs text-muted">
              Task title
              <input
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                maxLength={200}
                required
                className={INPUT_CLASS}
              />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-xs text-muted">
                Priority
                <select
                  value={priority}
                  onChange={(event) => setPriority(event.target.value as TaskPriority)}
                  className={INPUT_CLASS}
                >
                  {PRIORITY_ORDER.map((value) => (
                    <option key={value} value={value}>
                      {PRIORITY_LABELS[value]}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-xs text-muted">
                Due
                <input
                  type="datetime-local"
                  value={due}
                  onChange={(event) => setDue(event.target.value)}
                  className={INPUT_CLASS}
                />
              </label>
            </div>
          </>
        ) : (
          <p className="break-words font-medium">{title}</p>
        )}
        <p className="text-xs text-muted">
          Add as a {PRIORITY_LABELS[priority].toLowerCase()} priority task · {decision.rationale} ·
          expires {formatDue(decision.expires_at)}
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="submit"
            disabled={decide.isPending || title.trim() === ""}
            className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
          >
            Approve
          </button>
          {isEditing ? null : (
            <button type="button" onClick={() => setIsEditing(true)} className={SECONDARY_CLASS}>
              Edit
            </button>
          )}
          <button
            type="button"
            disabled={decide.isPending}
            onClick={() => decide.mutate({ id: decision.id, action: "reject" })}
            className={`${SECONDARY_CLASS} text-critical`}
          >
            Reject
          </button>
        </div>
      </form>
      {decide.error ? (
        <p role="alert" className="mt-1 text-sm text-critical">
          {decide.error.message}
        </p>
      ) : null}
    </li>
  );
}

export function DecisionsView() {
  const { data, isPending, error } = useDecisions();
  const waiting = data?.items.filter((decision) => decision.status === "pending") ?? [];
  const past = data?.items.filter((decision) => decision.status !== "pending") ?? [];

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <h1 className="text-xl font-semibold">Decisions</h1>
      {error ? (
        <p role="alert" className="text-sm text-critical">
          {error.message}
        </p>
      ) : null}
      <Card title="Waiting for you" titleId="decisions-pending-title">
        {isPending ? (
          <p role="status" className="text-sm text-muted">
            Loading…
          </p>
        ) : null}
        {data && waiting.length === 0 ? (
          <EmptyState message="Nothing waiting for your approval." />
        ) : null}
        <ul className="divide-y divide-border">
          {waiting.map((decision) => (
            <PendingDecision key={decision.id} decision={decision} />
          ))}
        </ul>
      </Card>
      {past.length > 0 ? (
        <Card title="Past" titleId="decisions-past-title">
          <ul className="divide-y divide-border">
            {past.map((decision) => (
              <li key={decision.id} className="flex justify-between gap-3 py-2 text-sm">
                <span className="min-w-0 break-words">{decision.title}</span>
                <span className="shrink-0 text-muted capitalize">{decision.status}</span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
    </div>
  );
}

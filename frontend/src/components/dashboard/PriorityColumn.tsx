"use client";

import Link from "next/link";
import { useState } from "react";

import { TaskItem } from "@/components/dashboard/TaskItem";
import { NavIcon } from "@/components/layout/NavIcon";
import { EmptyState } from "@/components/ui/EmptyState";
import { PRIORITY_LABELS, type TaskPriority, type TaskRead } from "@/lib/api/types";

interface PriorityStyle {
  emptyMessage: string;
  container: string;
  heading: string;
}

// Same width for every column; Critical gets a tinted background, not more space.
const PRIORITY_STYLES: Record<TaskPriority, PriorityStyle> = {
  critical: {
    emptyMessage: "Nothing critical. Good.",
    container: "border-t-critical bg-critical/10",
    heading: "text-critical",
  },
  high: {
    emptyMessage: "No high-priority tasks.",
    container: "border-t-high bg-surface",
    heading: "text-high",
  },
  normal: {
    emptyMessage: "No normal-priority tasks.",
    container: "border-t-accent bg-surface",
    heading: "text-accent",
  },
  low: {
    emptyMessage: "No low-priority tasks.",
    container: "border-t-ok bg-surface",
    heading: "text-ok",
  },
};

interface PriorityColumnProps {
  priority: TaskPriority;
  tasks: TaskRead[];
  total: number;
  isOpenByDefaultOnMobile: boolean;
}

export function PriorityColumn({
  priority,
  tasks,
  total,
  isOpenByDefaultOnMobile,
}: PriorityColumnProps) {
  const [isOpen, setIsOpen] = useState(isOpenByDefaultOnMobile);
  const style = PRIORITY_STYLES[priority];
  const hiddenTaskCount = total - tasks.length;
  const headingId = `priority-${priority}-heading`;
  const panelId = `priority-${priority}-panel`;
  const headingText = (
    <>
      <span>{PRIORITY_LABELS[priority]}</span>
      <span className="text-xs font-medium text-muted">{total}</span>
    </>
  );

  return (
    <section
      aria-labelledby={headingId}
      className={`min-w-0 rounded-xl border border-border border-t-4 ${style.container}`}
    >
      <h3 id={headingId} className={`text-sm font-semibold ${style.heading}`}>
        <button
          type="button"
          aria-expanded={isOpen}
          aria-controls={panelId}
          onClick={() => setIsOpen((wasOpen) => !wasOpen)}
          className="flex min-h-11 w-full items-center gap-2 px-3 md:hidden"
        >
          {headingText}
          <NavIcon
            name="chevron"
            className={`ml-auto h-4 w-4 transition-transform ${isOpen ? "rotate-180" : ""}`}
          />
        </button>
        <span className="hidden min-h-11 items-center gap-2 px-3 md:flex">{headingText}</span>
      </h3>
      <div id={panelId} className={`px-3 pb-3 ${isOpen ? "block" : "hidden md:block"}`}>
        {tasks.length === 0 ? (
          <EmptyState message={style.emptyMessage} />
        ) : (
          <ul className="flex flex-col gap-2">
            {tasks.map((task) => (
              <TaskItem key={task.id} task={task} />
            ))}
          </ul>
        )}
        {hiddenTaskCount > 0 ? (
          <Link
            href={`/tasks?priority=${priority}`}
            className="mt-2 flex min-h-11 items-center text-sm font-medium text-accent hover:underline"
          >
            +{hiddenTaskCount} more
          </Link>
        ) : null}
      </div>
    </section>
  );
}

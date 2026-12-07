"use client";

import Link from "next/link";

import { ActivityFeed } from "@/components/dashboard/ActivityFeed";
import { AssistantCard } from "@/components/dashboard/AssistantCard";
import { BriefingCard } from "@/components/dashboard/BriefingCard";
import { DecisionCentre } from "@/components/dashboard/DecisionCentre";
import { FoodSummary } from "@/components/dashboard/FoodSummary";
import { PriorityBoard } from "@/components/dashboard/PriorityBoard";
import { UsageWidget } from "@/components/dashboard/UsageWidget";
import { useGenerateBriefing } from "@/hooks/useAccount";
import { useDashboard } from "@/hooks/useDashboard";

function DashboardSkeleton() {
  return (
    <div
      role="status"
      aria-label="Loading dashboard"
      className="flex animate-pulse flex-col gap-4"
    >
      <div className="h-8 w-64 rounded bg-border" />
      <div className="h-32 rounded-lg bg-border" />
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((placeholder) => (
          <div key={placeholder} className="h-40 rounded-lg bg-border" />
        ))}
      </div>
    </div>
  );
}

export function DashboardView() {
  const { data, isPending, isError, error, refetch } = useDashboard();
  const generateBriefing = useGenerateBriefing();

  if (isPending) {
    return <DashboardSkeleton />;
  }

  if (isError) {
    return (
      <div
        role="alert"
        className="rounded-lg border border-border bg-surface p-4"
      >
        <p className="font-medium">Could not load the dashboard.</p>
        <p className="mt-1 text-sm text-muted">
          {error.status === 0 ? "The backend is not reachable." : error.message}
        </p>
        <button
          type="button"
          onClick={() => void refetch()}
          className="mt-3 min-h-11 rounded-md border border-border px-4 text-sm font-medium"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-4">
      <h1 className="text-xl font-semibold">{data.greeting.text}</h1>
      {data.gmail_needs_reconnect ? (
        <p role="alert" className="rounded-lg border border-high bg-surface p-3 text-sm">
          Gmail needs to be connected again.{" "}
          <Link href="/settings" className="font-medium text-accent underline">
            Reconnect
          </Link>
        </p>
      ) : null}
      <AssistantCard />
      <BriefingCard
        briefing={data.briefing}
        onGenerate={() => generateBriefing.mutate()}
        isGenerating={generateBriefing.isPending}
        errorMessage={generateBriefing.error?.message}
      />
      <PriorityBoard groups={data.tasks_by_priority} />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <DecisionCentre
          decisions={data.decisions}
          pendingCount={data.pending_decision_count}
        />
        <ActivityFeed entries={data.activity} />
      </div>
      <FoodSummary summary={data.food} />
      <UsageWidget usage={data.usage} />
    </div>
  );
}

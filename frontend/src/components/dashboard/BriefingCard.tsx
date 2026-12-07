"use client";

import { useState } from "react";

import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import type { BriefingRead } from "@/lib/api/types";

interface BriefingCardProps {
  briefing: BriefingRead | null;
  onGenerate: () => void;
  isGenerating: boolean;
  errorMessage?: string;
}

export function BriefingCard({
  briefing,
  onGenerate,
  isGenerating,
  errorMessage,
}: BriefingCardProps) {
  const [isExpanded, setIsExpanded] = useState(false);

  return (
    <Card title="Today's briefing" titleId="briefing-title">
      {briefing === null ? (
        <EmptyState message="No briefing yet today." />
      ) : (
        <>
          <p className="text-lg font-semibold">{briefing.headline}</p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
            {briefing.bullets.map((bullet, index) => (
              <li key={`${index}-${bullet}`}>{bullet}</li>
            ))}
          </ul>
          {isExpanded ? <p className="mt-2 text-sm">{briefing.full_text}</p> : null}
          {briefing.source === "fallback" ? (
            <p className="mt-2 text-xs text-muted">Written without AI.</p>
          ) : null}
        </>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {briefing !== null ? (
          <button
            type="button"
            aria-expanded={isExpanded}
            onClick={() => setIsExpanded((value) => !value)}
            className="min-h-11 rounded-md border border-border px-4 text-sm font-medium"
          >
            {isExpanded ? "Hide full briefing" : "Full briefing"}
          </button>
        ) : null}
        <button
          type="button"
          onClick={onGenerate}
          disabled={isGenerating}
          className="min-h-11 rounded-md border border-border px-4 text-sm font-medium disabled:opacity-60"
        >
          {isGenerating ? "Writing…" : "Generate now"}
        </button>
      </div>
      {errorMessage ? (
        <p role="alert" className="mt-2 text-sm text-critical">
          {errorMessage}
        </p>
      ) : null}
    </Card>
  );
}

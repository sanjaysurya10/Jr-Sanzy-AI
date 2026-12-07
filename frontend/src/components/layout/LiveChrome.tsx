"use client";

import { Header } from "@/components/layout/Header";
import { Sidebar } from "@/components/layout/Sidebar";
import { useDecisions } from "@/hooks/useDecisions";

export function LiveSidebar() {
  const { data } = useDecisions();
  return <Sidebar pendingDecisionCount={data?.pending_count ?? 0} />;
}

export function LiveHeader() {
  const { data } = useDecisions();
  return <Header pendingDecisionCount={data?.pending_count ?? 0} />;
}

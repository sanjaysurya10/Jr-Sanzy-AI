import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import { DASHBOARD_QUERY_KEY } from "@/hooks/useDashboard";
import { TASKS_QUERY_KEY } from "@/hooks/useTasks";
import { type ApiError, apiFetch } from "@/lib/api/client";
import type { DecisionList, DecisionRead, TaskProposal } from "@/lib/api/types";

const DECISIONS_QUERY_KEY = ["decisions"] as const;

export function useDecisions(): UseQueryResult<DecisionList, ApiError> {
  return useQuery<DecisionList, ApiError>({
    queryKey: DECISIONS_QUERY_KEY,
    queryFn: () => apiFetch<DecisionList>("/api/v1/decisions"),
  });
}

interface Verdict {
  id: string;
  action: "approve" | "reject";
  payload?: TaskProposal;
}

export function useDecide(): UseMutationResult<DecisionRead, ApiError, Verdict> {
  const queryClient = useQueryClient();
  return useMutation<DecisionRead, ApiError, Verdict>({
    mutationFn: ({ id, action, payload }) =>
      apiFetch<DecisionRead>(`/api/v1/decisions/${id}/${action}`, {
        method: "POST",
        body: JSON.stringify(action === "approve" ? { payload: payload ?? null } : {}),
      }),
    onSettled: () =>
      Promise.all(
        [DECISIONS_QUERY_KEY, DASHBOARD_QUERY_KEY, TASKS_QUERY_KEY, ["email"]].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
  });
}

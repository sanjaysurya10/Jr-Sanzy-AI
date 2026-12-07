import { useMutation, useQueryClient, type UseMutationResult } from "@tanstack/react-query";

import { DASHBOARD_QUERY_KEY } from "@/hooks/useDashboard";
import { TASKS_QUERY_KEY } from "@/hooks/useTasks";
import { type ApiError, apiFetch } from "@/lib/api/client";
import type { AssistantMessageCreate, AssistantReply, UndoResult } from "@/lib/api/types";

function useRefreshTaskViews(): () => Promise<void> {
  const queryClient = useQueryClient();
  return async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: TASKS_QUERY_KEY }),
      queryClient.invalidateQueries({ queryKey: ["food"] }),
      queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY }),
    ]);
  };
}

export function useSendMessage(): UseMutationResult<
  AssistantReply,
  ApiError,
  AssistantMessageCreate
> {
  const refreshTaskViews = useRefreshTaskViews();
  return useMutation<AssistantReply, ApiError, AssistantMessageCreate>({
    mutationFn: (data) =>
      apiFetch<AssistantReply>("/api/v1/assistant/message", {
        method: "POST",
        // One key per user action, so a retried request is not carried out twice.
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify(data),
      }),
    onSuccess: refreshTaskViews,
  });
}

export function useUndoAction(): UseMutationResult<UndoResult, ApiError, string> {
  const refreshTaskViews = useRefreshTaskViews();
  return useMutation<UndoResult, ApiError, string>({
    mutationFn: (actionId) =>
      apiFetch<UndoResult>(`/api/v1/assistant/undo/${actionId}`, { method: "POST" }),
    onSuccess: refreshTaskViews,
  });
}

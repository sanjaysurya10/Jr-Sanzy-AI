import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import { DASHBOARD_QUERY_KEY } from "@/hooks/useDashboard";
import { type ApiError, apiFetch } from "@/lib/api/client";
import type { EmailItemList, GmailConnect, GmailStatus, SyncResult } from "@/lib/api/types";

const GMAIL_QUERY_KEY = ["gmail"] as const;

export function useEmailItems(): UseQueryResult<EmailItemList, ApiError> {
  return useQuery<EmailItemList, ApiError>({
    queryKey: ["email"],
    queryFn: () => apiFetch<EmailItemList>("/api/v1/email/items"),
  });
}

export function useSyncEmail(): UseMutationResult<SyncResult, ApiError, void> {
  const queryClient = useQueryClient();
  return useMutation<SyncResult, ApiError, void>({
    mutationFn: () => apiFetch<SyncResult>("/api/v1/email/sync", { method: "POST" }),
    onSettled: () =>
      Promise.all(
        [["email"], ["decisions"], GMAIL_QUERY_KEY, DASHBOARD_QUERY_KEY].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
  });
}

export function useGmailStatus(): UseQueryResult<GmailStatus, ApiError> {
  return useQuery<GmailStatus, ApiError>({
    queryKey: GMAIL_QUERY_KEY,
    queryFn: () => apiFetch<GmailStatus>("/api/v1/integrations/gmail"),
  });
}

/** Sends the browser to Google; Google sends it back to Settings. */
export function useConnectGmail(): UseMutationResult<GmailConnect, ApiError, void> {
  return useMutation<GmailConnect, ApiError, void>({
    mutationFn: () => apiFetch<GmailConnect>("/api/v1/integrations/gmail/connect"),
    onSuccess: ({ url }) => window.location.assign(url),
  });
}

export function useDisconnectGmail(): UseMutationResult<void, ApiError, void> {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, void>({
    mutationFn: () => apiFetch<void>("/api/v1/integrations/gmail", { method: "DELETE" }),
    onSuccess: () =>
      Promise.all(
        [GMAIL_QUERY_KEY, DASHBOARD_QUERY_KEY].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
  });
}

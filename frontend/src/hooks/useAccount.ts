import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import { type ApiError, apiFetch } from "@/lib/api/client";
import type {
  ActivityList,
  BriefingRead,
  JobRunList,
  MeRead,
  MeUpdate,
  WakeEventList,
} from "@/lib/api/types";

export function useMe(): UseQueryResult<MeRead, ApiError> {
  return useQuery<MeRead, ApiError>({
    queryKey: ["me"],
    queryFn: () => apiFetch<MeRead>("/api/v1/me"),
  });
}

export function useUpdateMe(): UseMutationResult<MeRead, ApiError, MeUpdate> {
  const queryClient = useQueryClient();
  return useMutation<MeRead, ApiError, MeUpdate>({
    mutationFn: (data) =>
      apiFetch<MeRead>("/api/v1/me", { method: "PATCH", body: JSON.stringify(data) }),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["me"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]),
  });
}

export function useExportData(): UseMutationResult<unknown, ApiError, void> {
  return useMutation<unknown, ApiError, void>({
    mutationFn: () => apiFetch<unknown>("/api/v1/me/export"),
  });
}

export function useDeleteAccount(): UseMutationResult<void, ApiError, void> {
  return useMutation<void, ApiError, void>({
    mutationFn: () =>
      apiFetch<void>("/api/v1/me", {
        method: "DELETE",
        body: JSON.stringify({ confirm: "DELETE" }),
      }),
  });
}

export function useGenerateBriefing(): UseMutationResult<BriefingRead, ApiError, void> {
  const queryClient = useQueryClient();
  return useMutation<BriefingRead, ApiError, void>({
    mutationFn: () => apiFetch<BriefingRead>("/api/v1/briefing/generate", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
  });
}

export function useWakeEvents(): UseQueryResult<WakeEventList, ApiError> {
  return useQuery<WakeEventList, ApiError>({
    queryKey: ["wake"],
    queryFn: () => apiFetch<WakeEventList>("/api/v1/wake/events"),
  });
}

export function useActivity(query: string, offset: number): UseQueryResult<ActivityList, ApiError> {
  return useQuery<ActivityList, ApiError>({
    queryKey: ["activity", query, offset],
    queryFn: () => {
      const params = new URLSearchParams({ limit: "50", offset: String(offset) });
      if (query !== "") {
        params.set("q", query);
      }
      return apiFetch<ActivityList>(`/api/v1/activity?${params.toString()}`);
    },
  });
}

export function useJobRuns(): UseQueryResult<JobRunList, ApiError> {
  return useQuery<JobRunList, ApiError>({
    queryKey: ["job-runs"],
    queryFn: () => apiFetch<JobRunList>("/api/v1/jobs/runs"),
  });
}

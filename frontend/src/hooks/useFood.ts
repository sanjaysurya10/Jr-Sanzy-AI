import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import { type ApiError, apiFetch } from "@/lib/api/client";
import type {
  FoodDaySummary,
  FoodLogCreate,
  FoodLogList,
  FoodLogRead,
  FoodLogUpdate,
  SettingsRead,
  SettingsUpdate,
} from "@/lib/api/types";

const SETTINGS_QUERY_KEY = ["settings"] as const;

export function useFoodDay(day: string): UseQueryResult<FoodLogList, ApiError> {
  return useQuery<FoodLogList, ApiError>({
    queryKey: ["food", "list", day],
    queryFn: () => apiFetch<FoodLogList>(`/api/v1/food?date=${day}`),
  });
}

export function useFoodSummary(day: string): UseQueryResult<FoodDaySummary, ApiError> {
  return useQuery<FoodDaySummary, ApiError>({
    queryKey: ["food", "summary", day],
    queryFn: () => apiFetch<FoodDaySummary>(`/api/v1/food/summary?date=${day}`),
  });
}

function useFoodMutation<Variables, Result>(
  mutationFn: (variables: Variables) => Promise<Result>,
): UseMutationResult<Result, ApiError, Variables> {
  const queryClient = useQueryClient();
  return useMutation<Result, ApiError, Variables>({
    mutationFn,
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["food"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]),
  });
}

export function useCreateFood(): UseMutationResult<FoodLogRead, ApiError, FoodLogCreate> {
  return useFoodMutation((data: FoodLogCreate) =>
    apiFetch<FoodLogRead>("/api/v1/food", { method: "POST", body: JSON.stringify(data) }),
  );
}

interface FoodChange {
  id: string;
  data: FoodLogUpdate;
}

export function useUpdateFood(): UseMutationResult<FoodLogRead, ApiError, FoodChange> {
  return useFoodMutation(({ id, data }: FoodChange) =>
    apiFetch<FoodLogRead>(`/api/v1/food/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  );
}

export function useDeleteFood(): UseMutationResult<void, ApiError, string> {
  return useFoodMutation((id: string) =>
    apiFetch<void>(`/api/v1/food/${id}`, { method: "DELETE" }),
  );
}

export function useSettings(): UseQueryResult<SettingsRead, ApiError> {
  return useQuery<SettingsRead, ApiError>({
    queryKey: SETTINGS_QUERY_KEY,
    queryFn: () => apiFetch<SettingsRead>("/api/v1/settings"),
  });
}

export function useUpdateSettings(): UseMutationResult<SettingsRead, ApiError, SettingsUpdate> {
  const queryClient = useQueryClient();
  return useMutation<SettingsRead, ApiError, SettingsUpdate>({
    mutationFn: (data) =>
      apiFetch<SettingsRead>("/api/v1/settings", { method: "PATCH", body: JSON.stringify(data) }),
    onSuccess: (settings) => {
      queryClient.setQueryData(SETTINGS_QUERY_KEY, settings);
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: ["food"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
    },
  });
}

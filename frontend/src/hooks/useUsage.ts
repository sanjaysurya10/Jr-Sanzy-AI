import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
  type UseInfiniteQueryResult,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import { DASHBOARD_QUERY_KEY } from "@/hooks/useDashboard";
import { type ApiError, apiFetch } from "@/lib/api/client";
import type {
  BudgetRead,
  BudgetUpdate,
  UsageList,
  UsageSummaryRead,
} from "@/lib/api/types";

export const USAGE_QUERY_KEY = ["usage"] as const;
const PAGE_SIZE = 20;

type UsagePages = InfiniteData<UsageList, string | null>;

export function useUsageSummary(): UseQueryResult<UsageSummaryRead, ApiError> {
  return useQuery<UsageSummaryRead, ApiError>({
    queryKey: [...USAGE_QUERY_KEY, "summary"],
    queryFn: () => apiFetch<UsageSummaryRead>("/api/v1/usage/summary"),
  });
}

export function useUsageRows(): UseInfiniteQueryResult<UsagePages, ApiError> {
  return useInfiniteQuery<
    UsageList,
    ApiError,
    UsagePages,
    readonly unknown[],
    string | null
  >({
    queryKey: [...USAGE_QUERY_KEY, "rows"],
    initialPageParam: null,
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
      if (pageParam !== null) {
        params.set("cursor", pageParam);
      }
      return apiFetch<UsageList>(`/api/v1/usage?${params.toString()}`);
    },
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}

export function useUpdateBudget(): UseMutationResult<
  BudgetRead,
  ApiError,
  BudgetUpdate
> {
  const queryClient = useQueryClient();
  return useMutation<BudgetRead, ApiError, BudgetUpdate>({
    mutationFn: (data) =>
      apiFetch<BudgetRead>("/api/v1/settings/budget", {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: USAGE_QUERY_KEY }),
        queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY }),
      ]);
    },
  });
}

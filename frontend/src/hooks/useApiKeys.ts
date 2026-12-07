import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import { type ApiError, apiFetch } from "@/lib/api/client";
import type { ApiKeyCreate, ApiKeyCreated, ApiKeyList } from "@/lib/api/types";

const API_KEYS_QUERY_KEY = ["api-keys"] as const;

export function useApiKeys(): UseQueryResult<ApiKeyList, ApiError> {
  return useQuery<ApiKeyList, ApiError>({
    queryKey: API_KEYS_QUERY_KEY,
    queryFn: () => apiFetch<ApiKeyList>("/api/v1/api-keys"),
  });
}

export function useCreateApiKey(): UseMutationResult<ApiKeyCreated, ApiError, ApiKeyCreate> {
  const queryClient = useQueryClient();
  return useMutation<ApiKeyCreated, ApiError, ApiKeyCreate>({
    mutationFn: (data) =>
      apiFetch<ApiKeyCreated>("/api/v1/api-keys", { method: "POST", body: JSON.stringify(data) }),
    // The full key is shown once, so it is not kept in the cache after the page closes.
    gcTime: 0,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: API_KEYS_QUERY_KEY }),
  });
}

export function useRevokeApiKey(): UseMutationResult<void, ApiError, string> {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: (id) => apiFetch<void>(`/api/v1/api-keys/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: API_KEYS_QUERY_KEY }),
  });
}

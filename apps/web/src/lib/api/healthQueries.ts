import { useQuery } from "@tanstack/react-query";
import { fetchHealth } from "./healthApi";

/**
 * React Query hook for health check
 * - Caches for 30 seconds
 * - Retries on failure (3 times with 1s delay)
 * - Automatically triggered when component mounts
 * - Polls while the backend is running the yt-dlp probe
 */
export function useHealthQuery() {
    return useQuery({
        queryKey: ["health"],
        queryFn: fetchHealth,
        staleTime: 30000, // 30s - health check doesn't change frequently
        retry: 3,
        retryDelay: 1000,
        refetchInterval: (query) =>
            query.state.data?.dependencies.ytDlp?.state === "pending" ? 1000 : false,
    });
}

import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';

import { errorMessage } from '@/lib/api';

type QueryState<T> = {
  data: T | undefined;
  error: string | null;
  loading: boolean;
  refreshing: boolean;
};

/**
 * Loads data when the screen gains focus, so a list is fresh again after the user comes
 * back from creating or deleting something. Data already on screen stays visible while it
 * reloads, and a failed reload keeps it instead of replacing it with an error.
 *
 * `key` identifies what is being loaded (include ids in it).
 */
export function useQuery<T>(key: string, fetcher: () => Promise<T>) {
  const [state, setState] = useState<QueryState<T>>({
    data: undefined,
    error: null,
    loading: true,
    refreshing: false,
  });
  const fetcherRef = useRef(fetcher);
  // Only the latest request may write its result.
  const requestId = useRef(0);

  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  const load = useCallback(async (userRefresh: boolean) => {
    const id = ++requestId.current;
    setState((current) => ({
      ...current,
      error: current.data === undefined ? null : current.error,
      loading: current.data === undefined,
      refreshing: userRefresh,
    }));
    try {
      const data = await fetcherRef.current();
      if (id === requestId.current) {
        setState({ data, error: null, loading: false, refreshing: false });
      }
    } catch (error) {
      if (id === requestId.current) {
        setState((current) => ({
          data: current.data,
          error: errorMessage(error),
          loading: false,
          refreshing: false,
        }));
      }
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      void load(false);
      return () => {
        // Leaving the screen: ignore whatever is still in flight.
        requestId.current++;
      };
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [load, key]),
  );

  return {
    ...state,
    reload: () => load(false),
    refresh: () => load(true),
  };
}

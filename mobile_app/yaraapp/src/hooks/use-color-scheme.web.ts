import { useSyncExternalStore } from 'react';
import { useColorScheme as useRNColorScheme } from 'react-native';

import { useAppearance } from '@/context/appearance';

const subscribe = () => () => {};

/**
 * To support static rendering, the server and the first client render always use 'light';
 * the real value is read once the page has hydrated.
 */
export function useColorScheme() {
  const hasHydrated = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
  const system = useRNColorScheme();
  const { preference } = useAppearance();

  if (!hasHydrated) {
    return 'light';
  }
  // The user's choice in Perfil wins over the browser's scheme.
  return preference === 'system' ? system : preference;
}

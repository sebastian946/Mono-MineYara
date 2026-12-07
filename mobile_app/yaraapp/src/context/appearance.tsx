import { createContext, use, useEffect, useState, type PropsWithChildren } from 'react';
import { Appearance, Platform } from 'react-native';

import { loadPreference, savePreference } from '@/lib/preferences';

/** `system` follows the phone's setting; the other two override it. */
export type AppearancePreference = 'system' | 'light' | 'dark';

type AppearanceValue = {
  preference: AppearancePreference;
  setPreference: (preference: AppearancePreference) => void;
  /** False until the stored preference has been read. */
  ready: boolean;
};

const AppearanceContext = createContext<AppearanceValue>({
  preference: 'system',
  setPreference: () => {},
  ready: true,
});

export function useAppearance(): AppearanceValue {
  return use(AppearanceContext);
}

const STORAGE_NAME = 'appearance';

/** Native pieces the app does not draw (tab bar, alerts, keyboard) follow this override. */
function applyToSystem(preference: AppearancePreference) {
  if (Platform.OS !== 'web') {
    Appearance.setColorScheme(preference === 'system' ? 'unspecified' : preference);
  }
}

/**
 * Holds the user's choice of light or dark mode. The colors themselves are picked in
 * `useColorScheme` (src/hooks), which reads this before falling back to the system's scheme.
 */
export function AppearanceProvider({ children }: PropsWithChildren) {
  const [preference, setStored] = useState<AppearancePreference>('system');
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    loadPreference(STORAGE_NAME).then((stored) => {
      if (cancelled) return;
      if (stored === 'light' || stored === 'dark') {
        setStored(stored);
        applyToSystem(stored);
      }
      setReady(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  function setPreference(next: AppearancePreference) {
    setStored(next);
    applyToSystem(next);
    void savePreference(STORAGE_NAME, next);
  }

  return <AppearanceContext value={{ preference, setPreference, ready }}>{children}</AppearanceContext>;
}

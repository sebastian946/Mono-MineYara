import { useColorScheme as useSystemColorScheme } from 'react-native';

import { useAppearance } from '@/context/appearance';

/** The scheme the app is drawn in: the user's choice in Perfil, or the phone's when they chose none. */
export function useColorScheme() {
  const { preference } = useAppearance();
  const system = useSystemColorScheme();

  return preference === 'system' ? system : preference;
}

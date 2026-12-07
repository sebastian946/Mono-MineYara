/**
 * Small settings the app remembers between launches (appearance, last currency used).
 * They are not secrets; they live in expo-secure-store only because it is the storage the
 * app already ships with. The browser uses localStorage.
 */

import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

const isWeb = Platform.OS === 'web';
// SecureStore keys allow only letters, digits, ".", "-" and "_".
const key = (name: string) => `yara.pref.${name}`;

export async function loadPreference(name: string): Promise<string | null> {
  try {
    return isWeb
      ? (globalThis.localStorage?.getItem(key(name)) ?? null)
      : await SecureStore.getItemAsync(key(name));
  } catch {
    return null;
  }
}

/** Never throws: a preference that fails to save only means asking again next time. */
export async function savePreference(name: string, value: string): Promise<void> {
  try {
    if (isWeb) {
      globalThis.localStorage?.setItem(key(name), value);
    } else {
      await SecureStore.setItemAsync(key(name), value);
    }
  } catch {
    // Ignored on purpose; see above.
  }
}

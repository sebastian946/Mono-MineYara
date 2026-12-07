/**
 * Where the login token is kept between app launches: the Keychain (iOS) or Keystore
 * (Android) through expo-secure-store. SecureStore does not exist on web, so the browser
 * falls back to localStorage.
 */

import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

const KEY = 'yara.access_token';
const isWeb = Platform.OS === 'web';

export async function loadToken(): Promise<string | null> {
  try {
    return isWeb ? globalThis.localStorage?.getItem(KEY) ?? null : await SecureStore.getItemAsync(KEY);
  } catch {
    return null;
  }
}

export async function saveToken(token: string): Promise<void> {
  if (isWeb) {
    globalThis.localStorage?.setItem(KEY, token);
  } else {
    await SecureStore.setItemAsync(KEY, token);
  }
}

export async function clearToken(): Promise<void> {
  try {
    if (isWeb) {
      globalThis.localStorage?.removeItem(KEY);
    } else {
      await SecureStore.deleteItemAsync(KEY);
    }
  } catch {
    // Nothing useful to do: the in-memory session is closed either way.
  }
}

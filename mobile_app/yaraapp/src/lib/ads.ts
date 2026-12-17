/**
 * Ads (AdMob): consent first, then the SDK, then banners.
 *
 * `startAds` runs once at launch. It gathers consent with Google's UMP SDK (the consent form
 * for users in the EEA/UK, and the iOS tracking prompt when an IDFA message is configured in
 * AdMob), then initializes the SDK if ads may be requested. Banners only mount once
 * `useAdsReady` is true. Any failure just leaves the app without ads.
 */
import { useSyncExternalStore } from 'react';
import { Platform } from 'react-native';
import mobileAds, { AdsConsent, TestIds } from 'react-native-google-mobile-ads';

let started = false;
let ready = false;
const listeners = new Set<() => void>();

export function startAds() {
  if (started) return;
  started = true;
  void initialize();
}

async function initialize() {
  try {
    await AdsConsent.gatherConsent();
  } catch {
    // Google's guidance: if gathering consent fails, still check whether ads may be requested.
  }
  try {
    const { canRequestAds } = await AdsConsent.getConsentInfo();
    if (!canRequestAds) return;
    await mobileAds().initialize();
    ready = true;
    listeners.forEach((listener) => listener());
  } catch {
    // No ads this session; the app works the same.
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** True once consent is settled and the SDK is ready to load ads. */
export function useAdsReady(): boolean {
  return useSyncExternalStore(subscribe, () => ready);
}

/** The banner ad unit: Google's test unit in development, the real one (from eas.json) in builds. */
export const BANNER_UNIT_ID: string | null = __DEV__
  ? TestIds.ADAPTIVE_BANNER
  : (Platform.select({
      android: process.env.EXPO_PUBLIC_ADMOB_BANNER_ANDROID,
      ios: process.env.EXPO_PUBLIC_ADMOB_BANNER_IOS,
    }) ?? null);

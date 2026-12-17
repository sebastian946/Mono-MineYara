/** The web build shows no ads: AdMob has no web SDK. Same API as ads.ts. */
export function startAds() {}

export function useAdsReady(): boolean {
  return false;
}

export const BANNER_UNIT_ID: string | null = null;

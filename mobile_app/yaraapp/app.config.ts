/**
 * Dynamic part of the Expo config; everything else stays in app.json (passed in as `config`).
 *
 * AdMob needs the app IDs at build time, so they come from the environment: eas.json sets
 * them per build profile. Without them the build uses Google's public sample app IDs, which
 * show test ads only. A store build (APP_VARIANT=production) refuses to use the samples, so
 * a release can never ship without real ads.
 */
import type { ConfigContext, ExpoConfig } from 'expo/config';

// Google's sample AdMob app IDs (developers.google.com/admob android|ios quick-start).
const SAMPLE_ANDROID_APP_ID = 'ca-app-pub-3940256099942544~3347511713';
const SAMPLE_IOS_APP_ID = 'ca-app-pub-3940256099942544~1458002511';

export default ({ config }: ConfigContext): ExpoConfig => {
  const androidAppId = process.env.ADMOB_ANDROID_APP_ID || SAMPLE_ANDROID_APP_ID;
  const iosAppId = process.env.ADMOB_IOS_APP_ID || SAMPLE_IOS_APP_ID;

  if (process.env.APP_VARIANT === 'production') {
    const usesSamples = androidAppId === SAMPLE_ANDROID_APP_ID || iosAppId === SAMPLE_IOS_APP_ID;
    const bannerIds = [process.env.EXPO_PUBLIC_ADMOB_BANNER_ANDROID, process.env.EXPO_PUBLIC_ADMOB_BANNER_IOS];
    if (usesSamples || bannerIds.some((id) => !id)) {
      throw new Error(
        'Production build without real AdMob IDs: set ADMOB_ANDROID_APP_ID, ADMOB_IOS_APP_ID, ' +
          'EXPO_PUBLIC_ADMOB_BANNER_ANDROID and EXPO_PUBLIC_ADMOB_BANNER_IOS in eas.json.',
      );
    }
  }

  return {
    ...(config as ExpoConfig),
    plugins: [
      ...(config.plugins ?? []),
      [
        'react-native-google-mobile-ads',
        {
          androidAppId,
          iosAppId,
          // Nothing is measured until the consent flow has run (src/lib/ads.ts).
          delayAppMeasurementInit: true,
          // Shown by iOS in the App Tracking Transparency prompt.
          userTrackingUsageDescription:
            'Usamos este identificador para mostrarte anuncios más relevantes. Puedes negarte y la app funcionará igual.',
        },
      ],
    ],
  };
};

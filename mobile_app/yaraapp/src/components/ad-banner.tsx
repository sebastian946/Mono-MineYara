import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { BannerAd, BannerAdSize } from 'react-native-google-mobile-ads';

import { ThemedText } from '@/components/themed-text';
import { Spacing } from '@/constants/theme';
import { BANNER_UNIT_ID, useAdsReady } from '@/lib/ads';

// Inline banners grow to fit; cap them so an ad never takes over the screen.
const MAX_HEIGHT = 120;

/**
 * A passive banner placed at the end of a screen's content. It renders nothing until ads are
 * ready, and collapses again if no ad is available, so it never leaves an empty box.
 */
export function AdBanner() {
  const adsReady = useAdsReady();
  const [failed, setFailed] = useState(false);

  if (!adsReady || !BANNER_UNIT_ID || failed) {
    return null;
  }
  return (
    <View style={styles.container}>
      <ThemedText type="caption" themeColor="textSecondary">
        Publicidad
      </ThemedText>
      <BannerAd
        unitId={BANNER_UNIT_ID}
        size={BannerAdSize.INLINE_ADAPTIVE_BANNER}
        maxHeight={MAX_HEIGHT}
        onAdFailedToLoad={() => setFailed(true)}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    gap: Spacing.one,
    marginTop: Spacing.four,
  },
});

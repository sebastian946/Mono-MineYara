import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withTiming,
} from 'react-native-reanimated';

import { ThemedText } from '@/components/themed-text';
import { Badge } from '@/components/ui/feedback';
import { Radius, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { scoreColor, scoreLabel } from '@/lib/format';

const DURATION = 900;

/** Counts from 0 up to `target` once, in step with the bar. */
function useCountUp(target: number): number {
  const [value, setValue] = useState(0);

  useEffect(() => {
    const start = Date.now();
    let frame = requestAnimationFrame(function tick() {
      const progress = Math.min((Date.now() - start) / DURATION, 1);
      // Same ease-out curve as the bar.
      setValue(Math.round(target * (1 - (1 - progress) ** 3)));
      if (progress < 1) {
        frame = requestAnimationFrame(tick);
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [target]);

  return value;
}

/** The analysis score (0–100) as a number, a bar that fills up and a plain-language reading. */
export function ScoreGauge({ score }: { score: number }) {
  const theme = useTheme();
  const color = scoreColor(score);
  const shown = useCountUp(score);
  const [trackWidth, setTrackWidth] = useState(0);
  const progress = useSharedValue(0);

  useEffect(() => {
    progress.set(withTiming(score / 100, { duration: DURATION, easing: Easing.out(Easing.cubic) }));
  }, [score, progress]);

  // The bar is as wide as the track and slides in from the left: only `transform` animates.
  const fillStyle = useAnimatedStyle(() => ({
    transform: [{ translateX: -trackWidth * (1 - progress.value) }],
  }));

  return (
    <View
      style={styles.gauge}
      accessible
      accessibilityLabel={`Salud financiera: ${score} de 100. ${scoreLabel(score)}`}>
      <View style={styles.numberRow}>
        <ThemedText type="display">{shown}</ThemedText>
        <ThemedText themeColor="textSecondary" style={styles.outOf}>
          / 100
        </ThemedText>
      </View>
      <View
        style={[styles.track, { backgroundColor: theme.backgroundSelected }]}
        onLayout={(event) => setTrackWidth(event.nativeEvent.layout.width)}>
        {trackWidth > 0 ? (
          <Animated.View style={[styles.fill, { backgroundColor: theme[color] }, fillStyle]} />
        ) : null}
      </View>
      <Badge label={scoreLabel(score)} color={color} />
    </View>
  );
}

const styles = StyleSheet.create({
  gauge: {
    gap: Spacing.two,
  },
  numberRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: Spacing.two,
  },
  outOf: {
    paddingBottom: Spacing.one,
  },
  track: {
    height: 12,
    borderRadius: Radius.full,
    overflow: 'hidden',
  },
  fill: {
    height: '100%',
    width: '100%',
    borderRadius: Radius.full,
  },
});

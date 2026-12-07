import { useEffect } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import Animated, {
  Easing,
  cancelAnimation,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withRepeat,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';

import { Illustration } from '@/constants/theme';
import { tapFeedback } from '@/lib/haptics';

/** happy: the default. thinking: the agent is working. worried: something went wrong. */
export type YaraMood = 'happy' | 'thinking' | 'worried';

type YaraAvatarProps = {
  /** Width of the head, in points. Everything else scales from it. */
  size?: number;
  mood?: YaraMood;
  /** Called after Yara reacts to a tap. Without it she still reacts. */
  onPress?: () => void;
  /** Set to false where she is purely decorative and must not take taps. */
  interactive?: boolean;
};

/**
 * Yara, the app's assistant: a friendly indigo character with a coin on her antenna.
 * She floats, blinks, looks around while thinking, and jumps and winks when tapped.
 * Drawn with plain views and animated only through `transform`, so it runs on the UI thread.
 */
export function YaraAvatar({ size = 96, mood = 'happy', onPress, interactive = true }: YaraAvatarProps) {
  const float = useSharedValue(0);
  const blink = useSharedValue(1);
  const look = useSharedValue(0);
  const jump = useSharedValue(0);
  const tilt = useSharedValue(0);
  const wink = useSharedValue(1);
  const coin = useSharedValue(0);

  useEffect(() => {
    float.set(
      withRepeat(
        withSequence(
          withTiming(-1, { duration: 1500, easing: Easing.inOut(Easing.quad) }),
          withTiming(0, { duration: 1500, easing: Easing.inOut(Easing.quad) }),
        ),
        -1,
      ),
    );
    blink.set(
      withRepeat(
        withSequence(
          withDelay(2600, withTiming(0.1, { duration: 90 })),
          withTiming(1, { duration: 130 }),
        ),
        -1,
      ),
    );
    return () => {
      cancelAnimation(float);
      cancelAnimation(blink);
    };
  }, [float, blink]);

  useEffect(() => {
    if (mood === 'thinking') {
      look.set(
        withRepeat(
          withSequence(
            withTiming(-1, { duration: 700, easing: Easing.inOut(Easing.quad) }),
            withTiming(1, { duration: 1400, easing: Easing.inOut(Easing.quad) }),
            withTiming(0, { duration: 700, easing: Easing.inOut(Easing.quad) }),
          ),
          -1,
        ),
      );
      coin.set(
        withRepeat(
          withSequence(
            withTiming(-1, { duration: 380, easing: Easing.out(Easing.quad) }),
            withTiming(0, { duration: 380, easing: Easing.in(Easing.quad) }),
          ),
          -1,
        ),
      );
    } else {
      look.set(withTiming(0, { duration: 200 }));
      coin.set(withTiming(0, { duration: 200 }));
    }
    return () => {
      cancelAnimation(look);
      cancelAnimation(coin);
    };
  }, [mood, look, coin]);

  function react() {
    tapFeedback();
    jump.set(withSequence(withTiming(-1, { duration: 140 }), withSpring(0, { damping: 7, stiffness: 180 })));
    tilt.set(
      withSequence(
        withTiming(-1, { duration: 90 }),
        withTiming(1, { duration: 140 }),
        withSpring(0, { damping: 8, stiffness: 200 }),
      ),
    );
    wink.set(withSequence(withTiming(0.1, { duration: 90 }), withDelay(260, withTiming(1, { duration: 120 }))));
    onPress?.();
  }

  const u = size / 100;

  const bodyStyle = useAnimatedStyle(() => ({
    transform: [
      { translateY: float.value * 4 * u + jump.value * 14 * u },
      { rotate: `${tilt.value * 7}deg` },
    ],
  }));
  const shadowStyle = useAnimatedStyle(() => ({
    opacity: 0.16 + (float.value + jump.value) * 0.05,
    transform: [{ scaleX: 1 + (float.value + jump.value) * 0.12 }],
  }));
  const leftEyeStyle = useAnimatedStyle(() => ({
    transform: [{ translateX: look.value * 5 * u }, { scaleY: blink.value }],
  }));
  const rightEyeStyle = useAnimatedStyle(() => ({
    transform: [{ translateX: look.value * 5 * u }, { scaleY: Math.min(blink.value, wink.value) }],
  }));
  const coinStyle = useAnimatedStyle(() => ({
    transform: [{ translateY: coin.value * 7 * u }],
  }));

  const eye = {
    width: 11 * u,
    height: mood === 'worried' ? 13 * u : 17 * u,
    borderRadius: 6 * u,
    backgroundColor: Illustration.ink,
  };

  const figure = (
    <View style={{ width: size, height: 128 * u }}>
      <Animated.View style={[styles.center, bodyStyle]}>
        {/* Antenna with the coin */}
        <Animated.View style={[styles.center, coinStyle]}>
          <View
            style={[
              styles.center,
              {
                width: 24 * u,
                height: 24 * u,
                borderRadius: 12 * u,
                backgroundColor: Illustration.coin,
                borderWidth: 2.5 * u,
                borderColor: Illustration.coinShade,
                justifyContent: 'center',
              },
            ]}>
            <View
              style={{
                width: 3 * u,
                height: 10 * u,
                borderRadius: 2 * u,
                backgroundColor: Illustration.coinShade,
              }}
            />
          </View>
        </Animated.View>
        <View style={{ width: 4 * u, height: 9 * u, backgroundColor: Illustration.bodyShade }} />

        {/* Head */}
        <View
          style={[
            styles.center,
            {
              width: size,
              height: 86 * u,
              borderRadius: 34 * u,
              backgroundColor: Illustration.body,
              justifyContent: 'center',
            },
          ]}>
          {/* Ears */}
          <View style={[styles.ear, { left: -5 * u, width: 12 * u, height: 26 * u, borderRadius: 6 * u, top: 30 * u }]} />
          <View style={[styles.ear, { right: -5 * u, width: 12 * u, height: 26 * u, borderRadius: 6 * u, top: 30 * u }]} />

          {/* Face */}
          <View
            style={[
              styles.center,
              {
                width: 76 * u,
                height: 58 * u,
                borderRadius: 24 * u,
                backgroundColor: Illustration.face,
                justifyContent: 'center',
                gap: 5 * u,
              },
            ]}>
            <View style={[styles.row, { gap: 20 * u }]}>
              <Animated.View style={[eye, leftEyeStyle]} />
              <Animated.View style={[eye, rightEyeStyle]} />
            </View>
            <View style={[styles.row, { gap: 9 * u }]}>
              <View style={[styles.cheek, { width: 11 * u, height: 7 * u, borderRadius: 4 * u }]} />
              <Mouth mood={mood} u={u} />
              <View style={[styles.cheek, { width: 11 * u, height: 7 * u, borderRadius: 4 * u }]} />
            </View>
          </View>

          {/* A spark of the assistant's "AI" */}
          <View
            style={[
              styles.spark,
              { width: 9 * u, height: 9 * u, borderRadius: 2 * u, top: 8 * u, right: 12 * u },
            ]}
          />
        </View>
      </Animated.View>

      <Animated.View
        style={[
          styles.shadow,
          { width: 60 * u, height: 7 * u, borderRadius: 4 * u, left: 20 * u },
          shadowStyle,
        ]}
      />
    </View>
  );

  if (!interactive) {
    return (
      <View accessible accessibilityRole="image" accessibilityLabel="Yara, tu asistente">
        {figure}
      </View>
    );
  }
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="Yara, tu asistente"
      accessibilityHint="Toca para saludarla"
      onPress={react}
      hitSlop={8}>
      {figure}
    </Pressable>
  );
}

function Mouth({ mood, u }: { mood: YaraMood; u: number }) {
  if (mood === 'thinking') {
    return (
      <View
        style={{ width: 9 * u, height: 9 * u, borderRadius: 5 * u, backgroundColor: Illustration.ink }}
      />
    );
  }
  const curve = 10 * u;
  return (
    <View
      style={[
        { width: 20 * u, height: 10 * u, backgroundColor: Illustration.ink },
        mood === 'worried'
          ? { borderTopLeftRadius: curve, borderTopRightRadius: curve, height: 7 * u, width: 16 * u }
          : { borderBottomLeftRadius: curve, borderBottomRightRadius: curve },
      ]}
    />
  );
}

const styles = StyleSheet.create({
  center: {
    alignItems: 'center',
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  ear: {
    position: 'absolute',
    backgroundColor: Illustration.bodyShade,
  },
  cheek: {
    backgroundColor: Illustration.cheek,
  },
  spark: {
    position: 'absolute',
    backgroundColor: Illustration.spark,
    transform: [{ rotate: '45deg' }],
  },
  shadow: {
    position: 'absolute',
    bottom: 0,
    backgroundColor: Illustration.ink,
  },
});

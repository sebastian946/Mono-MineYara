import type { ReactNode } from 'react';
import { Pressable, type PressableProps, type StyleProp, type ViewStyle } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withSpring } from 'react-native-reanimated';

import { tapFeedback } from '@/lib/haptics';

const AnimatedPressable = Animated.createAnimatedComponent(Pressable);

const SPRING = { damping: 18, stiffness: 320 } as const;

type PressableScaleProps = Omit<PressableProps, 'style' | 'children'> & {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
  /** Applied on top of `style` while the finger is down, e.g. the pressed fill of a button. */
  pressedStyle?: StyleProp<ViewStyle>;
  /** How far it shrinks while pressed. */
  scaleTo?: number;
  haptic?: boolean;
};

/**
 * The app's press feedback: the element shrinks slightly under the finger and springs back.
 * Only `transform` is animated, so it runs on the UI thread.
 */
export function PressableScale({
  children,
  style,
  pressedStyle,
  scaleTo = 0.97,
  haptic = true,
  onPressIn,
  onPressOut,
  ...props
}: PressableScaleProps) {
  const scale = useSharedValue(1);
  const pressed = useSharedValue(0);
  const animated = useAnimatedStyle(() => ({ transform: [{ scale: scale.value }] }));
  const pressedLayer = useAnimatedStyle(() => ({ opacity: pressed.value }));

  return (
    <AnimatedPressable
      {...props}
      onPressIn={(event) => {
        scale.set(withSpring(scaleTo, SPRING));
        pressed.set(1);
        if (haptic) tapFeedback();
        onPressIn?.(event);
      }}
      onPressOut={(event) => {
        scale.set(withSpring(1, SPRING));
        pressed.set(0);
        onPressOut?.(event);
      }}
      style={[style, animated]}>
      {pressedStyle ? (
        <Animated.View pointerEvents="none" style={[FILL, pressedStyle, pressedLayer]} />
      ) : null}
      {children}
    </AnimatedPressable>
  );
}

const FILL = {
  position: 'absolute',
  top: 0,
  right: 0,
  bottom: 0,
  left: 0,
} as const;

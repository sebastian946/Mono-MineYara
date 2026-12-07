import { ActivityIndicator, StyleSheet, type ViewStyle } from 'react-native';

import { ThemedText } from '@/components/themed-text';
import { Icon } from '@/components/ui/icon';
import { PressableScale } from '@/components/ui/pressable-scale';
import { Fonts, MinTouchSize, Radius, Spacing, type ThemeColor } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';

type ButtonProps = {
  label: string;
  onPress: () => void;
  /**
   * primary: the screen's main action, the only filled button. secondary: an outlined
   * alternative. ghost: low-emphasis links. danger: destructive.
   */
  variant?: Variant;
  loading?: boolean;
  disabled?: boolean;
  style?: ViewStyle;
};

const TEXT_COLOR: Record<Variant, ThemeColor> = {
  primary: 'onPrimary',
  secondary: 'primaryText',
  ghost: 'primaryText',
  danger: 'dangerText',
};

export function Button({
  label,
  onPress,
  variant = 'primary',
  loading = false,
  disabled = false,
  style,
}: ButtonProps) {
  const theme = useTheme();
  const inactive = disabled || loading;

  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: inactive, busy: loading }}
      disabled={inactive}
      onPress={onPress}
      pressedStyle={[
        styles.pressedFill,
        { backgroundColor: variant === 'primary' ? theme.primaryPressed : theme.backgroundSelected },
      ]}
      style={[
        styles.button,
        variant === 'primary' && { backgroundColor: theme.primary },
        variant === 'secondary' && { borderWidth: 1, borderColor: theme.primaryText },
        disabled && styles.disabled,
        style,
      ]}>
      {loading ? (
        <ActivityIndicator color={theme[TEXT_COLOR[variant]]} />
      ) : (
        <ThemedText themeColor={TEXT_COLOR[variant]} style={styles.label}>
          {label}
        </ThemedText>
      )}
    </PressableScale>
  );
}

type FloatingButtonProps = {
  label: string;
  onPress: () => void;
  /** Distance from the bottom edge; see `useTabListLayout`. */
  bottom: number;
};

/** The main action of a list screen, floating above the tab bar where the thumb rests. */
export function FloatingButton({ label, onPress, bottom }: FloatingButtonProps) {
  const theme = useTheme();
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      scaleTo={0.94}
      pressedStyle={[styles.pressedFill, { backgroundColor: theme.primaryPressed }]}
      style={[styles.floating, { bottom, backgroundColor: theme.primary }]}>
      <Icon name="add" size={18} color="onPrimary" />
      <ThemedText themeColor="onPrimary" style={styles.label}>
        {label}
      </ThemedText>
    </PressableScale>
  );
}

const styles = StyleSheet.create({
  button: {
    minHeight: MinTouchSize + 4,
    borderRadius: Radius.pill,
    paddingHorizontal: Spacing.four,
    paddingVertical: Spacing.two,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pressedFill: {
    borderRadius: Radius.pill,
  },
  label: {
    fontFamily: Fonts.medium,
    textAlign: 'center',
  },
  disabled: {
    opacity: 0.4,
  },
  floating: {
    position: 'absolute',
    right: Spacing.three,
    minHeight: MinTouchSize + 8,
    borderRadius: Radius.pill,
    paddingHorizontal: Spacing.four,
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.two,
    // Level 2 of the design's elevation scale: floating call-to-action panels.
    elevation: 6,
    shadowColor: '#000000',
    shadowOpacity: 0.16,
    shadowRadius: 15,
    shadowOffset: { width: 0, height: 4 },
  },
});

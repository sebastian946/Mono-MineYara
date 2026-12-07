import { StyleSheet, View } from 'react-native';

import { ThemedText } from '@/components/themed-text';
import { PressableScale } from '@/components/ui/pressable-scale';
import { MinTouchSize, Radius, Spacing, onColor, type FillColor } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { selectionFeedback } from '@/lib/haptics';

type Option<T extends string> = {
  value: T;
  label: string;
  /** Lights the option up in a status color while selected; plain surface otherwise. */
  fill?: FillColor;
};

type SegmentedProps<T extends string> = {
  options: Option<T>[];
  value: T;
  onChange: (value: T) => void;
  /** What the group chooses, for screen readers. */
  accessibilityLabel: string;
};

/** A row of mutually exclusive options, for two to four short choices. */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  accessibilityLabel,
}: SegmentedProps<T>) {
  const theme = useTheme();
  return (
    <View
      accessibilityRole="radiogroup"
      accessibilityLabel={accessibilityLabel}
      style={[styles.segments, { backgroundColor: theme.backgroundSelected }]}>
      {options.map((option) => {
        const selected = option.value === value;
        return (
          <PressableScale
            key={option.value}
            accessibilityRole="radio"
            accessibilityState={{ selected }}
            accessibilityLabel={option.label}
            haptic={false}
            scaleTo={0.95}
            onPress={() => {
              if (selected) return;
              selectionFeedback();
              onChange(option.value);
            }}
            style={[
              styles.segment,
              selected && {
                backgroundColor: option.fill ? theme[option.fill] : theme.backgroundElement,
              },
            ]}>
            <ThemedText
              type="smallBold"
              style={{
                color: !selected
                  ? theme.textSecondary
                  : option.fill
                    ? onColor(option.fill)
                    : theme.text,
              }}>
              {option.label}
            </ThemedText>
          </PressableScale>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  segments: {
    flexDirection: 'row',
    borderRadius: Radius.medium + 4,
    padding: Spacing.one,
    gap: Spacing.one,
  },
  segment: {
    flex: 1,
    minHeight: MinTouchSize,
    borderRadius: Radius.medium,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: Spacing.one,
  },
});

import { StyleSheet, View } from 'react-native';

import { ThemedText } from '@/components/themed-text';
import { PressableScale } from '@/components/ui/pressable-scale';
import { MinTouchSize, Radius, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import type { Currency } from '@/lib/api';
import { CURRENCIES } from '@/lib/format';
import { selectionFeedback } from '@/lib/haptics';

type CurrencyPickerProps = {
  value: Currency;
  onChange: (currency: Currency) => void;
};

/** The currency every amount of an analysis is in, picked from the ones the API accepts. */
export function CurrencyPicker({ value, onChange }: CurrencyPickerProps) {
  const theme = useTheme();
  const selectedName = CURRENCIES.find((currency) => currency.code === value)?.name;

  return (
    <View style={styles.field}>
      <ThemedText type="smallBold">¿En qué divisa?</ThemedText>
      <View accessibilityRole="radiogroup" accessibilityLabel="Divisa" style={styles.chips}>
        {CURRENCIES.map((currency) => {
          const selected = currency.code === value;
          return (
            <PressableScale
              key={currency.code}
              accessibilityRole="radio"
              accessibilityState={{ selected }}
              accessibilityLabel={currency.name}
              haptic={false}
              scaleTo={0.94}
              onPress={() => {
                if (selected) return;
                selectionFeedback();
                onChange(currency.code);
              }}
              style={[
                styles.chip,
                {
                  backgroundColor: selected ? theme.pastel : theme.backgroundElement,
                  borderColor: selected ? theme.primary : theme.border,
                },
              ]}>
              <ThemedText type="smallBold">{currency.code}</ThemedText>
            </PressableScale>
          );
        })}
      </View>
      <ThemedText type="small" themeColor="textSecondary">
        {selectedName}. Todos los montos del análisis y de sus planes van en esta divisa.
      </ThemedText>
    </View>
  );
}

const styles = StyleSheet.create({
  field: {
    gap: Spacing.two,
  },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: Spacing.two,
  },
  chip: {
    // Four per row on a phone.
    flexBasis: '22%',
    flexGrow: 1,
    minHeight: MinTouchSize,
    borderWidth: 1.5,
    borderRadius: Radius.small,
    alignItems: 'center',
    justifyContent: 'center',
  },
});

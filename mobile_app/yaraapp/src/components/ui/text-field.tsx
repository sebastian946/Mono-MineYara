import { useState } from 'react';
import { StyleSheet, TextInput, View, type TextInputProps } from 'react-native';

import { ThemedText } from '@/components/themed-text';
import { Fonts, MinTouchSize, Radius, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import type { Currency } from '@/lib/api';
import { formatMoney, sanitizeAmount } from '@/lib/format';

type TextFieldProps = TextInputProps & {
  label: string;
  /** Shown under the field; replaced by `error` when there is one. */
  hint?: string;
  error?: string | null;
};

export function TextField({ label, hint, error, style, multiline, ...inputProps }: TextFieldProps) {
  const theme = useTheme();
  const [focused, setFocused] = useState(false);
  const borderColor = error ? theme.danger : focused ? theme.primary : theme.border;

  return (
    <View style={styles.field}>
      <ThemedText type="smallBold">{label}</ThemedText>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={theme.textMuted}
        selectionColor={theme.primary}
        multiline={multiline}
        {...inputProps}
        onFocus={(event) => {
          setFocused(true);
          inputProps.onFocus?.(event);
        }}
        onBlur={(event) => {
          setFocused(false);
          inputProps.onBlur?.(event);
        }}
        style={[
          styles.input,
          multiline && styles.multiline,
          { color: theme.text, backgroundColor: theme.backgroundElement, borderColor },
          style,
        ]}
      />
      {error ? (
        <ThemedText type="small" themeColor="dangerText">
          {error}
        </ThemedText>
      ) : hint ? (
        <ThemedText type="small" themeColor="textSecondary">
          {hint}
        </ThemedText>
      ) : null}
    </View>
  );
}

type AmountFieldProps = Omit<TextFieldProps, 'onChangeText' | 'keyboardType'> & {
  value: string;
  onChangeText: (value: string) => void;
  /** The currency the amount is in, shown in the formatted echo under the field. */
  currency: Currency;
};

/** Money input. Shows the amount with thousands separators underneath so large numbers are easy to check. */
export function AmountField({ value, onChangeText, hint, currency, ...props }: AmountFieldProps) {
  return (
    <TextField
      keyboardType="decimal-pad"
      placeholder="0"
      value={value}
      onChangeText={(text) => onChangeText(sanitizeAmount(text))}
      hint={Number(value) > 0 ? formatMoney(value, currency) : hint}
      {...props}
    />
  );
}

const styles = StyleSheet.create({
  field: {
    gap: Spacing.two,
  },
  input: {
    minHeight: MinTouchSize + 4,
    borderWidth: 1.5,
    borderRadius: Radius.small,
    paddingHorizontal: Spacing.three,
    paddingVertical: Spacing.two + 4,
    fontFamily: Fonts.regular,
    fontSize: 16,
    letterSpacing: -0.16,
  },
  multiline: {
    minHeight: 112,
    textAlignVertical: 'top',
  },
});

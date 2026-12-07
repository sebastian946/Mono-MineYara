import { SymbolView, type SymbolViewProps } from 'expo-symbols';

import type { ThemeColor } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

type SymbolName = Exclude<SymbolViewProps['name'], string>;

// Each icon is the platform's own symbol: SF Symbols on iOS, Material Symbols elsewhere.
const ICONS = {
  add: { ios: 'plus', android: 'add', web: 'add' },
  alert: { ios: 'exclamationmark.triangle.fill', android: 'warning', web: 'warning' },
  check: { ios: 'checkmark.circle.fill', android: 'check_circle', web: 'check_circle' },
  chevron: { ios: 'chevron.right', android: 'chevron_right', web: 'chevron_right' },
  close: { ios: 'xmark', android: 'close', web: 'close' },
  debt: { ios: 'creditcard.fill', android: 'credit_card', web: 'credit_card' },
  income: { ios: 'chart.line.uptrend.xyaxis', android: 'trending_up', web: 'trending_up' },
  offline: { ios: 'wifi.slash', android: 'wifi_off', web: 'wifi_off' },
  purchase: { ios: 'cart.fill', android: 'shopping_cart', web: 'shopping_cart' },
  saving: { ios: 'banknote.fill', android: 'savings', web: 'savings' },
  sparkles: { ios: 'sparkles', android: 'auto_awesome', web: 'auto_awesome' },
} satisfies Record<string, SymbolName>;

export type IconName = keyof typeof ICONS;

type IconProps = {
  name: IconName;
  size?: number;
  color?: ThemeColor;
};

/** Decorative: the text next to an icon carries the meaning for screen readers. */
export function Icon({ name, size = 22, color = 'text' }: IconProps) {
  const theme = useTheme();
  return <SymbolView name={ICONS[name]} size={size} tintColor={theme[color]} />;
}

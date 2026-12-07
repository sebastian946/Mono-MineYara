import { StyleSheet, Text, type TextProps } from 'react-native';

import { Fonts, ThemeColor } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

export type ThemedTextProps = TextProps & {
  type?: 'display' | 'title' | 'heading' | 'default' | 'bold' | 'small' | 'smallBold' | 'caption';
  themeColor?: ThemeColor;
};

// Poppins with the tight negative tracking of the design system. Sizes are left scalable
// so the user's accessibility text size is respected.
export function ThemedText({ style, type = 'default', themeColor, ...rest }: ThemedTextProps) {
  const theme = useTheme();

  return <Text style={[{ color: theme[themeColor ?? 'text'] }, styles[type], style]} {...rest} />;
}

const styles = StyleSheet.create({
  display: {
    fontFamily: Fonts.semibold,
    fontSize: 56,
    lineHeight: 64,
    letterSpacing: -1.12,
  },
  title: {
    fontFamily: Fonts.semibold,
    fontSize: 30,
    lineHeight: 38,
    letterSpacing: -0.64,
  },
  heading: {
    fontFamily: Fonts.semibold,
    fontSize: 20,
    lineHeight: 27,
    letterSpacing: -0.4,
  },
  default: {
    fontFamily: Fonts.regular,
    fontSize: 16,
    lineHeight: 24,
    letterSpacing: -0.16,
  },
  bold: {
    fontFamily: Fonts.semibold,
    fontSize: 16,
    lineHeight: 24,
    letterSpacing: -0.16,
  },
  small: {
    fontFamily: Fonts.regular,
    fontSize: 14,
    lineHeight: 20,
    letterSpacing: -0.21,
  },
  smallBold: {
    fontFamily: Fonts.medium,
    fontSize: 14,
    lineHeight: 20,
    letterSpacing: -0.21,
  },
  caption: {
    fontFamily: Fonts.regular,
    fontSize: 13,
    lineHeight: 18,
    letterSpacing: -0.195,
  },
});

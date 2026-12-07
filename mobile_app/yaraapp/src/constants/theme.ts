/**
 * Design tokens for Yara, following .claude/skills/monday-design/DESIGN-monday.md: a white
 * canvas, one electric-indigo action color, pastel cushions and saturated status colors.
 * Every color used in the app comes from here, read through `useTheme()` or the Themed*
 * components, so light and dark mode stay in sync.
 *
 * Rules worth keeping in mind when adding UI:
 * - `primary` is for actions and the active indicator only, never decoration.
 * - The status colors (`success`, `caution`, `warning`, `danger`) are fills for content cells
 *   such as badges and the score bar. They are too light for text: write on them with
 *   `onColor()`, and use `dangerText` / `primaryText` when the text itself carries the color.
 * - One pastel per section.
 */

import '@/global.css';

import { Platform } from 'react-native';

/** Status fills are the same in both schemes: they are content, not chrome. */
const Status = {
  success: '#2A5C4E', // done green
  caution: '#FFCC00', // live yellow
  warning: '#FDAB3D', // working orange
  danger: '#FF7575', // stuck pink, also the error color
} as const;

const INK = '#323338';

export const Colors = {
  light: {
    text: INK,
    textSecondary: '#535768',
    textMuted: '#808080',
    background: '#FFFFFF',
    backgroundElement: '#FFFFFF',
    backgroundSelected: '#EDF1FC',
    border: '#DDDFEB',
    primary: '#6161FF',
    primaryPressed: '#5555DF',
    onPrimary: '#FFFFFF',
    /** Indigo that is dark enough to read as text on the canvas. */
    primaryText: '#5034FF',
    dangerText: '#C62F45',
    pastel: '#DBDBFF',
    pastelMist: '#F0F3FF',
    /** The inverted panel: dark in light mode, light in dark mode. */
    ink: INK,
    onInk: '#FFFFFF',
    onInkSecondary: '#C9CCDB',
    shadow: '#CDD0DF',
    ...Status,
  },
  dark: {
    text: '#F5F6F8',
    textSecondary: '#B4B8C9',
    textMuted: '#8B8FA3',
    // Near-black instead of pure black: saves battery on OLED without smearing on scroll.
    background: '#17181C',
    backgroundElement: '#212227',
    backgroundSelected: '#2C2E3A',
    border: '#3A3C4A',
    primary: '#6161FF',
    primaryPressed: '#5555DF',
    onPrimary: '#FFFFFF',
    primaryText: '#A9A9FF',
    dangerText: '#FF9A9A',
    pastel: '#2F2F5C',
    pastelMist: '#22243A',
    ink: '#F0F3FF',
    onInk: INK,
    onInkSecondary: '#535768',
    shadow: '#000000',
    ...Status,
  },
} as const;

/** Yara's own colors. An illustration keeps its palette in both schemes. */
export const Illustration = {
  body: '#6161FF',
  bodyShade: '#5555DF',
  face: '#F0F3FF',
  ink: INK,
  cheek: '#FCD0F8',
  coin: '#FFCC00',
  coinShade: '#FDAB3D',
  spark: '#9D50DD',
} as const;

export type ThemeColor = keyof typeof Colors.light & keyof typeof Colors.dark;

/** The colors a badge or a score bar can be filled with. */
export type FillColor = 'success' | 'caution' | 'warning' | 'danger' | 'primary';

/** The text color that stays readable on top of a fill. */
export function onColor(fill: FillColor): string {
  return fill === 'success' || fill === 'primary' ? '#FFFFFF' : INK;
}

/** A translucent version of a color, for banner backgrounds. */
export function soft(hex: string): string {
  return `${hex}33`;
}

/**
 * Poppins, loaded in the root layout. Each weight is its own family: with a custom font,
 * set `fontFamily` and leave `fontWeight` alone, or Android falls back to the system font.
 */
export const Fonts = {
  light: 'Poppins_300Light',
  regular: 'Poppins_400Regular',
  medium: 'Poppins_500Medium',
  semibold: 'Poppins_600SemiBold',
} as const;

export const Spacing = {
  half: 2,
  one: 4,
  two: 8,
  three: 16,
  four: 24,
  five: 32,
  six: 64,
} as const;

export const Radius = {
  /** Inputs, filled chips. */
  small: 8,
  /** Option rows, icon tiles. */
  medium: 12,
  /** Cards. */
  large: 24,
  /** Call-to-action buttons only. */
  pill: 40,
  full: 9999,
} as const;

/** The diffuse, blue-tinted lift of the most important card on a screen. */
export function elevation(shadowColor: string) {
  return {
    shadowColor,
    shadowOpacity: 0.4,
    shadowRadius: 24,
    shadowOffset: { width: 0, height: 2 },
    elevation: 6,
  } as const;
}

/** Smallest comfortable touch target: 48dp covers both Android (48) and iOS (44). */
export const MinTouchSize = 48;

export const BottomTabInset = Platform.select({ ios: 50, android: 80 }) ?? 0;
/** The web tab bar floats over the top of the page. */
export const WebTabBarHeight = Platform.OS === 'web' ? 72 : 0;
export const MaxContentWidth = 640;

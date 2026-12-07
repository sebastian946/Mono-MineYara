import type { ReactNode } from 'react';
import { StyleSheet, View, type ViewProps } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';

import { ThemedText } from '@/components/themed-text';
import { Button } from '@/components/ui/button';
import { YaraAvatar, type YaraMood } from '@/components/yara-avatar';
import {
  Fonts,
  Radius,
  Spacing,
  elevation,
  onColor,
  soft,
  type FillColor,
} from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

type CardProps = ViewProps & {
  /**
   * outline: the default white card with a hairline. elevated: the one card a screen wants
   * noticed. pastel: a soft cushion (one per section). ink: the inverted panel that closes a
   * page with a call to action; write on it with the `onInk` colors.
   */
  variant?: 'outline' | 'elevated' | 'pastel' | 'ink';
};

export function Card({ style, variant = 'outline', ...props }: CardProps) {
  const theme = useTheme();
  const look = {
    outline: { backgroundColor: theme.backgroundElement, borderColor: theme.border, borderWidth: 1 },
    elevated: {
      backgroundColor: theme.backgroundElement,
      borderColor: theme.border,
      borderWidth: StyleSheet.hairlineWidth,
      ...elevation(theme.shadow),
    },
    pastel: { backgroundColor: theme.pastelMist },
    ink: { backgroundColor: theme.ink, padding: Spacing.four },
  }[variant];

  return <View style={[styles.card, look, style]} {...props} />;
}

type BadgeProps = {
  label: string;
  /** A status fill, or nothing for a neutral outlined label. */
  color?: FillColor;
};

/** A status cell: the only place, with the score bar, where the saturated colors appear. */
export function Badge({ label, color }: BadgeProps) {
  const theme = useTheme();
  return (
    <View
      style={[
        styles.badge,
        color
          ? { backgroundColor: theme[color], borderColor: theme[color] }
          : { borderColor: theme.border },
      ]}>
      <ThemedText
        type="caption"
        style={[styles.badgeText, { color: color ? onColor(color) : theme.textSecondary }]}>
        {label}
      </ThemedText>
    </View>
  );
}

/** Inline message inside a screen: a form error, a warning about the data. */
export function Banner({ message, color = 'danger' }: { message: string; color?: FillColor }) {
  const theme = useTheme();
  return (
    <Animated.View
      entering={FadeIn.duration(180)}
      accessibilityRole="alert"
      style={[styles.banner, { backgroundColor: soft(theme[color]) }]}>
      <View style={[styles.bannerMark, { backgroundColor: theme[color] }]} />
      <ThemedText type="small" style={styles.bannerText}>
        {message}
      </ThemedText>
    </Animated.View>
  );
}

type YaraSaysProps = {
  message: string;
  mood?: YaraMood;
  /** Called when Yara is tapped, e.g. to show the next tip. */
  onPress?: () => void;
};

/** Yara next to a pastel speech bubble: how the assistant talks inside a screen. */
export function YaraSays({ message, mood, onPress }: YaraSaysProps) {
  const theme = useTheme();
  return (
    <View style={styles.says}>
      <YaraAvatar size={64} mood={mood} onPress={onPress} />
      <View style={[styles.bubble, { backgroundColor: theme.pastel }]} accessibilityLiveRegion="polite">
        {/* Keyed by the message so each new one fades in. */}
        <Animated.View key={message} entering={FadeIn.duration(220)}>
          <ThemedText type="small">{message}</ThemedText>
        </Animated.View>
      </View>
    </View>
  );
}

/** Full-area loading. `message` explains long waits, such as the agent thinking. */
export function LoadingState({ message }: { message?: string }) {
  return (
    <View style={styles.state} accessibilityRole="progressbar" accessibilityLabel={message ?? 'Cargando'}>
      <YaraAvatar size={88} mood="thinking" interactive={false} />
      {message ? (
        <ThemedText themeColor="textSecondary" style={styles.stateText}>
          {message}
        </ThemedText>
      ) : null}
    </View>
  );
}

type MessageStateProps = {
  title: string;
  message: string;
  action?: ReactNode;
};

function MessageState({ title, message, action, mood }: MessageStateProps & { mood: YaraMood }) {
  const theme = useTheme();
  return (
    <Animated.View
      entering={FadeIn.duration(250)}
      style={[styles.state, styles.stateFrame, { backgroundColor: theme.pastelMist }]}>
      <YaraAvatar size={96} mood={mood} />
      <ThemedText type="heading" style={styles.stateText}>
        {title}
      </ThemedText>
      <ThemedText themeColor="textSecondary" style={styles.stateText}>
        {message}
      </ThemedText>
      {action ? <View style={styles.stateAction}>{action}</View> : null}
    </Animated.View>
  );
}

/** Something failed to load: say what happened and always offer a way to retry. */
export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <MessageState
      mood="worried"
      title="No pudimos cargar esto"
      message={message}
      action={<Button label="Reintentar" variant="secondary" onPress={onRetry} />}
    />
  );
}

export function EmptyState(props: MessageStateProps) {
  return <MessageState mood="happy" {...props} />;
}

const styles = StyleSheet.create({
  card: {
    borderRadius: Radius.large,
    padding: Spacing.three + Spacing.one,
    gap: Spacing.two,
  },
  badge: {
    alignSelf: 'flex-start',
    borderRadius: Radius.small - 2,
    borderWidth: 1,
    paddingHorizontal: Spacing.two,
    paddingVertical: Spacing.one,
  },
  badgeText: {
    fontFamily: Fonts.medium,
  },
  banner: {
    flexDirection: 'row',
    gap: Spacing.two + Spacing.one,
    borderRadius: Radius.medium,
    padding: Spacing.three,
  },
  bannerMark: {
    width: 4,
    borderRadius: Radius.full,
  },
  bannerText: {
    flex: 1,
  },
  says: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.two + Spacing.one,
  },
  bubble: {
    flex: 1,
    borderRadius: Radius.large,
    borderBottomLeftRadius: Radius.small,
    paddingHorizontal: Spacing.three,
    paddingVertical: Spacing.two + Spacing.one,
  },
  state: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: Spacing.two,
    paddingVertical: Spacing.five,
    paddingHorizontal: Spacing.three,
  },
  stateFrame: {
    flex: 0,
    borderRadius: Radius.large,
  },
  stateText: {
    textAlign: 'center',
  },
  stateAction: {
    alignSelf: 'stretch',
    marginTop: Spacing.three,
  },
});

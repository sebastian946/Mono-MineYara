import type { ReactElement, ReactNode } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  RefreshControl,
  ScrollView,
  StyleSheet,
  View,
  type ViewStyle,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { ThemedView } from '@/components/themed-view';
import { BottomTabInset, MaxContentWidth, Spacing, WebTabBarHeight } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

/** Padding that keeps content clear of the status bar and the tab bar on a tab screen. */
export function useTabScreenPadding(): ViewStyle {
  const insets = useSafeAreaInsets();
  return {
    paddingTop: insets.top + Spacing.three + WebTabBarHeight,
    paddingBottom: insets.bottom + BottomTabInset + Spacing.four,
  };
}

type ScreenProps = {
  children: ReactNode;
  /** `tab`: a tab's root screen, with no header. `stack`: a pushed screen under a native header. */
  kind?: 'tab' | 'stack';
  /** Pinned to the bottom, in the thumb zone: where the screen's main action goes. */
  footer?: ReactNode;
  /** Pull-to-refresh. */
  refreshing?: boolean;
  onRefresh?: () => void;
  /** Center the content vertically (login, loading and error states). */
  centered?: boolean;
};

export function Screen({
  children,
  kind = 'stack',
  footer,
  refreshing = false,
  onRefresh,
  centered = false,
}: ScreenProps) {
  const theme = useTheme();
  const insets = useSafeAreaInsets();
  const tabPadding = useTabScreenPadding();

  const padding: ViewStyle =
    kind === 'tab'
      ? tabPadding
      : {
          paddingTop: Spacing.three,
          paddingBottom: footer ? Spacing.four : insets.bottom + Spacing.four,
        };

  let refreshControl: ReactElement<React.ComponentProps<typeof RefreshControl>> | undefined;
  if (onRefresh) {
    refreshControl = (
      <RefreshControl
        refreshing={refreshing}
        onRefresh={onRefresh}
        tintColor={theme.primary}
        colors={[theme.primary]}
      />
    );
  }

  return (
    <ThemedView style={styles.flex}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        // The native header sits above the screen, so the keyboard offset must include it.
        keyboardVerticalOffset={kind === 'stack' ? insets.top + 44 : 0}>
        <ScrollView
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="interactive"
          refreshControl={refreshControl}
          contentContainerStyle={[styles.content, padding, centered && styles.centered]}>
          {children}
        </ScrollView>
        {footer ? (
          <View
            style={[
              styles.footer,
              {
                paddingBottom: insets.bottom + Spacing.three,
                backgroundColor: theme.background,
                borderTopColor: theme.border,
              },
            ]}>
            <View style={styles.footerInner}>{footer}</View>
          </View>
        ) : null}
      </KeyboardAvoidingView>
    </ThemedView>
  );
}

const styles = StyleSheet.create({
  flex: {
    flex: 1,
  },
  content: {
    flexGrow: 1,
    width: '100%',
    maxWidth: MaxContentWidth,
    alignSelf: 'center',
    paddingHorizontal: Spacing.three,
    gap: Spacing.three,
  },
  centered: {
    justifyContent: 'center',
  },
  footer: {
    paddingHorizontal: Spacing.three,
    paddingTop: Spacing.three,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  footerInner: {
    width: '100%',
    // Lines up with the content, whose horizontal padding is inside its max width.
    maxWidth: MaxContentWidth - Spacing.three * 2,
    alignSelf: 'center',
    gap: Spacing.two,
  },
});

type TabListLayout = {
  /** For a FlatList's `contentContainerStyle` on a tab screen. */
  contentStyle: ViewStyle[];
  /** Distance from the bottom of the screen to just above the tab bar. */
  floatingBottom: number;
};

/** Layout values for a tab screen whose body is a FlatList instead of <Screen>. */
export function useTabListLayout(): TabListLayout {
  const insets = useSafeAreaInsets();
  const padding = useTabScreenPadding();
  return {
    // Extra room at the end so the floating button never covers the last row.
    contentStyle: [styles.content, padding, { paddingBottom: Number(padding.paddingBottom) + 72 }],
    floatingBottom: insets.bottom + BottomTabInset + Spacing.three,
  };
}

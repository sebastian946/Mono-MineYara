import { router } from 'expo-router';
import { FlatList, RefreshControl, StyleSheet, View } from 'react-native';

import { AnalysisCard } from '@/components/cards';
import { AdBanner } from '@/components/ad-banner';
import { ThemedText } from '@/components/themed-text';
import { ThemedView } from '@/components/themed-view';
import { FloatingButton } from '@/components/ui/button';
import { Banner, EmptyState, ErrorState, LoadingState } from '@/components/ui/feedback';
import { useTabListLayout } from '@/components/ui/screen';
import { Spacing } from '@/constants/theme';
import { useQuery } from '@/hooks/use-query';
import { useTheme } from '@/hooks/use-theme';
import { api, type Analysis } from '@/lib/api';

const keyExtractor = (analysis: Analysis) => String(analysis.id);
const renderItem = ({ item }: { item: Analysis }) => <AnalysisCard analysis={item} />;

export default function AnalysesScreen() {
  const theme = useTheme();
  const layout = useTabListLayout();
  const { data, error, loading, refreshing, reload, refresh } = useQuery('analyses', api.listAnalyses);

  return (
    <ThemedView style={styles.flex}>
      <FlatList
        data={data ?? []}
        keyExtractor={keyExtractor}
        renderItem={renderItem}
        contentContainerStyle={layout.contentStyle}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={refresh}
            tintColor={theme.primary}
            colors={[theme.primary]}
          />
        }
        ListHeaderComponent={
          <View style={styles.header}>
            <ThemedText type="title">Análisis</ThemedText>
            <ThemedText themeColor="textSecondary">
              Cada análisis es una foto de tus finanzas en un momento.
            </ThemedText>
            {data && error ? <Banner message={error} /> : null}
          </View>
        }
        ListFooterComponent={data && data.length > 0 ? <AdBanner /> : undefined}
        ListEmptyComponent={
          loading ? (
            <LoadingState />
          ) : !data ? (
            <ErrorState message={error ?? ''} onRetry={reload} />
          ) : (
            <EmptyState
              title="Aún no tienes análisis"
              message="Crea el primero para conocer tu salud financiera y tu nivel de deuda."
            />
          )
        }
      />
      <FloatingButton
        label="Nuevo análisis"
        bottom={layout.floatingBottom}
        onPress={() => router.push('/analysis/new')}
      />
    </ThemedView>
  );
}

const styles = StyleSheet.create({
  flex: {
    flex: 1,
  },
  header: {
    gap: Spacing.one,
    marginBottom: Spacing.two,
  },
});

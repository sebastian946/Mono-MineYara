import { router } from 'expo-router';
import { FlatList, RefreshControl, StyleSheet, View } from 'react-native';

import { PlanCard } from '@/components/cards';
import { AdBanner } from '@/components/ad-banner';
import { ThemedText } from '@/components/themed-text';
import { ThemedView } from '@/components/themed-view';
import { Button } from '@/components/ui/button';
import { Banner, EmptyState, ErrorState, LoadingState } from '@/components/ui/feedback';
import { useTabListLayout } from '@/components/ui/screen';
import { Spacing } from '@/constants/theme';
import { useQuery } from '@/hooks/use-query';
import { useTheme } from '@/hooks/use-theme';
import { api, type Plan } from '@/lib/api';

const keyExtractor = (plan: Plan) => String(plan.id);
const renderItem = ({ item }: { item: Plan }) => <PlanCard plan={item} />;

export default function PlansScreen() {
  const theme = useTheme();
  const layout = useTabListLayout();
  const { data, error, loading, refreshing, reload, refresh } = useQuery('plans', api.listPlans);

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
            <ThemedText type="title">Planes</ThemedText>
            <ThemedText themeColor="textSecondary">
              Los pasos que Yara armó para cada una de tus metas.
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
              title="Aún no tienes planes"
              message="Un plan nace de un análisis: abre uno, elige tu meta y Yara te da los pasos."
              action={
                <Button label="Ir a mis análisis" onPress={() => router.navigate('/analyses')} />
              }
            />
          )
        }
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

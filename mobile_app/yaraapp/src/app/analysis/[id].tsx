import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { NumberedList, PlanCard } from '@/components/cards';
import { ScoreGauge } from '@/components/score-gauge';
import { ThemedText } from '@/components/themed-text';
import { Button } from '@/components/ui/button';
import { Badge, Banner, Card, ErrorState, LoadingState, YaraSays } from '@/components/ui/feedback';
import { Screen } from '@/components/ui/screen';
import { Spacing } from '@/constants/theme';
import { useQuery } from '@/hooks/use-query';
import { useTheme } from '@/hooks/use-theme';
import { api, errorMessage } from '@/lib/api';
import { confirmDestructive } from '@/lib/confirm';
import { successFeedback } from '@/lib/haptics';
import { DEBT_LEVEL, formatDate, formatMoney, formatRatio } from '@/lib/format';

export default function AnalysisScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const analysisId = Number(id);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState<string | null>(null);

  const { data, error, loading, refreshing, reload, refresh } = useQuery(
    `analysis-${analysisId}`,
    async () => {
      const [analysis, plans] = await Promise.all([
        api.getAnalysis(analysisId),
        api.listAnalysisPlans(analysisId),
      ]);
      return { analysis, plans };
    },
  );

  if (retrying) {
    return (
      <Screen centered>
        <LoadingState message="Yara está analizando tus finanzas otra vez. Puede tardar hasta un minuto; no cierres la app." />
      </Screen>
    );
  }
  if (loading) {
    return (
      <Screen centered>
        <LoadingState />
      </Screen>
    );
  }
  if (!data) {
    return (
      <Screen centered>
        <ErrorState message={error ?? ''} onRetry={reload} />
      </Screen>
    );
  }

  const { analysis, plans } = data;
  const completed = analysis.status === 'completed' && analysis.score !== null;
  const failed = analysis.status === 'failed';
  const hasDeficit = Number(analysis.deficit) > 0;

  async function retry() {
    setRetryError(null);
    setRetrying(true);
    try {
      await api.retryAnalysis(analysisId);
      successFeedback();
      reload();
    } catch (e) {
      setRetryError(errorMessage(e));
    } finally {
      setRetrying(false);
    }
  }

  async function remove() {
    const confirmed = await confirmDestructive({
      title: '¿Eliminar este análisis?',
      message:
        plans.length > 0
          ? 'También se eliminarán los planes creados a partir de él. Esto no se puede deshacer.'
          : 'Esto no se puede deshacer.',
      confirmLabel: 'Eliminar',
    });
    if (!confirmed) return;
    setDeleteError(null);
    setDeleting(true);
    try {
      await api.deleteAnalysis(analysisId);
      router.back();
    } catch (e) {
      setDeleteError(errorMessage(e));
      setDeleting(false);
    }
  }

  return (
    <Screen
      refreshing={refreshing}
      onRefresh={refresh}
      footer={
        completed ? (
          <Button
            label="Crear un plan con este análisis"
            onPress={() => router.push({ pathname: '/plan/new', params: { analysisId } })}
          />
        ) : failed ? (
          <Button label="Pedirle a Yara que lo intente de nuevo" onPress={retry} />
        ) : undefined
      }>
      <ThemedText themeColor="textSecondary">Del {formatDate(analysis.created_at)}</ThemedText>

      {error ? <Banner message={error} /> : null}
      {retryError ? <Banner message={retryError} /> : null}

      {completed ? (
        <Card variant="elevated" style={styles.block}>
          <View style={styles.cardHeader}>
            <ThemedText type="smallBold" themeColor="textSecondary">
              Salud financiera
            </ThemedText>
            <Badge {...DEBT_LEVEL[analysis.debt_level]} />
          </View>
          <ScoreGauge score={analysis.score ?? 0} />
          {analysis.summary ? <ThemedText>{analysis.summary}</ThemedText> : null}
        </Card>
      ) : (
        <Banner
          color="warning"
          message={
            failed
              ? 'Yara no pudo terminar el diagnóstico de este análisis. Tus números están guardados abajo; pídele que lo intente de nuevo.'
              : 'Yara todavía está trabajando en este análisis. Desliza hacia abajo en un momento para ver si ya terminó.'
          }
        />
      )}

      {hasDeficit ? (
        <Banner
          message={`Cada mes gastas ${formatMoney(analysis.deficit, analysis.currency)} más de lo que recibes.`}
        />
      ) : null}

      <Card>
        <Row label="Ingresos al mes" value={formatMoney(analysis.monthly_income, analysis.currency)} />
        <Row label="Gastos al mes" value={formatMoney(analysis.monthly_expenses, analysis.currency)} />
        <Row label="Pagos de deudas al mes" value={formatMoney(analysis.monthly_debt_payments, analysis.currency)} />
        <Row label="Lo que te queda" value={formatMoney(analysis.monthly_balance, analysis.currency)} strong />
        <Row label="Deuda total" value={formatMoney(analysis.total_debt, analysis.currency)} />
        <Row
          label="Ingreso que se va en deudas"
          value={formatRatio(analysis.debt_to_income_ratio)}
          last
        />
      </Card>

      {analysis.recommendations.length > 0 ? (
        <View style={styles.block}>
          <YaraSays message="Esto es lo que haría yo con tus números:" />
          <Card variant="pastel">
            <NumberedList items={analysis.recommendations} />
          </Card>
        </View>
      ) : null}

      {analysis.debts.length > 0 ? (
        <View style={styles.block}>
          <ThemedText type="heading">Tus deudas</ThemedText>
          <Card>
            {analysis.debts.map((debt, index) => (
              <Row
                key={debt.id}
                label={debt.name}
                detail={`${Number(debt.interest_rate)} % · hasta ${formatDate(debt.due_date)}`}
                value={formatMoney(debt.amount, analysis.currency)}
                last={index === analysis.debts.length - 1}
              />
            ))}
          </Card>
        </View>
      ) : null}

      {analysis.savings.length > 0 ? (
        <View style={styles.block}>
          <ThemedText type="heading">Tus ahorros</ThemedText>
          <Card>
            {analysis.savings.map((saving, index) => (
              <Row
                key={index}
                label={saving.name}
                value={formatMoney(saving.amount, analysis.currency)}
                last={index === analysis.savings.length - 1}
              />
            ))}
          </Card>
        </View>
      ) : null}

      {plans.length > 0 ? (
        <View style={styles.block}>
          <ThemedText type="heading">Planes de este análisis</ThemedText>
          {plans.map((plan) => (
            <PlanCard key={plan.id} plan={plan} />
          ))}
        </View>
      ) : null}

      <View style={styles.dangerZone}>
        {deleteError ? <Banner message={deleteError} /> : null}
        <Button label="Eliminar análisis" variant="danger" onPress={remove} loading={deleting} />
      </View>
    </Screen>
  );
}

type RowProps = {
  label: string;
  value: string;
  detail?: string;
  strong?: boolean;
  last?: boolean;
};

function Row({ label, value, detail, strong = false, last = false }: RowProps) {
  const theme = useTheme();
  return (
    <View
      style={[
        styles.row,
        !last && { borderBottomColor: theme.border, borderBottomWidth: StyleSheet.hairlineWidth },
      ]}>
      <View style={styles.rowLabel}>
        <ThemedText type={strong ? 'bold' : 'default'}>{label}</ThemedText>
        {detail ? (
          <ThemedText type="small" themeColor="textSecondary">
            {detail}
          </ThemedText>
        ) : null}
      </View>
      <ThemedText type="bold">{value}</ThemedText>
    </View>
  );
}

const styles = StyleSheet.create({
  block: {
    gap: Spacing.three,
  },
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.two,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.three,
    paddingVertical: Spacing.two + 2,
  },
  rowLabel: {
    flex: 1,
  },
  dangerZone: {
    gap: Spacing.two,
    marginTop: Spacing.four,
  },
});

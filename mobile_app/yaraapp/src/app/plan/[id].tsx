import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { NumberedList } from '@/components/cards';
import { ThemedText } from '@/components/themed-text';
import { Button } from '@/components/ui/button';
import { Badge, Banner, Card, ErrorState, LoadingState, YaraSays } from '@/components/ui/feedback';
import { Screen } from '@/components/ui/screen';
import { Segmented } from '@/components/ui/segmented';
import { Spacing } from '@/constants/theme';
import { useQuery } from '@/hooks/use-query';
import { api, errorMessage, type Plan, type PlanStatus } from '@/lib/api';
import { confirmDestructive } from '@/lib/confirm';
import { GOALS, PLAN_STATUS, formatDate, formatMoney } from '@/lib/format';
import { successFeedback } from '@/lib/haptics';

// The chosen status lights up in its own color, like a status cell.
const STATUS_OPTIONS = (['pending', 'in_progress', 'completed'] as const).map((value) => ({
  value,
  label: PLAN_STATUS[value].label,
  fill: PLAN_STATUS[value].color,
}));

const STATUS_MESSAGE: Record<PlanStatus, string> = {
  pending: 'Tu plan está listo. Cuando des el primer paso, márcalo como «En curso».',
  in_progress: '¡Vas en camino! Un paso a la vez; aquí sigo para acompañarte.',
  completed: '¡Lo lograste! Completaste este plan. Estoy orgullosa de ti.',
};

export default function PlanScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const planId = Number(id);
  const { data, error, loading, refreshing, reload, refresh } = useQuery(`plan-${planId}`, () =>
    api.getPlan(planId),
  );
  // The status the user just picked, shown right away while the API confirms it.
  const [pendingStatus, setPendingStatus] = useState<PlanStatus | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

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

  const plan = data;
  const status = pendingStatus ?? plan.status;

  async function changeStatus(next: PlanStatus) {
    if (next === status || pendingStatus) return;
    setActionError(null);
    setPendingStatus(next);
    try {
      await api.updatePlanStatus(planId, next);
      if (next === 'completed') successFeedback();
      await reload();
    } catch (e) {
      setActionError(errorMessage(e));
    } finally {
      setPendingStatus(null);
    }
  }

  async function remove() {
    const confirmed = await confirmDestructive({
      title: '¿Eliminar este plan?',
      message: 'Esto no se puede deshacer.',
      confirmLabel: 'Eliminar',
    });
    if (!confirmed) return;
    setActionError(null);
    setDeleting(true);
    try {
      await api.deletePlan(planId);
      router.back();
    } catch (e) {
      setActionError(errorMessage(e));
      setDeleting(false);
    }
  }

  return (
    <Screen refreshing={refreshing} onRefresh={refresh}>
      <View style={styles.header}>
        <Badge label={GOALS[plan.goal].label} />
        <ThemedText type="title">{plan.name}</ThemedText>
        <ThemedText themeColor="textSecondary">{plan.description}</ThemedText>
        <GoalDetail plan={plan} />
      </View>

      {error ? <Banner message={error} /> : null}

      <YaraSays message={STATUS_MESSAGE[status]} />

      <View style={styles.block}>
        <ThemedText type="heading">¿Cómo vas?</ThemedText>
        <Segmented
          accessibilityLabel="Estado del plan"
          options={STATUS_OPTIONS}
          value={status}
          onChange={(next) => void changeStatus(next)}
        />
        {plan.started_at ? (
          <ThemedText type="small" themeColor="textSecondary">
            Empezaste el {formatDate(plan.started_at)}
            {plan.completed_at ? ` y lo completaste el ${formatDate(plan.completed_at)}` : ''}.
          </ThemedText>
        ) : null}
        {actionError ? <Banner message={actionError} /> : null}
      </View>

      <View style={styles.block}>
        <ThemedText type="heading">Pasos</ThemedText>
        <Card>
          <NumberedList items={plan.steps} />
        </Card>
      </View>

      {plan.recommendations.length > 0 ? (
        <View style={styles.block}>
          <ThemedText type="heading">Consejos de Yara</ThemedText>
          <Card variant="pastel">
            <NumberedList items={plan.recommendations} />
          </Card>
        </View>
      ) : null}

      <Button
        label="Ver el análisis de este plan"
        variant="secondary"
        onPress={() => router.push({ pathname: '/analysis/[id]', params: { id: plan.analysis_id } })}
      />

      <View style={styles.dangerZone}>
        <Button label="Eliminar plan" variant="danger" onPress={remove} loading={deleting} />
      </View>
    </Screen>
  );
}

/** The purchase or saving target the plan was built for, when it has one. */
function GoalDetail({ plan }: { plan: Plan }) {
  let text: string | null = null;
  if (plan.purchase) {
    const { name, price, timeframe_months: months } = plan.purchase;
    text = `${name} · ${formatMoney(price, plan.currency)} en ${months} ${months === 1 ? 'mes' : 'meses'}`;
  } else if (plan.saving_goal) {
    const { name, target_amount: target, target_date: date } = plan.saving_goal;
    text = `${name} · ${formatMoney(target, plan.currency)}${date ? ` para el ${formatDate(date)}` : ''}`;
  }
  return text ? <ThemedText type="smallBold">{text}</ThemedText> : null;
}

const styles = StyleSheet.create({
  header: {
    gap: Spacing.two,
  },
  block: {
    gap: Spacing.three,
  },
  dangerZone: {
    marginTop: Spacing.four,
  },
});

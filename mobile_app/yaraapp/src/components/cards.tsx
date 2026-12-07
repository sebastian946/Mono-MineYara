import { router } from 'expo-router';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { ThemedText } from '@/components/themed-text';
import { Badge, Card } from '@/components/ui/feedback';
import { Icon, type IconName } from '@/components/ui/icon';
import { PressableScale } from '@/components/ui/pressable-scale';
import { Fonts, Radius, Spacing, onColor } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import type { Analysis, GoalType, Plan } from '@/lib/api';
import {
  ANALYSIS_STATUS,
  DEBT_LEVEL,
  GOALS,
  PLAN_STATUS,
  formatDate,
  formatMoney,
  scoreColor,
} from '@/lib/format';

export const GOAL_ICON: Record<GoalType, IconName> = {
  debt: 'debt',
  purchase: 'purchase',
  saving: 'saving',
  income: 'income',
};

type RowCardProps = {
  onPress: () => void;
  accessibilityLabel: string;
  leading: ReactNode;
  children: ReactNode;
};

/** A tappable card for lists: something on the left, text in the middle, a chevron. */
function RowCard({ onPress, accessibilityLabel, leading, children }: RowCardProps) {
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      onPress={onPress}
      scaleTo={0.98}>
      <Card style={styles.row}>
        {leading}
        <View style={styles.rowBody}>{children}</View>
        <Icon name="chevron" size={16} color="textSecondary" />
      </Card>
    </PressableScale>
  );
}

export function AnalysisCard({ analysis }: { analysis: Analysis }) {
  const theme = useTheme();
  const completed = analysis.status === 'completed' && analysis.score !== null;
  const date = formatDate(analysis.created_at);
  const scoreFill = scoreColor(analysis.score ?? 0);

  return (
    <RowCard
      accessibilityLabel={
        completed
          ? `Análisis del ${date}, puntaje ${analysis.score} de 100`
          : `Análisis del ${date}, ${ANALYSIS_STATUS[analysis.status].label}`
      }
      onPress={() => router.push({ pathname: '/analysis/[id]', params: { id: analysis.id } })}
      leading={
        completed ? (
          // The score as a status cell: filled with the color of its reading.
          <View style={[styles.leading, { backgroundColor: theme[scoreFill] }]}>
            <ThemedText type="heading" style={{ color: onColor(scoreFill) }}>
              {analysis.score}
            </ThemedText>
          </View>
        ) : (
          <View style={[styles.leading, { backgroundColor: theme.backgroundSelected }]}>
            <Icon name="alert" color="textSecondary" />
          </View>
        )
      }>
      <ThemedText type="bold">Análisis del {date}</ThemedText>
      <ThemedText type="small" themeColor="textSecondary">
        {Number(analysis.deficit) > 0
          ? `Te faltan ${formatMoney(analysis.deficit, analysis.currency)} al mes`
          : `Te quedan ${formatMoney(analysis.monthly_balance, analysis.currency)} al mes`}
      </ThemedText>
      {completed ? (
        <Badge {...DEBT_LEVEL[analysis.debt_level]} />
      ) : (
        <Badge {...ANALYSIS_STATUS[analysis.status]} />
      )}
    </RowCard>
  );
}

export function PlanCard({ plan }: { plan: Plan }) {
  const theme = useTheme();

  return (
    <RowCard
      accessibilityLabel={`Plan ${plan.name}, ${PLAN_STATUS[plan.status].label}`}
      onPress={() => router.push({ pathname: '/plan/[id]', params: { id: plan.id } })}
      leading={
        <View style={[styles.leading, { backgroundColor: theme.pastel }]}>
          <Icon name={GOAL_ICON[plan.goal]} color="text" />
        </View>
      }>
      <ThemedText type="bold" numberOfLines={2}>
        {plan.name}
      </ThemedText>
      <ThemedText type="small" themeColor="textSecondary">
        {GOALS[plan.goal].label}
      </ThemedText>
      <Badge {...PLAN_STATUS[plan.status]} />
    </RowCard>
  );
}

/** The agent's recommendations or a plan's steps, numbered in order. */
export function NumberedList({ items }: { items: string[] }) {
  const theme = useTheme();
  return (
    <View style={styles.list}>
      {items.map((item, index) => (
        <View key={index} style={styles.listItem}>
          <View style={[styles.number, { backgroundColor: theme.pastel }]}>
            <ThemedText type="smallBold" style={styles.numberText}>
              {index + 1}
            </ThemedText>
          </View>
          <ThemedText style={styles.listText}>{item}</ThemedText>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.three,
  },
  rowBody: {
    flex: 1,
    gap: Spacing.one,
  },
  leading: {
    width: 52,
    height: 52,
    borderRadius: Radius.medium,
    alignItems: 'center',
    justifyContent: 'center',
  },
  list: {
    gap: Spacing.three,
  },
  listItem: {
    flexDirection: 'row',
    gap: Spacing.three,
  },
  number: {
    width: 28,
    height: 28,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
  },
  numberText: {
    fontFamily: Fonts.semibold,
  },
  listText: {
    flex: 1,
  },
});

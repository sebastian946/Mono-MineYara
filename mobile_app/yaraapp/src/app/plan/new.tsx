import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { GOAL_ICON } from '@/components/cards';
import { ThemedText } from '@/components/themed-text';
import { Button } from '@/components/ui/button';
import { Banner, ErrorState, LoadingState } from '@/components/ui/feedback';
import { Icon } from '@/components/ui/icon';
import { PressableScale } from '@/components/ui/pressable-scale';
import { Screen } from '@/components/ui/screen';
import { AmountField, TextField } from '@/components/ui/text-field';
import { MinTouchSize, Radius, Spacing } from '@/constants/theme';
import { useQuery } from '@/hooks/use-query';
import { useTheme } from '@/hooks/use-theme';
import { api, errorMessage, type GoalType, type PlanCreate } from '@/lib/api';
import { GOALS, formatMoney, maskDate, parseDate } from '@/lib/format';
import { selectionFeedback, successFeedback } from '@/lib/haptics';

const GOAL_ORDER: GoalType[] = ['debt', 'purchase', 'saving', 'income'];

export default function NewPlanScreen() {
  const params = useLocalSearchParams<{ analysisId: string }>();
  const analysisId = Number(params.analysisId);
  const { data: analysis, error: loadError, loading, reload } = useQuery(
    `plan-new-${analysisId}`,
    () => api.getAnalysis(analysisId),
  );

  const [goal, setGoal] = useState<GoalType | null>(null);
  // null = every debt.
  const [targetDebtId, setTargetDebtId] = useState<number | null>(null);
  const [name, setName] = useState('');
  const [amount, setAmount] = useState('');
  const [months, setMonths] = useState('');
  const [targetDate, setTargetDate] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (loading) {
    return (
      <Screen centered>
        <LoadingState />
      </Screen>
    );
  }
  if (!analysis) {
    return (
      <Screen centered>
        <ErrorState message={loadError ?? ''} onRetry={reload} />
      </Screen>
    );
  }
  if (submitting) {
    return (
      <Screen centered>
        <LoadingState message="Yara está armando tu plan. Puede tardar hasta un minuto; no cierres la app." />
      </Screen>
    );
  }

  /** The request for the chosen goal, or the reason it cannot be sent yet. */
  function buildPlan(): PlanCreate | string {
    if (!goal) {
      return 'Elige una meta para tu plan.';
    }
    const base = { analysis_id: analysisId, goal };
    if (goal === 'debt') {
      return { ...base, target_debt_id: targetDebtId };
    }
    if (goal === 'purchase') {
      if (!name.trim() || amount === '' || !(Number(months) > 0)) {
        return 'Dinos qué quieres comprar, cuánto cuesta y en cuántos meses.';
      }
      return {
        ...base,
        purchase: { name: name.trim(), price: amount, timeframe_months: Number(months) },
      };
    }
    if (goal === 'saving') {
      if (!name.trim() || !(Number(amount) > 0)) {
        return 'Ponle un nombre a tu meta y cuánto quieres ahorrar.';
      }
      const isoDate = targetDate ? parseDate(targetDate) : null;
      if (targetDate && !isoDate) {
        return 'Revisa la fecha: debe ser día/mes/año, por ejemplo 31/12/2027.';
      }
      return {
        ...base,
        saving_goal: { name: name.trim(), target_amount: amount, target_date: isoDate },
      };
    }
    return base;
  }

  async function submit() {
    const plan = buildPlan();
    if (typeof plan === 'string') {
      setError(plan);
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const created = await api.createPlan(plan);
      successFeedback();
      router.replace({ pathname: '/plan/[id]', params: { id: created.id } });
    } catch (e) {
      setError(errorMessage(e));
      setSubmitting(false);
    }
  }

  function chooseGoal(next: GoalType) {
    setGoal(next);
    setError(null);
    // The fields are shared between goals, so they start empty for each one.
    setName('');
    setAmount('');
    setMonths('');
    setTargetDate('');
    setTargetDebtId(null);
  }

  return (
    <Screen footer={<Button label="Crear mi plan" onPress={submit} disabled={!goal} />}>
      <View style={styles.intro}>
        <ThemedText type="title">¿Qué quieres lograr?</ThemedText>
        <ThemedText themeColor="textSecondary">
          Yara arma los pasos usando los números de tu análisis.
        </ThemedText>
      </View>

      <View accessibilityRole="radiogroup" style={styles.options}>
        {GOAL_ORDER.map((option) => (
          <Option
            key={option}
            selected={goal === option}
            onPress={() => chooseGoal(option)}
            title={GOALS[option].label}
            detail={GOALS[option].hint}
            icon={<Icon name={GOAL_ICON[option]} color={goal === option ? 'primary' : 'textSecondary'} />}
          />
        ))}
      </View>

      {goal === 'debt' ? (
        analysis.debts.length > 0 ? (
          <View style={styles.options}>
            <ThemedText type="heading">¿Cuál quieres pagar primero?</ThemedText>
            <View accessibilityRole="radiogroup" style={styles.options}>
              <Option
                selected={targetDebtId === null}
                onPress={() => setTargetDebtId(null)}
                title="Todas mis deudas"
                detail="Yara decide el mejor orden."
              />
              {analysis.debts.map((debt) => (
                <Option
                  key={debt.id}
                  selected={targetDebtId === debt.id}
                  onPress={() => setTargetDebtId(debt.id)}
                  title={debt.name}
                  detail={`${formatMoney(debt.amount, analysis.currency)} · ${Number(debt.interest_rate)} %`}
                />
              ))}
            </View>
          </View>
        ) : (
          <Banner
            color="warning"
            message="Este análisis no tiene deudas registradas. Puedes crear el plan igual, o hacer un análisis nuevo que las incluya."
          />
        )
      ) : null}

      {goal === 'purchase' ? (
        <>
          <TextField
            label="¿Qué quieres comprar?"
            value={name}
            onChangeText={setName}
            placeholder="Una moto, un computador…"
          />
          <AmountField
            label="¿Cuánto cuesta?"
            value={amount}
            onChangeText={setAmount}
            currency={analysis.currency}
          />
          <TextField
            label="¿En cuántos meses?"
            value={months}
            onChangeText={(text) => setMonths(text.replace(/\D/g, '').slice(0, 3))}
            keyboardType="number-pad"
            placeholder="12"
          />
        </>
      ) : null}

      {goal === 'saving' ? (
        <>
          <TextField
            label="¿Para qué quieres ahorrar?"
            value={name}
            onChangeText={setName}
            placeholder="Fondo de emergencia, un viaje…"
          />
          <AmountField
            label="¿Cuánto quieres juntar?"
            value={amount}
            onChangeText={setAmount}
            currency={analysis.currency}
          />
          <TextField
            label="¿Para cuándo? (opcional)"
            value={targetDate}
            onChangeText={(text) => setTargetDate(maskDate(text))}
            keyboardType="number-pad"
            placeholder="DD/MM/AAAA"
            maxLength={10}
          />
        </>
      ) : null}

      {error ? <Banner message={error} /> : null}
    </Screen>
  );
}

type OptionProps = {
  selected: boolean;
  onPress: () => void;
  title: string;
  detail: string;
  icon?: React.ReactNode;
};

function Option({ selected, onPress, title, detail, icon }: OptionProps) {
  const theme = useTheme();
  return (
    <PressableScale
      accessibilityRole="radio"
      accessibilityState={{ selected }}
      accessibilityLabel={`${title}. ${detail}`}
      haptic={false}
      scaleTo={0.98}
      onPress={() => {
        selectionFeedback();
        onPress();
      }}
      style={[
        styles.option,
        {
          backgroundColor: selected ? theme.pastelMist : theme.backgroundElement,
          borderColor: selected ? theme.primary : theme.border,
        },
      ]}>
      {icon}
      <View style={styles.optionText}>
        <ThemedText type="bold">{title}</ThemedText>
        <ThemedText type="small" themeColor="textSecondary">
          {detail}
        </ThemedText>
      </View>
      {selected ? <Icon name="check" color="primary" /> : null}
    </PressableScale>
  );
}

const styles = StyleSheet.create({
  intro: {
    gap: Spacing.one,
  },
  options: {
    gap: Spacing.two + 2,
  },
  option: {
    minHeight: MinTouchSize + 16,
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.three,
    borderWidth: 1.5,
    borderRadius: Radius.medium + 4,
    paddingHorizontal: Spacing.three,
    paddingVertical: Spacing.two + 4,
  },
  optionText: {
    flex: 1,
  },
});

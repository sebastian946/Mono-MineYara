import * as DocumentPicker from 'expo-document-picker';
import { router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { BackHandler, Pressable, StyleSheet, View } from 'react-native';

import { CurrencyPicker } from '@/components/currency-picker';
import { ThemedText } from '@/components/themed-text';
import { Button } from '@/components/ui/button';
import { Banner, Card, LoadingState } from '@/components/ui/feedback';
import { Icon } from '@/components/ui/icon';
import { Screen } from '@/components/ui/screen';
import { AmountField, TextField } from '@/components/ui/text-field';
import { MinTouchSize, Radius, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { api, errorMessage, type AnalysisCreate, type Currency, type Statement } from '@/lib/api';
import { DEFAULT_CURRENCY, isCurrency, maskDate, parseDate, sanitizeAmount } from '@/lib/format';
import { successFeedback } from '@/lib/haptics';
import { loadPreference, savePreference } from '@/lib/preferences';

type DebtDraft = { key: number; name: string; amount: string; rate: string; dueDate: string };
type SavingDraft = { key: number; name: string; amount: string };

/** "3500000.00" from the API, as the amount fields hold it ("3500000"). */
function toAmountField(value: string): string {
  return sanitizeAmount(value).replace(/\.0{1,2}$/, '');
}

// One question group per step, so the keyboard never hides half of a long form.
const STEPS = [
  { title: 'Tu mes', subtitle: 'Lo que entra y lo que sale en un mes normal.' },
  { title: 'Tus deudas', subtitle: 'Agrega cada deuda que tengas hoy. Si no tienes, continúa.' },
  { title: 'Ahorros y contexto', subtitle: 'Lo que ya tienes guardado y lo que Yara deba saber.' },
];

export default function NewAnalysisScreen() {
  const [step, setStep] = useState(0);
  const [currency, setCurrency] = useState<Currency>(DEFAULT_CURRENCY);
  // Until the user picks one, the form starts on the currency of their last analysis.
  const currencyTouched = useRef(false);
  const [income, setIncome] = useState('');
  const [expenses, setExpenses] = useState('');
  const [debtPayments, setDebtPayments] = useState('');
  const [debts, setDebts] = useState<DebtDraft[]>([]);
  const [savings, setSavings] = useState<SavingDraft[]>([]);
  const [description, setDescription] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [importing, setImporting] = useState(false);
  const [statement, setStatement] = useState<Statement | null>(null);
  const nextKey = useRef(1);

  useEffect(() => {
    let cancelled = false;
    loadPreference('currency').then((stored) => {
      if (!cancelled && !currencyTouched.current && isCurrency(stored)) {
        setCurrency(stored);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // Android's back button walks back through the steps instead of discarding the form.
  useEffect(() => {
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => {
      if (submitting || importing) return true;
      if (step === 0) return false;
      setError(null);
      setStep(step - 1);
      return true;
    });
    return () => subscription.remove();
  }, [step, submitting, importing]);

  /** Let Yara read a bank statement and fill in the first step with what it finds. */
  async function importStatement() {
    const picked = await DocumentPicker.getDocumentAsync({
      type: ['application/pdf', 'text/csv', 'text/comma-separated-values', 'text/plain'],
      copyToCacheDirectory: true,
    });
    if (picked.canceled || !picked.assets[0]) return;
    setError(null);
    setImporting(true);
    try {
      const read = await api.readStatement(picked.assets[0], currency);
      if (read.currency) {
        currencyTouched.current = true;
        setCurrency(read.currency);
      }
      setIncome(toAmountField(read.monthly_income));
      setExpenses(toAmountField(read.monthly_expenses));
      setDebtPayments(read.monthly_debt_payments === '0.00' ? '' : toAmountField(read.monthly_debt_payments));
      if (!description.trim()) {
        setDescription(read.description);
      }
      setStatement(read);
      successFeedback();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setImporting(false);
    }
  }

  function updateDebt(key: number, changes: Partial<DebtDraft>) {
    setDebts((list) => list.map((debt) => (debt.key === key ? { ...debt, ...changes } : debt)));
  }

  function updateSaving(key: number, changes: Partial<SavingDraft>) {
    setSavings((list) => list.map((saving) => (saving.key === key ? { ...saving, ...changes } : saving)));
  }

  /** The problem with the current step, or null when it can move on. */
  function validateStep(): string | null {
    if (step === 0 && (income === '' || expenses === '')) {
      return 'Escribe tus ingresos y tus gastos del mes (puede ser 0).';
    }
    if (step === 1) {
      for (const debt of debts) {
        if (!debt.name.trim() || debt.amount === '') {
          return 'A cada deuda le hace falta un nombre y cuánto debes.';
        }
        if (!parseDate(debt.dueDate)) {
          return `Revisa la fecha de "${debt.name.trim()}": debe ser día/mes/año, por ejemplo 31/12/2027.`;
        }
      }
    }
    if (step === 2 && savings.some((saving) => !saving.name.trim() || saving.amount === '')) {
      return 'A cada ahorro le hace falta un nombre y un monto.';
    }
    return null;
  }

  async function next() {
    const problem = validateStep();
    setError(problem);
    if (problem) return;
    if (step < STEPS.length - 1) {
      setStep(step + 1);
      return;
    }

    const payload: AnalysisCreate = {
      currency,
      monthly_income: income,
      monthly_expenses: expenses,
      monthly_debt_payments: debtPayments || '0',
      description: description.trim(),
      debts: debts.map((debt) => ({
        name: debt.name.trim(),
        amount: debt.amount,
        interest_rate: debt.rate || '0',
        due_date: parseDate(debt.dueDate) ?? '',
      })),
      savings: savings.map((saving) => ({ name: saving.name.trim(), amount: saving.amount })),
    };
    setSubmitting(true);
    try {
      const analysis = await api.createAnalysis(payload);
      void savePreference('currency', currency);
      successFeedback();
      // Replace, so going back from the result does not return to a filled-in form.
      router.replace({ pathname: '/analysis/[id]', params: { id: analysis.id } });
    } catch (e) {
      setError(errorMessage(e));
      setSubmitting(false);
    }
  }

  if (importing) {
    return (
      <Screen centered>
        <LoadingState message="Yara está leyendo tu extracto. Puede tardar hasta un minuto; no cierres la app." />
      </Screen>
    );
  }

  if (submitting) {
    return (
      <Screen centered>
        <LoadingState message="Yara está analizando tus finanzas. Puede tardar hasta un minuto; no cierres la app." />
      </Screen>
    );
  }

  const isLast = step === STEPS.length - 1;

  return (
    <Screen
      footer={
        <>
          <Button label={isLast ? 'Analizar mis finanzas' : 'Continuar'} onPress={next} />
          {step > 0 ? (
            <Button
              label="Atrás"
              variant="ghost"
              onPress={() => {
                setError(null);
                setStep(step - 1);
              }}
            />
          ) : null}
        </>
      }>
      <StepHeader step={step} />

      {step === 0 ? (
        <>
          {statement ? (
            <Card variant="pastel" style={styles.item}>
              <ThemedText type="heading">Yara leyó tu extracto</ThemedText>
              <ThemedText type="small" themeColor="textSecondary">
                Llenó tus cifras del mes. Revísalas y corrige lo que no cuadre antes de continuar.
              </ThemedText>
              {statement.findings.slice(0, 3).map((finding) => (
                <ThemedText key={finding} type="small">
                  • {finding}
                </ThemedText>
              ))}
            </Card>
          ) : (
            <Card variant="pastel" style={styles.item}>
              <ThemedText type="heading">¿Tienes tu extracto bancario?</ThemedText>
              <ThemedText type="small" themeColor="textSecondary">
                Súbelo en PDF o CSV y Yara llenará estas cifras por ti. El archivo no se guarda.
              </ThemedText>
              <Button label="Importar extracto" variant="secondary" onPress={importStatement} />
            </Card>
          )}
          <CurrencyPicker
            value={currency}
            onChange={(next) => {
              currencyTouched.current = true;
              setCurrency(next);
            }}
          />
          <AmountField
            currency={currency}
            label="Ingresos al mes"
            value={income}
            onChangeText={setIncome}
            hint="Todo lo que recibes: salario, ventas, ayudas."
          />
          <AmountField
            currency={currency}
            label="Gastos al mes"
            value={expenses}
            onChangeText={setExpenses}
            hint="Vivienda, comida, transporte, servicios. Sin contar pagos de deudas."
          />
          <AmountField
            currency={currency}
            label="Pagos de deudas al mes"
            value={debtPayments}
            onChangeText={setDebtPayments}
            hint="La suma de las cuotas que pagas cada mes. Déjalo vacío si no tienes."
          />
        </>
      ) : null}

      {step === 1 ? (
        <>
          {debts.map((debt, index) => (
            <Card key={debt.key} style={styles.item}>
              <ItemHeader
                title={`Deuda ${index + 1}`}
                onRemove={() => setDebts((list) => list.filter((other) => other.key !== debt.key))}
              />
              <TextField
                label="Nombre"
                value={debt.name}
                onChangeText={(name) => updateDebt(debt.key, { name })}
                placeholder="Tarjeta de crédito, préstamo…"
              />
              <AmountField
                currency={currency}
                label="Cuánto debes"
                value={debt.amount}
                onChangeText={(amount) => updateDebt(debt.key, { amount })}
              />
              <TextField
                label="Tasa de interés (%)"
                value={debt.rate}
                onChangeText={(rate) => updateDebt(debt.key, { rate: sanitizeAmount(rate) })}
                keyboardType="decimal-pad"
                placeholder="0"
                hint="La que aparece en tu extracto o contrato."
              />
              <TextField
                label="Fecha en que termina"
                value={debt.dueDate}
                onChangeText={(dueDate) => updateDebt(debt.key, { dueDate: maskDate(dueDate) })}
                keyboardType="number-pad"
                placeholder="DD/MM/AAAA"
                maxLength={10}
              />
            </Card>
          ))}
          <Button
            label="Agregar una deuda"
            variant="secondary"
            onPress={() =>
              setDebts((list) => [
                ...list,
                { key: nextKey.current++, name: '', amount: '', rate: '', dueDate: '' },
              ])
            }
          />
        </>
      ) : null}

      {step === 2 ? (
        <>
          {savings.map((saving, index) => (
            <Card key={saving.key} style={styles.item}>
              <ItemHeader
                title={`Ahorro ${index + 1}`}
                onRemove={() =>
                  setSavings((list) => list.filter((other) => other.key !== saving.key))
                }
              />
              <TextField
                label="Nombre"
                value={saving.name}
                onChangeText={(name) => updateSaving(saving.key, { name })}
                placeholder="Fondo de emergencia, cuenta de ahorros…"
              />
              <AmountField
                currency={currency}
                label="Cuánto tienes"
                value={saving.amount}
                onChangeText={(amount) => updateSaving(saving.key, { amount })}
              />
            </Card>
          ))}
          <Button
            label="Agregar un ahorro"
            variant="secondary"
            onPress={() =>
              setSavings((list) => [...list, { key: nextKey.current++, name: '', amount: '' }])
            }
          />
          <TextField
            label="Cuéntale a Yara tu situación (opcional)"
            value={description}
            onChangeText={setDescription}
            multiline
            placeholder="Por ejemplo: mis ingresos varían cada mes, o quiero dejar de usar la tarjeta."
          />
        </>
      ) : null}

      {error ? <Banner message={error} /> : null}
    </Screen>
  );
}

function StepHeader({ step }: { step: number }) {
  const theme = useTheme();
  return (
    <View style={styles.stepHeader}>
      <View
        style={styles.progress}
        accessible
        accessibilityLabel={`Paso ${step + 1} de ${STEPS.length}`}>
        {STEPS.map((_, index) => (
          <View
            key={index}
            style={[
              styles.progressSegment,
              { backgroundColor: index <= step ? theme.primary : theme.backgroundSelected },
            ]}
          />
        ))}
      </View>
      <ThemedText type="title">{STEPS[step].title}</ThemedText>
      <ThemedText themeColor="textSecondary">{STEPS[step].subtitle}</ThemedText>
    </View>
  );
}

function ItemHeader({ title, onRemove }: { title: string; onRemove: () => void }) {
  return (
    <View style={styles.itemHeader}>
      <ThemedText type="heading">{title}</ThemedText>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Quitar ${title}`}
        onPress={onRemove}
        hitSlop={Spacing.two}
        style={({ pressed }) => [styles.remove, pressed && styles.pressed]}>
        <Icon name="close" size={18} color="textSecondary" />
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  stepHeader: {
    gap: Spacing.one,
    marginBottom: Spacing.two,
  },
  progress: {
    flexDirection: 'row',
    gap: Spacing.two,
    marginBottom: Spacing.three,
  },
  progressSegment: {
    flex: 1,
    height: 6,
    borderRadius: Radius.full,
  },
  item: {
    gap: Spacing.three,
  },
  itemHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  remove: {
    width: MinTouchSize,
    height: MinTouchSize,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pressed: {
    opacity: 0.6,
  },
});

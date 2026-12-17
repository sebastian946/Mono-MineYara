import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';

import { PlanCard } from '@/components/cards';
import { ScoreGauge } from '@/components/score-gauge';
import { AdBanner } from '@/components/ad-banner';
import { ThemedText } from '@/components/themed-text';
import { Button } from '@/components/ui/button';
import {
  Badge,
  Banner,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  YaraSays,
} from '@/components/ui/feedback';
import { Screen } from '@/components/ui/screen';
import { Spacing } from '@/constants/theme';
import { useQuery } from '@/hooks/use-query';
import { api, type Analysis } from '@/lib/api';
import { DEBT_LEVEL, formatDate, formatMoney } from '@/lib/format';

const MAX_PLANS_ON_HOME = 3;

// What Yara says after the first message, one per tap.
const TIPS = [
  'Antes de gastar en algo grande, espera 24 horas. Si mañana lo sigues queriendo, lo planeamos.',
  'Un fondo de emergencia de tres meses de gastos te quita mucho peso de encima.',
  'Paga primero la deuda con el interés más alto: es la que más te cuesta cada mes.',
  'Apartar el ahorro el mismo día que recibes tu ingreso funciona mejor que ahorrar lo que sobra.',
  'Revisa tus suscripciones: lo que no usaste el último mes, probablemente no lo necesitas.',
];

/** Yara's opening line, from the latest diagnosis. */
function greeting(latest: Analysis | undefined): string {
  if (!latest) {
    return 'Cuéntame cómo va tu mes y te digo cómo están tus finanzas. Tócame si quieres un consejo.';
  }
  if (Number(latest.deficit) > 0) {
    return `Este mes te faltan ${formatMoney(latest.deficit, latest.currency)}. Con calma: armemos un plan para cerrar esa brecha.`;
  }
  if ((latest.score ?? 0) >= 70) {
    return '¡Tus finanzas se ven saludables! Es buen momento para ponerte una meta de ahorro.';
  }
  return 'Vas avanzando. Tócame y te doy un consejo para mejorar tu puntaje.';
}

export default function HomeScreen() {
  const { data, error, loading, refreshing, reload, refresh } = useQuery('home', async () => {
    const [account, analyses, plans] = await Promise.all([
      api.getAccount(),
      api.listAnalyses(),
      api.listPlans(),
    ]);
    return { account, analyses, plans };
  });

  // null: Yara's greeting. A number: the tip she is on; each tap moves to the next.
  const [tip, setTip] = useState<number | null>(null);

  if (loading) {
    return (
      <Screen kind="tab" centered>
        <LoadingState />
      </Screen>
    );
  }
  if (!data) {
    return (
      <Screen kind="tab" centered>
        <ErrorState message={error ?? ''} onRetry={reload} />
      </Screen>
    );
  }

  const { account, analyses, plans } = data;
  // The newest analysis that has a diagnosis; analyses arrive newest first.
  const latest = analyses.find((analysis) => analysis.status === 'completed');
  const openPlans = plans.filter((plan) => plan.status !== 'completed').slice(0, MAX_PLANS_ON_HOME);
  const firstName = account.full_name.trim().split(/\s+/)[0];
  const message = tip === null ? greeting(latest) : TIPS[tip % TIPS.length];

  return (
    <Screen kind="tab" refreshing={refreshing} onRefresh={refresh}>
      <View>
        <ThemedText themeColor="textSecondary">Hola, {firstName}</ThemedText>
        <ThemedText type="title">Tus finanzas hoy</ThemedText>
      </View>

      <YaraSays message={message} onPress={() => setTip((current) => (current ?? -1) + 1)} />

      {error ? <Banner message={error} /> : null}

      {latest ? (
        <>
          <Animated.View entering={FadeInDown.duration(350)}>
            <Card variant="elevated" style={styles.diagnosis}>
              <View style={styles.cardHeader}>
                <ThemedText type="smallBold" themeColor="textSecondary">
                  Salud financiera
                </ThemedText>
                <Badge {...DEBT_LEVEL[latest.debt_level]} />
              </View>
              <ScoreGauge score={latest.score ?? 0} />
              <View style={styles.metrics}>
                <Metric
                  label={Number(latest.deficit) > 0 ? 'Te falta al mes' : 'Te queda al mes'}
                  value={formatMoney(
                    Number(latest.deficit) > 0 ? latest.deficit : latest.monthly_balance,
                    latest.currency,
                  )}
                />
                <Metric label="Deuda total" value={formatMoney(latest.total_debt, latest.currency)} />
              </View>
              <ThemedText type="small" themeColor="textSecondary">
                Según tu análisis del {formatDate(latest.created_at)}
              </ThemedText>
              <Button
                label="Ver el diagnóstico"
                variant="secondary"
                onPress={() => router.push({ pathname: '/analysis/[id]', params: { id: latest.id } })}
              />
            </Card>
          </Animated.View>

          <View style={styles.section}>
            <ThemedText type="heading">Planes en marcha</ThemedText>
            {openPlans.length > 0 ? (
              openPlans.map((plan) => <PlanCard key={plan.id} plan={plan} />)
            ) : (
              <Card variant="pastel">
                <ThemedText themeColor="textSecondary">
                  Todavía no tienes un plan activo. Elige una meta y Yara arma los pasos a partir
                  de tu análisis.
                </ThemedText>
              </Card>
            )}
          </View>

          {/* The inverted panel closes the page with its call to action. */}
          <Card variant="ink" style={styles.cta}>
            <ThemedText type="heading" themeColor="onInk">
              ¿Cuál es tu próxima meta?
            </ThemedText>
            <ThemedText type="small" themeColor="onInkSecondary">
              Salir de deudas, comprar algo, ahorrar o ganar más: Yara arma los pasos con los
              números de tu análisis.
            </ThemedText>
            <Button
              label="Crear un plan"
              onPress={() =>
                router.push({ pathname: '/plan/new', params: { analysisId: latest.id } })
              }
              style={styles.ctaButton}
            />
          </Card>
        </>
      ) : (
        <EmptyState
          title="Empecemos por un análisis"
          message="Cuéntale a Yara tus ingresos, gastos, deudas y ahorros. En unos segundos tendrás tu diagnóstico y podrás armar un plan."
          action={
            <Button label="Hacer mi primer análisis" onPress={() => router.push('/analysis/new')} />
          }
        />
      )}
      <AdBanner />
    </Screen>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.metric}>
      <ThemedText type="caption" themeColor="textSecondary">
        {label}
      </ThemedText>
      <ThemedText type="heading" numberOfLines={1} adjustsFontSizeToFit>
        {value}
      </ThemedText>
    </View>
  );
}

const styles = StyleSheet.create({
  diagnosis: {
    gap: Spacing.three,
  },
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.two,
  },
  metrics: {
    flexDirection: 'row',
    gap: Spacing.three,
  },
  metric: {
    flex: 1,
    gap: Spacing.half,
  },
  section: {
    gap: Spacing.three,
    marginTop: Spacing.two,
  },
  cta: {
    gap: Spacing.two,
    marginTop: Spacing.two,
  },
  ctaButton: {
    marginTop: Spacing.three,
  },
});

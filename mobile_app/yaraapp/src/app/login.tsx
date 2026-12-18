import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { ThemedText } from '@/components/themed-text';
import { Button } from '@/components/ui/button';
import { Banner } from '@/components/ui/feedback';
import { Screen } from '@/components/ui/screen';
import { TextField } from '@/components/ui/text-field';
import { YaraAvatar } from '@/components/yara-avatar';
import { Spacing } from '@/constants/theme';
import { useSession } from '@/context/session';
import { errorMessage } from '@/lib/api';

export default function LoginScreen() {
  const { signIn } = useSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function submit() {
    if (!email.trim() || !password) {
      setError('Escribe tu correo y tu contraseña.');
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      // On success the root layout swaps to the signed-in screens by itself.
      await signIn(email.trim(), password);
    } catch (e) {
      setError(errorMessage(e));
      setSubmitting(false);
    }
  }

  return (
    <Screen kind="tab" centered>
      <View style={styles.brand}>
        <YaraAvatar size={120} mood={error ? 'worried' : submitting ? 'thinking' : 'happy'} />
        <ThemedText type="title">Hola, soy Yara</ThemedText>
        <ThemedText themeColor="textSecondary" style={styles.tagline}>
          Tu asistente para entender tus finanzas y armar un plan.
        </ThemedText>
      </View>

      <TextField
        label="Correo"
        value={email}
        onChangeText={setEmail}
        placeholder="tu@correo.com"
        keyboardType="email-address"
        autoCapitalize="none"
        autoComplete="email"
        autoCorrect={false}
        textContentType="emailAddress"
        returnKeyType="next"
      />
      <TextField
        label="Contraseña"
        value={password}
        onChangeText={setPassword}
        secureTextEntry
        autoComplete="current-password"
        textContentType="password"
        returnKeyType="go"
        onSubmitEditing={submit}
      />

      {error ? <Banner message={error} /> : null}

      <View style={styles.actions}>
        <Button label="Iniciar sesión" onPress={submit} loading={submitting} />
        <Button
          label="¿Olvidaste tu contraseña?"
          variant="ghost"
          onPress={() =>
            router.push({ pathname: '/forgot-password', params: { email: email.trim() } })
          }
          disabled={submitting}
        />
        <Button
          label="Crear una cuenta"
          variant="ghost"
          onPress={() => router.push('/register')}
          disabled={submitting}
        />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  brand: {
    alignItems: 'center',
    gap: Spacing.two,
    marginBottom: Spacing.four,
  },
  tagline: {
    textAlign: 'center',
  },
  actions: {
    gap: Spacing.two,
    marginTop: Spacing.two,
  },
});

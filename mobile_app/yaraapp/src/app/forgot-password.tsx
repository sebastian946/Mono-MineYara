import { useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { ThemedText } from '@/components/themed-text';
import { Button } from '@/components/ui/button';
import { Banner } from '@/components/ui/feedback';
import { Screen } from '@/components/ui/screen';
import { TextField } from '@/components/ui/text-field';
import { Spacing } from '@/constants/theme';
import { useSession } from '@/context/session';
import { api, errorMessage } from '@/lib/api';
import { successFeedback } from '@/lib/haptics';

type Step = 'email' | 'code';

/**
 * Password reset in two steps: ask for a 6-digit code by email, then enter it with the new
 * password. On success the session starts right away (the root layout swaps to the app).
 */
export default function ForgotPasswordScreen() {
  const { resetPassword } = useSession();
  const params = useLocalSearchParams<{ email?: string }>();
  const [step, setStep] = useState<Step>('email');
  const [email, setEmail] = useState(params.email ?? '');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function sendCode() {
    if (!email.trim()) {
      setError('Escribe el correo de tu cuenta.');
      return;
    }
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await api.requestPasswordReset(email.trim());
      setStep('code');
      setNotice(`Si ${email.trim()} tiene una cuenta, te llegará un código. Revisa también la carpeta de spam.`);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSubmitting(false);
    }
  }

  async function changePassword() {
    if (!/^\d{6}$/.test(code)) {
      setError('El código tiene 6 dígitos.');
      return;
    }
    if (password.length < 8) {
      setError('La contraseña nueva debe tener al menos 8 caracteres.');
      return;
    }
    if (password !== confirmation) {
      setError('Las dos contraseñas no coinciden.');
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await resetPassword(email.trim(), code, password);
      successFeedback();
    } catch (e) {
      setError(errorMessage(e));
      setSubmitting(false);
    }
  }

  if (step === 'email') {
    return (
      <Screen footer={<Button label="Enviarme un código" onPress={sendCode} loading={submitting} />}>
        <View style={styles.intro}>
          <ThemedText type="title">¿Olvidaste tu contraseña?</ThemedText>
          <ThemedText themeColor="textSecondary">
            Escribe el correo de tu cuenta y te enviaremos un código de 6 dígitos para crear una
            contraseña nueva.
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
          returnKeyType="send"
          onSubmitEditing={sendCode}
        />
        {error ? <Banner message={error} /> : null}
      </Screen>
    );
  }

  return (
    <Screen
      footer={
        <>
          <Button label="Cambiar contraseña" onPress={changePassword} loading={submitting} />
          <Button label="Enviar otro código" variant="ghost" onPress={sendCode} disabled={submitting} />
        </>
      }>
      <View style={styles.intro}>
        <ThemedText type="title">Revisa tu correo</ThemedText>
        {notice ? <ThemedText themeColor="textSecondary">{notice}</ThemedText> : null}
      </View>
      <TextField
        label="Código"
        value={code}
        onChangeText={(text) => setCode(text.replace(/\D/g, '').slice(0, 6))}
        placeholder="123456"
        keyboardType="number-pad"
        autoComplete="one-time-code"
        textContentType="oneTimeCode"
        maxLength={6}
        hint="Vence en 15 minutos."
      />
      <TextField
        label="Contraseña nueva"
        value={password}
        onChangeText={setPassword}
        secureTextEntry
        autoComplete="new-password"
        textContentType="newPassword"
        hint="Al menos 8 caracteres."
      />
      <TextField
        label="Repite la contraseña nueva"
        value={confirmation}
        onChangeText={setConfirmation}
        secureTextEntry
        autoComplete="new-password"
        textContentType="newPassword"
        returnKeyType="go"
        onSubmitEditing={changePassword}
      />
      {error ? <Banner message={error} /> : null}
      <Button
        label="Usar otro correo"
        variant="ghost"
        onPress={() => {
          setError(null);
          setCode('');
          setStep('email');
        }}
        disabled={submitting}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  intro: {
    gap: Spacing.one,
    marginBottom: Spacing.two,
  },
});

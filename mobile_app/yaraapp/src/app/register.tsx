import { useState } from 'react';

import { Button } from '@/components/ui/button';
import { Banner } from '@/components/ui/feedback';
import { Screen } from '@/components/ui/screen';
import { TextField } from '@/components/ui/text-field';
import { useSession } from '@/context/session';
import { errorMessage } from '@/lib/api';

const MIN_PASSWORD = 8;

export default function RegisterScreen() {
  const { register } = useSession();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [location, setLocation] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const passwordTooShort = password.length > 0 && password.length < MIN_PASSWORD;

  async function submit() {
    if (!fullName.trim() || !email.trim() || !location.trim()) {
      setError('Completa tu nombre, tu correo y dónde vives.');
      return;
    }
    if (password.length < MIN_PASSWORD) {
      setError(`La contraseña debe tener al menos ${MIN_PASSWORD} caracteres.`);
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await register({
        full_name: fullName.trim(),
        email: email.trim(),
        location: location.trim(),
        password,
      });
    } catch (e) {
      setError(errorMessage(e));
      setSubmitting(false);
    }
  }

  return (
    <Screen footer={<Button label="Crear cuenta" onPress={submit} loading={submitting} />}>
      <TextField
        label="Nombre completo"
        value={fullName}
        onChangeText={setFullName}
        autoComplete="name"
        textContentType="name"
        autoCapitalize="words"
      />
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
      />
      <TextField
        label="¿Dónde vives?"
        value={location}
        onChangeText={setLocation}
        placeholder="Ciudad, país"
        hint="Yara lo usa para darte recomendaciones que apliquen donde vives."
      />
      <TextField
        label="Contraseña"
        value={password}
        onChangeText={setPassword}
        secureTextEntry
        autoComplete="new-password"
        textContentType="newPassword"
        hint={`Mínimo ${MIN_PASSWORD} caracteres.`}
        error={passwordTooShort ? `Faltan ${MIN_PASSWORD - password.length} caracteres.` : null}
      />
      {error ? <Banner message={error} /> : null}
    </Screen>
  );
}

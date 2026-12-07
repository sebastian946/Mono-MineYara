import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { ThemedText } from '@/components/themed-text';
import { Button } from '@/components/ui/button';
import { Banner, Card, ErrorState, LoadingState } from '@/components/ui/feedback';
import { Screen } from '@/components/ui/screen';
import { Segmented } from '@/components/ui/segmented';
import { TextField } from '@/components/ui/text-field';
import { Spacing } from '@/constants/theme';
import { useAppearance, type AppearancePreference } from '@/context/appearance';
import { useSession } from '@/context/session';
import { useQuery } from '@/hooks/use-query';
import { api, errorMessage, type Account } from '@/lib/api';
import { confirmDestructive } from '@/lib/confirm';

const APPEARANCE_OPTIONS: { value: AppearancePreference; label: string }[] = [
  { value: 'system', label: 'Automático' },
  { value: 'light', label: 'Claro' },
  { value: 'dark', label: 'Oscuro' },
];

export default function ProfileScreen() {
  const { data: account, error, loading, reload } = useQuery('account', api.getAccount);

  if (loading) {
    return (
      <Screen kind="tab" centered>
        <LoadingState />
      </Screen>
    );
  }
  if (!account) {
    return (
      <Screen kind="tab" centered>
        <ErrorState message={error ?? ''} onRetry={reload} />
      </Screen>
    );
  }
  // Keyed by the saved values so the form starts over from them after each save.
  return <ProfileForm key={`${account.full_name}|${account.location}`} account={account} onSaved={reload} />;
}

function ProfileForm({ account, onSaved }: { account: Account; onSaved: () => void }) {
  const { signOut } = useSession();
  const { preference, setPreference } = useAppearance();
  const [fullName, setFullName] = useState(account.full_name);
  const [location, setLocation] = useState(account.location);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const changed = fullName.trim() !== account.full_name || location.trim() !== account.location;

  async function save() {
    if (!fullName.trim()) {
      setError('El nombre no puede quedar vacío.');
      return;
    }
    setError(null);
    setSaving(true);
    try {
      await api.updateAccount({ full_name: fullName.trim(), location: location.trim() });
      onSaved();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSaving(false);
    }
  }

  async function deleteAccount() {
    const confirmed = await confirmDestructive({
      title: '¿Eliminar tu cuenta?',
      message: 'Se borrarán también todos tus análisis y planes. Esto no se puede deshacer.',
      confirmLabel: 'Eliminar cuenta',
    });
    if (!confirmed) return;
    setError(null);
    setDeleting(true);
    try {
      await api.deleteAccount();
      await signOut();
    } catch (e) {
      setError(errorMessage(e));
      setDeleting(false);
    }
  }

  return (
    <Screen kind="tab">
      <View>
        <ThemedText type="title">Perfil</ThemedText>
        <ThemedText themeColor="textSecondary">{account.email}</ThemedText>
      </View>

      <Card style={styles.form}>
        <TextField
          label="Nombre completo"
          value={fullName}
          onChangeText={setFullName}
          autoCapitalize="words"
        />
        <TextField
          label="¿Dónde vives?"
          value={location}
          onChangeText={setLocation}
          placeholder="Ciudad, país"
        />
        {error ? <Banner message={error} /> : null}
        <Button label="Guardar cambios" onPress={save} loading={saving} disabled={!changed} />
      </Card>

      <Card style={styles.form}>
        <View>
          <ThemedText type="heading">Apariencia</ThemedText>
          <ThemedText type="small" themeColor="textSecondary">
            Automático sigue el modo claro u oscuro de tu teléfono.
          </ThemedText>
        </View>
        <Segmented
          accessibilityLabel="Apariencia de la app"
          options={APPEARANCE_OPTIONS}
          value={preference}
          onChange={setPreference}
        />
      </Card>

      <Button label="Cerrar sesión" variant="secondary" onPress={signOut} disabled={deleting} />

      {/* Destructive, so it sits last and apart from the everyday actions. */}
      <View style={styles.dangerZone}>
        <Button label="Eliminar mi cuenta" variant="danger" onPress={deleteAccount} loading={deleting} />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  form: {
    gap: Spacing.three,
  },
  dangerZone: {
    marginTop: Spacing.five,
  },
});

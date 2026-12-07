import { Alert, Platform } from 'react-native';

type ConfirmOptions = {
  title: string;
  message: string;
  /** Label of the destructive button, e.g. "Eliminar". */
  confirmLabel: string;
};

/** Asks before a destructive action, with the platform's own dialog. Resolves true when confirmed. */
export function confirmDestructive({ title, message, confirmLabel }: ConfirmOptions): Promise<boolean> {
  if (Platform.OS === 'web') {
    // Alert has no buttons on web.
    return Promise.resolve(globalThis.confirm(`${title}\n\n${message}`));
  }
  return new Promise((resolve) => {
    Alert.alert(
      title,
      message,
      [
        { text: 'Cancelar', style: 'cancel', onPress: () => resolve(false) },
        { text: confirmLabel, style: 'destructive', onPress: () => resolve(true) },
      ],
      { cancelable: true, onDismiss: () => resolve(false) },
    );
  });
}

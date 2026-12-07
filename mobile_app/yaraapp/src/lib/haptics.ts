/** Light physical feedback for taps. Never throws: haptics are a nicety, not a feature. */

import * as Haptics from 'expo-haptics';
import { Platform } from 'react-native';

function run(effect: () => Promise<void>) {
  if (Platform.OS === 'web') return;
  effect().catch(() => {});
}

/** A button or a card was pressed. */
export function tapFeedback() {
  run(() => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light));
}

/** One of several options was picked. */
export function selectionFeedback() {
  run(() => Haptics.selectionAsync());
}

/** Something the user asked for finished well. */
export function successFeedback() {
  run(() => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success));
}

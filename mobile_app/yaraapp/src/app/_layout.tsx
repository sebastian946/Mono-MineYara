import {
  Poppins_300Light,
  Poppins_400Regular,
  Poppins_500Medium,
  Poppins_600SemiBold,
  useFonts,
} from '@expo-google-fonts/poppins';
import { DarkTheme, DefaultTheme, Stack, ThemeProvider } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';

import { Fonts } from '@/constants/theme';
import { AppearanceProvider, useAppearance } from '@/context/appearance';
import { SessionProvider, useSession } from '@/context/session';
import { useColorScheme } from '@/hooks/use-color-scheme';
import { useTheme } from '@/hooks/use-theme';
import { startAds } from '@/lib/ads';

SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  return (
    <AppearanceProvider>
      <SessionProvider>
        <RootNavigator />
      </SessionProvider>
    </AppearanceProvider>
  );
}

function RootNavigator() {
  const { status } = useSession();
  const appearance = useAppearance();
  const scheme = useColorScheme();
  const theme = useTheme();

  const [fontsLoaded, fontError] = useFonts({
    Poppins_300Light,
    Poppins_400Regular,
    Poppins_500Medium,
    Poppins_600SemiBold,
  });
  // If the fonts fail to load the app still opens, with the system font.
  const ready =
    status !== 'loading' && appearance.ready && (fontsLoaded || fontError !== null);

  // The splash screen stays up until the stored session and appearance have been read and
  // the fonts are in, so the login screen, the wrong scheme or the system font never flash.
  useEffect(() => {
    if (ready) {
      void SplashScreen.hideAsync();
      // After the splash, so the consent form (when one is required) shows over the app.
      startAds();
    }
  }, [ready]);

  if (!ready) {
    return null;
  }
  const signedIn = status === 'signedIn';

  return (
    <ThemeProvider value={scheme === 'dark' ? DarkTheme : DefaultTheme}>
      <Stack
        screenOptions={{
          headerBackTitle: 'Atrás',
          headerTintColor: theme.primaryText,
          headerTitleStyle: { color: theme.text, fontFamily: Fonts.semibold },
          headerBackTitleStyle: { fontFamily: Fonts.regular },
          headerStyle: { backgroundColor: theme.background },
          headerShadowVisible: false,
          contentStyle: { backgroundColor: theme.background },
        }}>
        <Stack.Protected guard={signedIn}>
          <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
          <Stack.Screen name="analysis/new" options={{ title: 'Nuevo análisis' }} />
          <Stack.Screen name="analysis/[id]" options={{ title: 'Análisis' }} />
          <Stack.Screen name="plan/new" options={{ title: 'Nuevo plan' }} />
          <Stack.Screen name="plan/[id]" options={{ title: 'Plan' }} />
        </Stack.Protected>
        <Stack.Protected guard={!signedIn}>
          <Stack.Screen name="login" options={{ headerShown: false }} />
          <Stack.Screen name="register" options={{ title: 'Crear cuenta' }} />
          <Stack.Screen name="forgot-password" options={{ title: 'Recuperar contraseña' }} />
        </Stack.Protected>
      </Stack>
      <StatusBar style={scheme === 'dark' ? 'light' : 'dark'} />
    </ThemeProvider>
  );
}

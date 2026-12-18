import { createContext, use, useEffect, useState, type PropsWithChildren } from 'react';

import { api, setAuthToken, setUnauthorizedHandler, type AccountCreate } from '@/lib/api';
import { clearToken, loadToken, saveToken } from '@/lib/token-storage';

type SessionStatus = 'loading' | 'signedOut' | 'signedIn';

type SessionValue = {
  status: SessionStatus;
  signIn: (email: string, password: string) => Promise<void>;
  /** Creates the account and signs in with it. */
  register: (data: AccountCreate) => Promise<void>;
  /** Sets a new password with an emailed code and signs in with it. */
  resetPassword: (email: string, code: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
};

const SessionContext = createContext<SessionValue | null>(null);

export function useSession(): SessionValue {
  const value = use(SessionContext);
  if (!value) {
    throw new Error('useSession must be used inside <SessionProvider>');
  }
  return value;
}

export function SessionProvider({ children }: PropsWithChildren) {
  const [status, setStatus] = useState<SessionStatus>('loading');

  async function signOut() {
    setAuthToken(null);
    setStatus('signedOut');
    await clearToken();
  }

  async function startSession(token: string) {
    setAuthToken(token);
    await saveToken(token);
    setStatus('signedIn');
  }

  async function signIn(email: string, password: string) {
    const { access_token } = await api.login(email, password);
    await startSession(access_token);
  }

  async function resetPassword(email: string, code: string, password: string) {
    const { access_token } = await api.confirmPasswordReset(email, code, password);
    await startSession(access_token);
  }

  async function register(data: AccountCreate) {
    await api.register(data);
    await signIn(data.email, data.password);
  }

  useEffect(() => {
    // The stored token is trusted until the API rejects it (expired, or account deleted);
    // that 401 closes the session from wherever it happens.
    setUnauthorizedHandler(() => {
      setAuthToken(null);
      setStatus('signedOut');
      void clearToken();
    });
    let cancelled = false;
    loadToken().then((token) => {
      if (cancelled) return;
      setAuthToken(token);
      setStatus(token ? 'signedIn' : 'signedOut');
    });
    return () => {
      cancelled = true;
      setUnauthorizedHandler(null);
    };
  }, []);

  return <SessionContext value={{ status, signIn, register, resetPassword, signOut }}>{children}</SessionContext>;
}

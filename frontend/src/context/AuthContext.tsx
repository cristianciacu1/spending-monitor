import { useEffect, useMemo, useState, type ReactNode } from 'react';
import type { Session, User } from '@supabase/supabase-js';
import { supabase } from '../lib/supabase';
import {
  AuthContext,
  type AuthAccountDisplay,
  type AuthContextValue,
} from './useAuth';

function deriveAccountDisplay(user: User | null): AuthAccountDisplay | null {
  if (!user) return null;

  const email = user.email?.trim() ?? '';
  const metadata = user.user_metadata as Record<string, unknown> | undefined;
  const rawName =
    (typeof metadata?.full_name === 'string' && metadata.full_name) ||
    (typeof metadata?.name === 'string' && metadata.name) ||
    '';

  let cleanedName = rawName.trim().replace(/\s+/g, ' ');
  if (!cleanedName && email) {
    const localPart = email.split('@')[0] ?? '';
    cleanedName = localPart
      .split(/[._\-+\s]+/)
      .filter(Boolean)
      .map((token) => token.charAt(0).toUpperCase() + token.slice(1))
      .join(' ');
  }
  if (!cleanedName) {
    cleanedName = 'Ledgerly User';
  }

  const parts = cleanedName.split(' ').filter(Boolean);
  const firstName = parts[0] ?? cleanedName;
  const initials =
    parts.length >= 2
      ? `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
      : firstName.slice(0, 2).toUpperCase();

  return {
    name: cleanedName,
    firstName,
    initials,
    email,
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let isMounted = true;

    supabase.auth
      .getSession()
      .then(({ data }) => {
        if (!isMounted) return;
        setSession(data.session ?? null);
        setIsLoading(false);
      })
      .catch(() => {
        if (!isMounted) return;
        setSession(null);
        setIsLoading(false);
      });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      if (!isMounted) return;
      setSession(nextSession ?? null);
      setIsLoading(false);
    });

    return () => {
      isMounted = false;
      subscription.unsubscribe();
    };
  }, []);

  const signInWithGoogle = async () => {
    const { error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: {
        redirectTo: `${window.location.origin}/dashboard`,
      },
    });
    if (error) {
      throw error;
    }
  };

  const signOut = async () => {
    const { error } = await supabase.auth.signOut();
    if (error) {
      throw error;
    }
  };

  const user = session?.user ?? null;
  const account = useMemo(() => deriveAccountDisplay(user), [user]);

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      user,
      account,
      isLoading,
      signInWithGoogle,
      signOut,
    }),
    [session, user, account, isLoading],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import type { Session, User } from '@supabase/supabase-js';
import {
  apiClient,
  getErrorMessage,
  isAbortError,
} from '../lib/apiClient';
import { supabase } from '../lib/supabase';
import type { AccountProfile, ProfileResponse } from '../types/api';
import { AuthContext, type AuthContextValue } from './useAuth';

interface ProfileFetchState {
  userId: string;
  profile: ProfileResponse | null;
  error: string | null;
}

function deriveFallbackAccount(user: User | null): AccountProfile | null {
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
    id: user.id,
    name: cleanedName,
    firstName,
    initials,
    email,
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [isAuthLoading, setIsAuthLoading] = useState(true);
  const [profileState, setProfileState] = useState<ProfileFetchState | null>(
    null,
  );
  const [isManualRefreshing, setIsManualRefreshing] = useState(false);

  useEffect(() => {
    let isMounted = true;

    supabase.auth
      .getSession()
      .then(({ data }) => {
        if (!isMounted) return;
        setSession(data.session ?? null);
        setIsAuthLoading(false);
      })
      .catch(() => {
        if (!isMounted) return;
        setSession(null);
        setIsAuthLoading(false);
      });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      if (!isMounted) return;
      setSession(nextSession ?? null);
      setIsAuthLoading(false);
    });

    return () => {
      isMounted = false;
      subscription.unsubscribe();
    };
  }, []);

  const user = session?.user ?? null;
  const userId = user?.id ?? null;

  useEffect(() => {
    if (!userId) return;

    const controller = new AbortController();

    apiClient
      .getProfile(controller.signal)
      .then((nextProfile) => {
        if (controller.signal.aborted) return;
        setProfileState({ userId, profile: nextProfile, error: null });
      })
      .catch((error: unknown) => {
        if (isAbortError(error) || controller.signal.aborted) return;
        setProfileState({
          userId,
          profile: null,
          error: getErrorMessage(
            error,
            'Unable to load your Ledgerly profile.',
          ),
        });
      });

    return () => {
      controller.abort();
    };
  }, [userId]);

  const refreshProfile = useCallback(async (): Promise<ProfileResponse | null> => {
    if (!userId) return null;
    setIsManualRefreshing(true);
    try {
      const nextProfile = await apiClient.getProfile();
      setProfileState({ userId, profile: nextProfile, error: null });
      return nextProfile;
    } catch (error: unknown) {
      setProfileState({
        userId,
        profile: null,
        error: getErrorMessage(error, 'Unable to load your Ledgerly profile.'),
      });
      return null;
    } finally {
      setIsManualRefreshing(false);
    }
  }, [userId]);

  const setProfile = useCallback(
    (nextProfile: ProfileResponse) => {
      if (!userId) return;
      setProfileState({ userId, profile: nextProfile, error: null });
    },
    [userId],
  );

  const signInWithGoogle = useCallback(async () => {
    const { error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: {
        redirectTo: `${window.location.origin}/dashboard`,
      },
    });
    if (error) {
      throw error;
    }
  }, []);

  const signOut = useCallback(async () => {
    const { error } = await supabase.auth.signOut();
    if (error) {
      throw error;
    }
    setProfileState(null);
  }, []);

  const currentState =
    userId && profileState?.userId === userId ? profileState : null;
  const profile = currentState?.profile ?? null;
  const profileError = currentState?.error ?? null;
  const isProfileLoading =
    Boolean(userId) && (isManualRefreshing || currentState === null);

  const fallbackAccount = useMemo(() => deriveFallbackAccount(user), [user]);
  const account = profile?.account ?? fallbackAccount;

  // Silently retry profile hydration when returning to tab if initial load failed
  useEffect(() => {
    if (!userId || !profileError) return;
    const handleFocus = () => {
      void refreshProfile();
    };
    window.addEventListener('focus', handleFocus);
    return () => window.removeEventListener('focus', handleFocus);
  }, [userId, profileError, refreshProfile]);

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      user,
      profile,
      account,
      isLoading: isAuthLoading,
      isProfileLoading,
      profileError,
      refreshProfile,
      setProfile,
      signInWithGoogle,
      signOut,
    }),
    [
      session,
      user,
      profile,
      account,
      isAuthLoading,
      isProfileLoading,
      profileError,
      refreshProfile,
      setProfile,
      signInWithGoogle,
      signOut,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

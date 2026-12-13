import { createContext, useContext } from 'react';
import type { Session, User } from '@supabase/supabase-js';
import type { AccountProfile, ProfileResponse } from '../types/api';

export interface AuthContextValue {
  session: Session | null;
  user: User | null;
  profile: ProfileResponse | null;
  account: AccountProfile | null;
  isLoading: boolean;
  isProfileLoading: boolean;
  profileError: string | null;
  refreshProfile: () => Promise<ProfileResponse | null>;
  setProfile: (nextProfile: ProfileResponse) => void;
  signInWithGoogle: () => Promise<void>;
  signOut: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}

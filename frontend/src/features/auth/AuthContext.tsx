import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import axios from 'axios';
import {
  fetchCurrentUser,
  loginRequest,
  logoutRequest,
  registerRequest,
  type LoginPayload,
  type RegisterPayload,
} from './api';
import type { User } from './types';

export const AUTH_QUERY_KEY = ['auth', 'me'] as const;

type AuthContextValue = {
  user: User | null;
  isLoading: boolean;
  login: (payload: LoginPayload) => Promise<User>;
  register: (payload: RegisterPayload) => Promise<User>;
  logout: () => Promise<void>;
  setUser: (user: User | null) => void;
  notice: string | null;
  setNotice: (message: string | null) => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

async function loadCurrentUser(): Promise<User | null> {
  try {
    return await fetchCurrentUser();
  } catch (error) {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      return null;
    }
    throw error;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const { data, isPending } = useQuery({
    queryKey: AUTH_QUERY_KEY,
    queryFn: loadCurrentUser,
    retry: false,
    staleTime: 30_000,
  });

  const setUser = useCallback(
    (user: User | null) => {
      queryClient.setQueryData(AUTH_QUERY_KEY, user);
    },
    [queryClient],
  );

  const login = useCallback(
    async (payload: LoginPayload) => {
      const user = await loginRequest(payload);
      setNotice(null);
      setUser(user);
      return user;
    },
    [setUser],
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      const user = await registerRequest(payload);
      setNotice(null);
      setUser(user);
      return user;
    },
    [setUser],
  );

  const logout = useCallback(async () => {
    try {
      await logoutRequest();
    } catch (error) {
      // An expired session can return 401. The local state is cleared anyway.
      if (!axios.isAxiosError(error) || error.response?.status !== 401) {
        throw error;
      }
    }
    setUser(null);
  }, [setUser]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: data ?? null,
      isLoading: isPending,
      login,
      register,
      logout,
      setUser,
      notice,
      setNotice,
    }),
    [data, isPending, login, register, logout, setUser, notice],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider.');
  }
  return context;
}

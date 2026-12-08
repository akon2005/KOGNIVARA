import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { UserProfile } from '../types/api';

export type ThemePreference = 'light' | 'dark' | 'system';

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: UserProfile | null;
  theme: ThemePreference;
  activeDepartmentId: string | null;
  setSession: (accessToken: string, refreshToken: string, user: UserProfile) => void;
  setUser: (user: UserProfile) => void;
  clearSession: () => void;
  setTheme: (theme: ThemePreference) => void;
  toggleTheme: () => void;
  setActiveDepartmentId: (deptId: string | null) => void;
}

function resolveTheme(theme: ThemePreference): boolean {
  if (theme === 'dark') return true;
  if (theme === 'light') return false;
  return typeof window !== 'undefined' && window.matchMedia('(prefers-color-scheme: dark)').matches;
}

function applyTheme(theme: ThemePreference) {
  if (typeof document === 'undefined') return;
  const dark = resolveTheme(theme);
  document.documentElement.classList.toggle('dark', dark);
  document.documentElement.style.colorScheme = dark ? 'dark' : 'light';
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      theme: 'system',
      activeDepartmentId: null,
      setSession: (accessToken, refreshToken, user) => set({ accessToken, refreshToken, user }),
      setUser: (user) => set({ user }),
      clearSession: () =>
        set({ accessToken: null, refreshToken: null, user: null, activeDepartmentId: null }),
      setTheme: (theme) => {
        applyTheme(theme);
        set({ theme });
      },
      toggleTheme: () => {
        const next = resolveTheme(get().theme) ? 'light' : 'dark';
        applyTheme(next);
        set({ theme: next });
      },
      setActiveDepartmentId: (activeDepartmentId) => set({ activeDepartmentId }),
    }),
    {
      name: 'kognivara-session',
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        user: state.user,
        theme: state.theme,
        activeDepartmentId: state.activeDepartmentId,
      }),
      onRehydrateStorage: () => (state) => {
        if (state) applyTheme(state.theme);
      },
    },
  ),
);

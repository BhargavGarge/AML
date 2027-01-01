// The chosen demo user and theme, kept in localStorage.
// Read with useSyncExternalStore, so the server render (no localStorage) and the
// browser render agree: the server sees the defaults.

import { useSyncExternalStore } from "react";

import { THEME_KEY } from "./theme-script";

const USER_KEY = "aml.userId";
const listeners = new Set<() => void>();

function subscribe(fn: () => void) {
  listeners.add(fn);
  window.addEventListener("storage", fn);
  return () => {
    listeners.delete(fn);
    window.removeEventListener("storage", fn);
  };
}

function emit() {
  listeners.forEach((fn) => fn());
}

export function getUserId(): number {
  if (typeof window === "undefined") return 1;
  return Number(localStorage.getItem(USER_KEY) ?? "1") || 1;
}

export function setUserId(id: number) {
  localStorage.setItem(USER_KEY, String(id));
  emit();
}

export function useUserId(): number {
  return useSyncExternalStore(subscribe, getUserId, () => 1);
}

export type Theme = "dark" | "light";

function getTheme(): Theme {
  return localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";
}

export function setTheme(theme: Theme) {
  localStorage.setItem(THEME_KEY, theme);
  document.documentElement.dataset.theme = theme;
  emit();
}

export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, getTheme, () => "dark");
}

const noop = () => () => {};

// false while React hydrates the component that calls it, true afterwards. Use it
// to hold back values the server could not know (like the chosen demo user), so
// the first browser render matches the server's HTML.
export function useHydrated(): boolean {
  return useSyncExternalStore(noop, () => true, () => false);
}

"use client";

/** Remembers whether the desktop sidebar is collapsed, across visits and tabs. */
import { useCallback, useSyncExternalStore } from "react";

const KEY = "ffm.sidebar.collapsed";
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

const read = () => {
  try {
    return window.localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
};

export function useSidebarCollapsed() {
  const collapsed = useSyncExternalStore(subscribe, read, () => false);
  const setCollapsed = useCallback((value: boolean) => {
    try {
      window.localStorage.setItem(KEY, value ? "1" : "0");
    } catch {
      /* private mode: keep it for this page only */
    }
    listeners.forEach((l) => l());
  }, []);
  return [collapsed, setCollapsed] as const;
}

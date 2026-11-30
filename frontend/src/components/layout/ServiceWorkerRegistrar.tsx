"use client";

import { useEffect } from "react";

// Registers /sw.js on every page load so installed copies pick up service worker updates.
export function ServiceWorkerRegistrar() {
  useEffect(() => {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => undefined);
    }
  }, []);

  return null;
}

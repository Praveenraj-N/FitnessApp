"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/**
 * A rest timer based on an end timestamp, so it stays correct when the phone locks or the tab
 * is backgrounded. When it ends: vibration, a short beep, and a system notification if the page
 * is hidden and the user allowed notifications.
 */
export function useRestTimer() {
  const [endsAt, setEndsAt] = useState<number | null>(null);
  const [total, setTotal] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  const firedFor = useRef<number | null>(null);

  useEffect(() => {
    if (endsAt === null) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [endsAt]);

  const remaining = endsAt === null ? 0 : Math.max(0, Math.ceil((endsAt - now) / 1000));

  useEffect(() => {
    if (endsAt !== null && remaining === 0 && firedFor.current !== endsAt) {
      firedFor.current = endsAt;
      alertRestOver();
    }
  }, [endsAt, remaining]);

  const start = useCallback((seconds: number) => {
    if (seconds <= 0) return;
    const at = Date.now() + seconds * 1000;
    setTotal(seconds);
    setNow(Date.now());
    setEndsAt(at);
  }, []);

  const adjust = useCallback((delta: number) => {
    setEndsAt((at) => (at === null ? at : Math.max(Date.now(), at + delta * 1000)));
    setTotal((t) => Math.max(0, t + delta));
  }, []);

  const stop = useCallback(() => setEndsAt(null), []);

  return {
    running: endsAt !== null && remaining > 0,
    done: endsAt !== null && remaining === 0,
    remaining,
    total,
    start,
    adjust,
    stop,
  };
}

export function formatClock(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function alertRestOver() {
  try {
    navigator.vibrate?.([200, 100, 200]);
  } catch {
    // not supported
  }
  try {
    const AudioCtx =
      window.AudioContext ??
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (AudioCtx) {
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = 880;
      gain.gain.setValueAtTime(0.15, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.4);
      osc.connect(gain).connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.4);
      osc.onended = () => void ctx.close();
    }
  } catch {
    // audio blocked until the user interacts with the page
  }
  try {
    if (document.hidden && "Notification" in window && Notification.permission === "granted") {
      new Notification("Rest over", { body: "Time for your next set.", tag: "fittrack-rest" });
    }
  } catch {
    // notifications unavailable
  }
}

export function canAskForNotifications(): boolean {
  return typeof window !== "undefined" && "Notification" in window && Notification.permission === "default";
}

"use client";

import { Bell, Timer } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { canAskForNotifications, formatClock } from "@/lib/workouts/rest-timer";

interface RestTimerBarProps {
  running: boolean;
  done: boolean;
  remaining: number;
  total: number;
  onAdjust: (delta: number) => void;
  onStop: () => void;
}

/** Fixed above the mobile tab bar while resting. */
export function RestTimerBar({ running, done, remaining, total, onAdjust, onStop }: RestTimerBarProps) {
  const [askNotify, setAskNotify] = useState(canAskForNotifications);
  if (!running && !done) return null;
  const pct = total > 0 ? ((total - remaining) / total) * 100 : 100;

  return (
    <div
      role="timer"
      aria-live={done ? "assertive" : "off"}
      className="fixed inset-x-0 bottom-16 z-40 border-t bg-ink text-plate md:bottom-0 md:left-64 dark:bg-surface dark:text-ink"
    >
      <div className="h-1 bg-turmeric transition-[width] duration-300" style={{ width: `${pct}%` }} />
      <div className="mx-auto flex max-w-3xl items-center gap-3 px-4 py-2.5">
        <Timer className="size-5 shrink-0" aria-hidden />
        <p className="flex-1">
          {done ? (
            <span className="font-semibold">Rest over. Time for your next set.</span>
          ) : (
            <>
              <span className="numeric text-2xl">{formatClock(remaining)}</span>{" "}
              <span className="text-sm opacity-80">rest</span>
            </>
          )}
        </p>
        {askNotify && (
          <Button
            variant="ghost"
            size="icon"
            className="text-inherit hover:bg-white/10"
            aria-label="Notify me when rest ends"
            onClick={() => {
              void Notification.requestPermission().finally(() => setAskNotify(false));
            }}
          >
            <Bell />
          </Button>
        )}
        {!done && (
          <>
            <Button
              variant="ghost"
              size="sm"
              className="text-inherit hover:bg-white/10"
              onClick={() => onAdjust(-15)}
            >
              −15s
            </Button>
            <Button
              variant="ghost"
              size="sm"
              className="text-inherit hover:bg-white/10"
              onClick={() => onAdjust(15)}
            >
              +15s
            </Button>
          </>
        )}
        <Button variant="ghost" size="sm" className="text-inherit hover:bg-white/10" onClick={onStop}>
          {done ? "Dismiss" : "Skip"}
        </Button>
      </div>
    </div>
  );
}

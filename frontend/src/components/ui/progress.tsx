import * as React from "react";
import { cn } from "@/lib/utils";

export interface ProgressBarProps extends React.HTMLAttributes<HTMLDivElement> {
  value: number;
  tone?: "accent" | "pass" | "warn" | "breach";
}

const toneClass: Record<NonNullable<ProgressBarProps["tone"]>, string> = {
  accent: "bg-sky-500",
  pass: "bg-emerald-500",
  warn: "bg-amber-500",
  breach: "bg-rose-500",
};

export function ProgressBar({
  value,
  tone = "accent",
  className,
  ...props
}: ProgressBarProps) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div
      className={cn(
        "relative h-2 w-full overflow-hidden rounded-full bg-slate-100",
        className
      )}
      {...props}
    >
      <div
        className={cn("h-full rounded-full transition-all duration-300", toneClass[tone])}
        style={{ width: `${clamped}%` }}
      />
    </div>
  );
}

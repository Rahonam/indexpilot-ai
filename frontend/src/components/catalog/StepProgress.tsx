"use client";

import { CheckCircle2, Circle, Loader2, XCircle } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ProgressBar } from "@/components/ui/progress";
import type { StepItem } from "@/lib/protocol-types";

export interface StepProgressProps {
  title?: string;
  subtitle?: string;
  steps?: StepItem[];
}

export function StepProgress({
  title = "Audit Progress",
  subtitle,
  steps = [],
}: StepProgressProps) {
  const doneCount = steps.filter((s) => s.status === "done").length;
  const pct = steps.length > 0 ? Math.round((doneCount / steps.length) * 100) : 0;

  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
        <div>
          <CardTitle>{title}</CardTitle>
          {subtitle ? <CardDescription className="mt-1">{subtitle}</CardDescription> : null}
        </div>
        <span className="text-xs font-medium tabular-nums text-sky-700">{pct}%</span>
      </CardHeader>
      <CardContent className="space-y-4">
        <ProgressBar value={pct} tone={pct === 100 ? "pass" : "accent"} />
        <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          {steps.map((step) => {
            const Icon =
              step.status === "done"
                ? CheckCircle2
                : step.status === "running"
                  ? Loader2
                  : step.status === "error"
                    ? XCircle
                    : Circle;
            const colorClass =
              step.status === "done"
                ? "text-emerald-600"
                : step.status === "running"
                  ? "text-sky-600 animate-spin"
                  : step.status === "error"
                    ? "text-rose-600"
                    : "text-slate-300";

            return (
              <div
                key={step.id}
                className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-xs transition-colors ${
                  step.status === "running"
                    ? "border-sky-200 bg-sky-50/70 dark:border-sky-800 dark:bg-sky-950/50"
                    : "border-border bg-slate-50/70 dark:bg-slate-800/60"
                }`}
              >
                <Icon className={`h-4 w-4 shrink-0 ${colorClass}`} />
                <div className="min-w-0 flex-1">
                  <span
                    className={
                      step.status === "done"
                        ? "font-medium text-slate-900 dark:text-slate-100"
                        : step.status === "running"
                          ? "font-medium text-sky-800 dark:text-sky-300"
                          : "text-slate-500 dark:text-slate-400"
                    }
                  >
                    {step.label}
                  </span>
                  {step.status === "running" ? (
                    <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-sky-100 dark:bg-sky-900/60">
                      <div className="h-full w-1/2 animate-pulse rounded-full bg-sky-500" />
                    </div>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

"use client";

import { Card, CardContent } from "@/components/ui/card";
import type { MetricItem } from "@/lib/protocol-types";

const toneText: Record<NonNullable<MetricItem["tone"]>, string> = {
  neutral: "text-slate-900",
  pass: "text-emerald-700",
  warn: "text-amber-700",
  breach: "text-rose-700",
};

const toneBorder: Record<NonNullable<MetricItem["tone"]>, string> = {
  neutral: "border-border",
  pass: "border-emerald-200 bg-emerald-50/30",
  warn: "border-amber-200 bg-amber-50/30",
  breach: "border-rose-200 bg-rose-50/30",
};

export function MetricCard({
  label = "Metric",
  value = "—",
  sublabel,
  tone = "neutral",
}: MetricItem) {
  return (
    <Card className={toneBorder[tone]}>
      <CardContent className="p-4">
        <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
          {label}
        </p>
        <p className={`mt-1.5 text-xl font-semibold tabular-nums ${toneText[tone]}`}>
          {value}
        </p>
        {sublabel ? (
          <p className="mt-1 text-xs text-muted-foreground">{sublabel}</p>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function RiskMetricStrip({ metrics = [] }: { metrics?: MetricItem[] }) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
      {metrics.map((metric) => (
        <MetricCard key={metric.label} {...metric} />
      ))}
    </div>
  );
}

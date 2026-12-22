"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ProgressBar } from "@/components/ui/progress";
import type { SectorWeightItem, TopConstituentItem } from "@/lib/protocol-types";

export interface AllocationChartProps {
  title?: string;
  sectors?: SectorWeightItem[];
  topConstituents?: TopConstituentItem[];
  maxSectorWeight?: number;
  maxStockWeight?: number;
}

export function AllocationChart({
  title = "Sector & Top-10 Concentration",
  sectors = [],
  topConstituents = [],
  maxSectorWeight = 25,
  maxStockWeight = 10,
}: AllocationChartProps) {
  const maxSecScale = Math.max(
    maxSectorWeight * 1.25,
    ...sectors.map((s) => s.weight_pct),
    10
  );
  const maxStkScale = Math.max(
    maxStockWeight * 1.25,
    ...topConstituents.map((c) => c.weight),
    5
  );

  return (
    <Card className="flex flex-col">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>
          Sector cap: {maxSectorWeight}% · Single-stock cap: {maxStockWeight}%
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div>
          <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
            Sector Weights
          </p>
          <div className="space-y-2.5">
            {sectors.map((sec) => {
              const isBreach = sec.weight_pct > maxSectorWeight + 1e-4;
              return (
                <div key={sec.sector} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-800">
                      {sec.sector}{" "}
                      <span className="font-normal text-muted-foreground">
                        ({sec.constituent_count})
                      </span>
                    </span>
                    <span
                      className={`tabular-nums font-medium ${
                        isBreach ? "text-rose-700" : "text-slate-700"
                      }`}
                    >
                      {sec.weight_pct.toFixed(2)}%
                    </span>
                  </div>
                  <ProgressBar
                    value={(sec.weight_pct / maxSecScale) * 100}
                    tone={isBreach ? "breach" : "accent"}
                  />
                </div>
              );
            })}
          </div>
        </div>

        <div className="border-t border-border pt-4">
          <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
            Top Constituents
          </p>
          <div className="grid gap-2 sm:grid-cols-2">
            {topConstituents.map((item) => {
              const isBreach = item.weight > maxStockWeight + 1e-4;
              return (
                <div
                  key={item.ticker}
                  className="rounded-md border border-border bg-slate-50/60 px-2.5 py-2"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-900">{item.ticker}</span>
                    <span
                      className={`tabular-nums font-medium ${
                        isBreach ? "text-rose-700" : "text-slate-700"
                      }`}
                    >
                      {item.weight.toFixed(2)}%
                    </span>
                  </div>
                  <ProgressBar
                    className="mt-1.5 h-1.5"
                    value={(item.weight / maxStkScale) * 100}
                    tone={isBreach ? "breach" : "pass"}
                  />
                </div>
              );
            })}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

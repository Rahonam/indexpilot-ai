"use client";

import { useEffect, useState } from "react";
import { RotateCcw, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { ActionDispatchFn, MethodologyPayload } from "@/lib/protocol-types";

export interface MethodologySliderFormProps {
  title?: string;
  methodology?: MethodologyPayload;
  availableSectors?: string[];
  excludedSectors?: string[];
  onAction?: ActionDispatchFn;
  busy?: boolean;
}

export function MethodologySliderForm({
  title = "Methodology Parameters & What-If Controls",
  methodology,
  availableSectors = [],
  excludedSectors = [],
  onAction,
  busy = false,
}: MethodologySliderFormProps) {
  const [stockCap, setStockCap] = useState(methodology?.max_stock_weight ?? 10);
  const [sectorCap, setSectorCap] = useState(methodology?.max_sector_weight ?? 25);
  const [minMcap, setMinMcap] = useState(methodology?.min_market_cap_cr ?? 0);
  const [bufferPct, setBufferPct] = useState(methodology?.add_buffer_pct ?? 15);
  const [excluded, setExcluded] = useState<string[]>(excludedSectors);

  useEffect(() => {
    if (methodology) {
      setStockCap(methodology.max_stock_weight);
      setSectorCap(methodology.max_sector_weight);
      setMinMcap(methodology.min_market_cap_cr);
      setBufferPct(methodology.add_buffer_pct);
    }
  }, [methodology]);

  useEffect(() => {
    setExcluded(excludedSectors);
  }, [excludedSectors]);

  if (!methodology) return null;

  function toggleSector(sector: string) {
    setExcluded((prev) =>
      prev.includes(sector) ? prev.filter((s) => s !== sector) : [...prev, sector]
    );
  }

  function runSimulation() {
    onAction?.("simulate_rebalance", {
      max_stock_weight: stockCap,
      max_sector_weight: sectorCap,
      min_market_cap_cr: minMcap,
      add_buffer_pct: bufferPct,
      excluded_sectors: excluded,
      include_candidates: true,
      apply_capping: true,
    });
  }

  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 space-y-0">
        <div>
          <CardTitle className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-sky-600" />
            {title}
          </CardTitle>
          <CardDescription className="mt-1">
            Adjust single-stock caps, sector caps, market-cap floor, or exclude sectors to simulate rebalance turnover.
          </CardDescription>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={busy}
            onClick={() => onAction?.("reset_session", {})}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Baseline
          </Button>
          <Button size="sm" disabled={busy} onClick={runSimulation}>
            Simulate Rebalance
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          <label className="block space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">Single-Stock Cap</span>
              <span className="font-semibold tabular-nums text-sky-700">
                {stockCap.toFixed(1)}%
              </span>
            </div>
            <input
              type="range"
              min={5}
              max={20}
              step={0.5}
              value={stockCap}
              onChange={(e) => setStockCap(Number(e.target.value))}
              className="w-full accent-sky-600"
            />
          </label>

          <label className="block space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">Sector Cap</span>
              <span className="font-semibold tabular-nums text-sky-700">
                {sectorCap.toFixed(1)}%
              </span>
            </div>
            <input
              type="range"
              min={15}
              max={50}
              step={1}
              value={sectorCap}
              onChange={(e) => setSectorCap(Number(e.target.value))}
              className="w-full accent-sky-600"
            />
          </label>

          <label className="block space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">Min Market Cap</span>
              <span className="font-semibold tabular-nums text-sky-700">
                ₹{(minMcap / 1000).toFixed(0)}k Cr
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={300000}
              step={10000}
              value={minMcap}
              onChange={(e) => setMinMcap(Number(e.target.value))}
              className="w-full accent-sky-600"
            />
          </label>

          <label className="block space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">Add/Drop Buffer</span>
              <span className="font-semibold tabular-nums text-sky-700">
                {bufferPct.toFixed(0)}%
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={30}
              step={5}
              value={bufferPct}
              onChange={(e) => setBufferPct(Number(e.target.value))}
              className="w-full accent-sky-600"
            />
          </label>
        </div>

        {availableSectors.length > 0 ? (
          <div className="border-t border-border pt-4">
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
              Exclude Sectors
            </p>
            <div className="flex flex-wrap gap-2">
              {availableSectors.map((sector) => {
                const isExcluded = excluded.includes(sector);
                return (
                  <button
                    key={sector}
                    type="button"
                    onClick={() => toggleSector(sector)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                      isExcluded
                        ? "border-rose-300 bg-rose-50 text-rose-700 line-through"
                        : "border-border bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {sector}
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

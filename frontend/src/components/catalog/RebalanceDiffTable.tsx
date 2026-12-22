"use client";

import { useMemo, useState } from "react";
import { ArrowUpDown } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { RebalanceDiffPayload } from "@/lib/protocol-types";

export interface RebalanceDiffTableProps {
  title?: string;
  rebalance?: RebalanceDiffPayload;
}

type SortKey = "status" | "ticker" | "current_weight" | "proposed_weight" | "weight_delta_bps";

export function RebalanceDiffTable({
  title = "Rebalance Diff & Turnover Impact",
  rebalance,
}: RebalanceDiffTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>("weight_delta_bps");
  const [desc, setDesc] = useState(true);
  const [showAll, setShowAll] = useState(false);

  const rows = useMemo(() => {
    if (!rebalance) return [];
    const copy = [...rebalance.rows];
    copy.sort((a, b) => {
      if (sortKey === "ticker" || sortKey === "status") {
        return desc
          ? b[sortKey].localeCompare(a[sortKey])
          : a[sortKey].localeCompare(b[sortKey]);
      }
      const av = sortKey === "weight_delta_bps" ? Math.abs(a[sortKey]) : a[sortKey];
      const bv = sortKey === "weight_delta_bps" ? Math.abs(b[sortKey]) : b[sortKey];
      return desc ? bv - av : av - bv;
    });
    return showAll ? copy : copy.slice(0, 12);
  }, [rebalance, sortKey, desc, showAll]);

  if (!rebalance) return null;

  function toggleSort(key: SortKey) {
    if (sortKey === key) setDesc((d) => !d);
    else {
      setSortKey(key);
      setDesc(true);
    }
  }

  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0">
        <div>
          <CardTitle>{title}</CardTitle>
          <CardDescription className="mt-1">
            Baseline ({rebalance.current_constituent_count}) vs. Proposed ({rebalance.proposed_constituent_count}) constituents
            {rebalance.excluded_sectors.length > 0
              ? ` · Excluding: ${rebalance.excluded_sectors.join(", ")}`
              : ""}
          </CardDescription>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge variant="accent">
            One-Way Turnover: {rebalance.one_way_turnover_pct.toFixed(2)}%
          </Badge>
          <Badge variant="pass">+{rebalance.additions_count} Add</Badge>
          <Badge variant="breach">-{rebalance.deletions_count} Drop</Badge>
          <Badge variant="secondary">{rebalance.modified_count} Reweighted</Badge>
        </div>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-600">
              <tr>
                <th className="px-3.5 py-2.5">
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                    onClick={() => toggleSort("ticker")}
                  >
                    Constituent <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-2.5">Sector</th>
                <th className="px-3 py-2.5">
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                    onClick={() => toggleSort("status")}
                  >
                    Action <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-2.5 text-right">
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                    onClick={() => toggleSort("current_weight")}
                  >
                    Current <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-2.5 text-right">
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                    onClick={() => toggleSort("proposed_weight")}
                  >
                    Proposed <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3.5 py-2.5 text-right">
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                    onClick={() => toggleSort("weight_delta_bps")}
                  >
                    Delta (bps) <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-white">
              {rows.map((row) => (
                <tr key={row.ticker} className="hover:bg-slate-50/70">
                  <td className="px-3.5 py-2.5">
                    <div className="font-semibold text-slate-900">{row.ticker}</div>
                    <div className="text-[11px] text-muted-foreground">{row.name}</div>
                  </td>
                  <td className="px-3 py-2.5 text-slate-600">{row.sector}</td>
                  <td className="px-3 py-2.5">
                    <Badge
                      variant={
                        row.status === "ADD"
                          ? "pass"
                          : row.status === "DROP"
                            ? "breach"
                            : row.status === "INCREASE"
                              ? "accent"
                              : row.status === "DECREASE"
                                ? "warn"
                                : "secondary"
                      }
                    >
                      {row.status}
                    </Badge>
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums text-slate-700">
                    {row.current_weight.toFixed(2)}%
                  </td>
                  <td className="px-3 py-2.5 text-right font-medium tabular-nums text-slate-900">
                    {row.proposed_weight.toFixed(2)}%
                  </td>
                  <td
                    className={`px-3.5 py-2.5 text-right font-medium tabular-nums ${
                      row.weight_delta_bps > 0
                        ? "text-emerald-700"
                        : row.weight_delta_bps < 0
                          ? "text-rose-700"
                          : "text-slate-400"
                    }`}
                  >
                    {row.weight_delta_bps > 0 ? "+" : ""}
                    {row.weight_delta_bps.toFixed(1)} bps
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {rebalance.rows.length > 12 ? (
          <div className="mt-3 flex justify-end">
            <button
              type="button"
              onClick={() => setShowAll((v) => !v)}
              className="text-xs font-medium text-sky-700 hover:underline"
            >
              {showAll
                ? "Show top 12 changes"
                : `Show all ${rebalance.rows.length} constituents`}
            </button>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

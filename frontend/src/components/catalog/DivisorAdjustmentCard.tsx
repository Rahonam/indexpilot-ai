"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, GitCompareArrows } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  ActionDispatchFn,
  CorporateActionItem,
  DivisorAdjustmentPayload,
} from "@/lib/protocol-types";

export interface DivisorAdjustmentCardProps {
  title?: string;
  actions?: CorporateActionItem[];
  appliedIds?: string[];
  preview?: DivisorAdjustmentPayload | null;
  onAction?: ActionDispatchFn;
  busy?: boolean;
}

export function DivisorAdjustmentCard({
  title = "Corporate Action Divisor Preview",
  actions = [],
  appliedIds = [],
  preview,
  onAction,
  busy = false,
}: DivisorAdjustmentCardProps) {
  const [selectedId, setSelectedId] = useState(actions[0]?.id ?? "");

  useEffect(() => {
    if (actions.length > 0 && !actions.some((a) => a.id === selectedId)) {
      setSelectedId(actions[0].id);
    }
  }, [actions, selectedId]);

  if (actions.length === 0) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <GitCompareArrows className="h-4 w-4 text-sky-600" />
            {title}
          </CardTitle>
          <CardDescription>No preset corporate actions for this index basket.</CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const isPreviewApplied = preview ? appliedIds.includes(preview.action_id) : false;

  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0">
        <div>
          <CardTitle className="flex items-center gap-2">
            <GitCompareArrows className="h-4 w-4 text-sky-600" />
            {title}
          </CardTitle>
          <CardDescription className="mt-1">
            Preview price, share-count, and divisor continuity before applying corporate events.
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select corporate action"
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="h-8 rounded-md border border-border bg-white px-2.5 text-xs text-slate-800 shadow-sm focus:outline-none focus:ring-2 focus:ring-sky-500"
          >
            {actions.map((a) => (
              <option key={a.id} value={a.id}>
                {a.title} {appliedIds.includes(a.id) ? "(Applied)" : ""}
              </option>
            ))}
          </select>
          <Button
            size="sm"
            variant="outline"
            disabled={busy || !selectedId}
            onClick={() =>
              onAction?.("preview_corporate_action", { action_id: selectedId })
            }
          >
            Preview Divisor
          </Button>
        </div>
      </CardHeader>

      {preview ? (
        <CardContent className="space-y-4">
          <div className="rounded-lg border border-sky-200 bg-sky-50/40 p-3.5 text-xs text-slate-700">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold text-slate-900">{preview.title}</p>
              <div className="flex items-center gap-2">
                <Badge variant="pass">
                  Continuity Δ: {preview.continuity_delta.toExponential(1)}
                </Badge>
                {isPreviewApplied ? (
                  <Badge variant="pass">
                    <CheckCircle2 className="mr-1 h-3 w-3" />
                    Applied
                  </Badge>
                ) : (
                  <Button
                    size="sm"
                    disabled={busy}
                    onClick={() =>
                      onAction?.("apply_corporate_action", {
                        action_id: preview.action_id,
                      })
                    }
                  >
                    Verify &amp; Apply
                  </Button>
                )}
              </div>
            </div>
            <p className="mt-1.5">{preview.summary}</p>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-border bg-slate-50/60 p-3">
              <p className="text-[11px] font-medium uppercase text-muted-foreground">
                Index Level
              </p>
              <p className="mt-1 text-sm font-semibold tabular-nums text-slate-900">
                {preview.index_level_before.toLocaleString()} →{" "}
                {preview.index_level_after.toLocaleString()}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-slate-50/60 p-3">
              <p className="text-[11px] font-medium uppercase text-muted-foreground">
                Index Divisor
              </p>
              <p className="mt-1 text-sm font-semibold tabular-nums text-slate-900">
                {preview.divisor_before.toFixed(4)} → {preview.divisor_after.toFixed(4)}
              </p>
              <p className="mt-0.5 text-[11px] text-muted-foreground">
                {preview.divisor_change_pct > 0 ? "+" : ""}
                {preview.divisor_change_pct.toFixed(4)}%
              </p>
            </div>
            <div className="rounded-lg border border-border bg-slate-50/60 p-3">
              <p className="text-[11px] font-medium uppercase text-muted-foreground">
                Free-Float Market Cap
              </p>
              <p className="mt-1 text-sm font-semibold tabular-nums text-slate-900">
                {preview.mcap_change_cr >= 0 ? "+" : ""}₹
                {preview.mcap_change_cr.toLocaleString()} Cr
              </p>
            </div>
          </div>

          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="px-3 py-2">Ticker</th>
                  <th className="px-3 py-2">Change</th>
                  <th className="px-3 py-2 text-right">Price</th>
                  <th className="px-3 py-2 text-right">Float Shares (M)</th>
                  <th className="px-3 py-2 text-right">Weight</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border bg-white">
                {preview.affected_constituents.map((row) => (
                  <tr key={row.ticker}>
                    <td className="px-3 py-2 font-semibold text-slate-900">
                      {row.ticker}
                    </td>
                    <td className="px-3 py-2">
                      <Badge variant={row.action === "removed" ? "breach" : "accent"}>
                        {row.action}
                      </Badge>
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                      ₹{row.price_before.toLocaleString()} →{" "}
                      {row.price_after !== null ? `₹${row.price_after.toLocaleString()}` : "Removed"}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                      {row.float_shares_mn_before.toFixed(2)} →{" "}
                      {row.float_shares_mn_after !== null
                        ? row.float_shares_mn_after.toFixed(2)
                        : "0.00"}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                      {row.weight_before_pct.toFixed(2)}% → {row.weight_after_pct.toFixed(2)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      ) : null}
    </Card>
  );
}

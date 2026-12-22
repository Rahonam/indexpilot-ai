"use client";

import { AlertTriangle, CheckCircle2, Scissors, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { ActionDispatchFn, ComplianceAuditPayload } from "@/lib/protocol-types";

export interface ComplianceChecklistProps {
  title?: string;
  methodologyName?: string;
  audit?: ComplianceAuditPayload;
  onAction?: ActionDispatchFn;
  busy?: boolean;
}

export function ComplianceChecklist({
  title = "Methodology & Capping Audit",
  methodologyName,
  audit,
  onAction,
  busy = false,
}: ComplianceChecklistProps) {
  if (!audit) {
    return null;
  }

  return (
    <Card className="flex flex-col">
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 space-y-0">
        <div>
          <CardTitle>{title}</CardTitle>
          <CardDescription className="mt-1">
            {methodologyName ?? audit.methodology_name} · Total weight{" "}
            {audit.total_weight_pct.toFixed(2)}%
          </CardDescription>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge
            variant={
              audit.overall_status === "breach"
                ? "breach"
                : audit.overall_status === "warn"
                  ? "warn"
                  : "pass"
            }
          >
            {audit.breach_count} breach · {audit.warn_count} warn · {audit.pass_count} pass
          </Badge>
          {audit.breach_count > 0 && onAction ? (
            <Button
              size="sm"
              disabled={busy}
              onClick={() => onAction("auto_trim_to_cap", {})}
            >
              <Scissors className="h-3.5 w-3.5" />
              Auto-Trim to Cap
            </Button>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="space-y-2.5">
        {audit.checks.map((check) => {
          const Icon =
            check.status === "breach"
              ? ShieldAlert
              : check.status === "warn"
                ? AlertTriangle
                : CheckCircle2;
          const iconColor =
            check.status === "breach"
              ? "text-rose-600"
              : check.status === "warn"
                ? "text-amber-600"
                : "text-emerald-600";
          const rowTone =
            check.status === "breach"
              ? "border-rose-200 bg-rose-50/40"
              : check.status === "warn"
                ? "border-amber-200 bg-amber-50/30"
                : "border-border bg-slate-50/40";

          return (
            <div
              key={check.id}
              className={`rounded-lg border px-3.5 py-3 ${rowTone}`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-2.5">
                  <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${iconColor}`} />
                  <div>
                    <p className="text-xs font-semibold text-slate-900">
                      {check.subject}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-600">{check.message}</p>
                  </div>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1.5">
                  <Badge variant={check.status}>{check.status.toUpperCase()}</Badge>
                  {check.status === "breach" &&
                  check.remediation_action === "auto_trim_to_cap" &&
                  onAction ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onAction("auto_trim_to_cap", {})}
                      className="text-[11px] font-medium text-sky-700 hover:underline disabled:opacity-50"
                    >
                      Trim now
                    </button>
                  ) : null}
                </div>
              </div>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}

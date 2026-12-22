"use client";

import { useState } from "react";
import {
  Check,
  ChevronDown,
  ChevronUp,
  Download,
  FileText,
  ShieldCheck,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { getCommitteeMemoUrl } from "@/lib/agui-client";
import type { ActionDispatchFn, ApprovalStatePayload } from "@/lib/protocol-types";

export interface ApprovalBannerProps {
  state?: ApprovalStatePayload;
  assistantNote?: string;
  onAction?: ActionDispatchFn;
  busy?: boolean;
}

export function ApprovalBanner({
  state,
  assistantNote,
  onAction,
  busy = false,
}: ApprovalBannerProps) {
  const [note, setNote] = useState("");
  const [showTrail, setShowTrail] = useState(false);

  if (!state) return null;

  function submitDecision(decision: "APPROVED" | "REJECTED") {
    onAction?.("submit_approval_decision", {
      decision,
      reviewer_note: note,
    });
    setNote("");
  }

  const pending = state.pending;
  const commentary = state.executiveCommentary;

  return (
    <Card
      className={
        pending
          ? "border-amber-300 bg-amber-50/50"
          : "border-emerald-200 bg-emerald-50/25"
      }
    >
      <CardContent className="space-y-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <ShieldCheck
              className={`mt-0.5 h-5 w-5 shrink-0 ${
                pending ? "text-amber-600" : "text-emerald-600"
              }`}
            />
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <p className="text-sm font-semibold text-slate-900">
                  {pending
                    ? pending.title
                    : "Committee Governance & Audit Record"}
                </p>
                <Badge variant={pending ? "warn" : "pass"}>
                  {pending ? "Awaiting Sign-Off" : `${state.log.length} Recorded`}
                </Badge>
              </div>
              <p className="mt-0.5 text-xs text-slate-600">
                {pending
                  ? pending.summary
                  : assistantNote ||
                    "Review methodology checks, apply adjustments, and export a committee pack."}
              </p>
              <p className="mt-1 font-mono text-[10px] text-muted-foreground">
                Basket hash:{" "}
                {pending
                  ? `${pending.before_hash} → ${pending.after_hash}`
                  : state.currentHash}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => onAction?.("generate_commentary", {})}
            >
              <FileText className="h-3.5 w-3.5" />
              Draft Executive Summary
            </Button>
            <a
              href={getCommitteeMemoUrl(state.threadId, "md")}
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-white px-3 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" />
              Export Memo (.md)
            </a>
            <a
              href={getCommitteeMemoUrl(state.threadId, "json")}
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-white px-3 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" />
              Export (.json)
            </a>
          </div>
        </div>

        {commentary ? (
          <div className="rounded-lg border border-sky-200 bg-white p-3.5 text-xs text-slate-700">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold text-slate-900">Executive Commentary</p>
              <Badge variant={commentary.is_ai_drafted ? "accent" : "secondary"}>
                {commentary.is_ai_drafted
                  ? `AI-drafted · ${commentary.source_label}`
                  : commentary.source_label}
              </Badge>
            </div>
            <div className="space-y-1 whitespace-pre-line leading-relaxed text-slate-700">
              {commentary.text.replace(/\*\*/g, "")}
            </div>
            <p className="mt-2 text-[11px] text-muted-foreground">
              Verify all figures against the compliance and constituent tables below.
            </p>
          </div>
        ) : null}

        <div className="flex flex-wrap items-center gap-2 border-t border-border/70 pt-3">
          <input
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Optional reviewer note (e.g., Approved for Q4 rebalance)"
            className="h-8 min-w-[240px] flex-1 rounded-md border border-border bg-white px-3 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-sky-500"
          />
          <Button
            size="sm"
            disabled={busy}
            onClick={() => submitDecision("APPROVED")}
          >
            <Check className="h-3.5 w-3.5" />
            Approve
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() => submitDecision("REJECTED")}
          >
            <X className="h-3.5 w-3.5" />
            Reject
          </Button>
          {state.log.length > 0 ? (
            <button
              type="button"
              onClick={() => setShowTrail((v) => !v)}
              className="ml-1 inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-900"
            >
              Audit Trail ({state.log.length})
              {showTrail ? (
                <ChevronUp className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
            </button>
          ) : null}
        </div>

        {showTrail && state.log.length > 0 ? (
          <div className="space-y-1.5 rounded-lg border border-border bg-white p-3 text-xs">
            {state.log.map((entry) => (
              <div
                key={entry.id}
                className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 pb-1.5 last:border-b-0 last:pb-0"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={entry.decision === "APPROVED" ? "pass" : "breach"}>
                    {entry.decision}
                  </Badge>
                  <span className="font-medium text-slate-900">{entry.summary}</span>
                  {entry.reviewer_note ? (
                    <span className="text-slate-500">— &ldquo;{entry.reviewer_note}&rdquo;</span>
                  ) : null}
                </div>
                <span className="font-mono text-[10px] text-muted-foreground">
                  {entry.before_hash} → {entry.after_hash}
                </span>
              </div>
            ))}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

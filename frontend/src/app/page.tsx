"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import {
  Activity,
  Layers,
  Moon,
  Play,
  Radio,
  RotateCcw,
  Send,
  Settings,
  Square,
  Sun,
} from "lucide-react";
import { AIConnectionModal } from "@/components/settings/AIConnectionModal";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { A2UISurface } from "@/lib/a2ui-renderer";
import {
  DEFAULT_API_BASE,
  fetchAIConfig,
  fetchAIPresets,
  streamAgentAction,
  streamGovernanceRun,
} from "@/lib/agui-client";
import type {
  A2UISurfaceState,
  AIConfigPublic,
  AIProviderPreset,
  AgentActionName,
  IndexSummaryItem,
} from "@/lib/protocol-types";

const FALLBACK_INDICES: Array<{ id: string; name: string }> = [
  { id: "apex-india-largecap-30", name: "Apex India LargeCap 30" },
  { id: "thematic-tech-15", name: "Thematic Tech 15" },
  { id: "balanced-dividend-12", name: "Balanced Dividend 12" },
];

const QUICK_PROMPTS = [
  "Trim cap breaches to methodology limits",
  "Exclude IT sector and compare turnover",
  "Preview Reliance 2-for-1 stock split",
];

const DEFAULT_AI_CONFIG: AIConfigPublic = {
  provider: "offline",
  base_url: "",
  model: "deterministic",
  has_api_key: false,
  source: "offline",
  display_label: "No AI",
};

export default function HomePage() {
  const [indices, setIndices] = useState<Array<{ id: string; name: string }>>(
    FALLBACK_INDICES
  );
  const [selectedIndexId, setSelectedIndexId] = useState("apex-india-largecap-30");
  const [threadId, setThreadId] = useState<string | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [hasCompleted, setHasCompleted] = useState(false);
  const [statusLabel, setStatusLabel] = useState("Audit complete");
  const [error, setError] = useState<string | null>(null);
  const [promptInput, setPromptInput] = useState("");
  const [surfaces, setSurfaces] = useState<Record<string, A2UISurfaceState>>({});
  const [aiPresets, setAiPresets] = useState<AIProviderPreset[]>([]);
  const [aiConfig, setAiConfig] = useState<AIConfigPublic>(DEFAULT_AI_CONFIG);
  const [showAiModal, setShowAiModal] = useState(false);
  const [darkMode, setDarkMode] = useState(false);

  const stateRef = useRef<Record<string, unknown>>({});
  const surfacesRef = useRef<Record<string, A2UISurfaceState>>({});
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("indexpilot-theme");
    const isDark = savedTheme === "dark";
    setDarkMode(isDark);
    document.documentElement.classList.toggle("dark", isDark);
  }, []);

  function toggleTheme() {
    setDarkMode((prev) => {
      const next = !prev;
      document.documentElement.classList.toggle("dark", next);
      window.localStorage.setItem("indexpilot-theme", next ? "dark" : "light");
      return next;
    });
  }

  useEffect(() => {
    let active = true;
    fetch(`${DEFAULT_API_BASE}/api/indices`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("offline"))))
      .then((data: IndexSummaryItem[]) => {
        if (active && Array.isArray(data) && data.length > 0) {
          setIndices(data.map((i) => ({ id: i.id, name: i.name })));
        }
      })
      .catch(() => {
        // Keep static fallback names until the backend server is running
      });

    Promise.all([fetchAIPresets(), fetchAIConfig()])
      .then(([presetsData, configData]) => {
        if (!active) return;
        setAiPresets(presetsData);
        setAiConfig(configData);
      })
      .catch(() => {
        // Backend offline — stay in offline display mode
      });

    return () => {
      active = false;
      abortRef.current?.abort();
    };
  }, []);

  async function handleRunAudit() {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setError(null);
    setHasCompleted(false);
    setStatusLabel("Running governance audit…");
    setSurfaces({});
    stateRef.current = {};
    surfacesRef.current = {};
    setIsRunning(true);

    try {
      const result = await streamGovernanceRun(
        {
          indexId: selectedIndexId,
          streamDelayMs: 180,
        },
        {
          onThreadId: (tid) => setThreadId(tid),
          onStateChange: (next) => {
            stateRef.current = next;
          },
          onSurfacesChange: (next) => {
            surfacesRef.current = next;
            setSurfaces({ ...next });
          },
          onError: (msg) => setError(msg),
          onDone: () => {
            setStatusLabel("Review ready");
            setHasCompleted(true);
            setIsRunning(false);
          },
        },
        controller.signal
      );
      stateRef.current = result.state;
      surfacesRef.current = result.surfaces;
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError(
          `Unable to reach the analytics service at ${DEFAULT_API_BASE}. Please confirm the backend server is running.`
        );
      }
    } finally {
      setIsRunning(false);
    }
  }

  async function handleAction(
    fnName: AgentActionName,
    args: Record<string, unknown> = {}
  ) {
    if (!threadId) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setError(null);
    setIsRunning(true);
    setStatusLabel("Updating analysis…");

    try {
      const result = await streamAgentAction(
        {
          threadId,
          indexId: selectedIndexId,
          fnName,
          args,
          streamDelayMs: 40,
        },
        stateRef.current,
        surfacesRef.current,
        {
          onStateChange: (next) => {
            stateRef.current = next;
          },
          onSurfacesChange: (next) => {
            surfacesRef.current = next;
            setSurfaces({ ...next });
          },
          onError: (msg) => setError(msg),
          onDone: () => {
            setStatusLabel("Review updated");
            setHasCompleted(true);
            setIsRunning(false);
          },
        },
        controller.signal
      );
      stateRef.current = result.state;
      surfacesRef.current = result.surfaces;
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError(
          `Action failed to complete. Please confirm the backend server is running at ${DEFAULT_API_BASE}.`
        );
      }
    } finally {
      setIsRunning(false);
    }
  }

  function handlePromptSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = promptInput.trim();
    if (!trimmed) return;
    setPromptInput("");
    void handleAction("run_prompt", { prompt: trimmed });
  }

  function handleStop() {
    abortRef.current?.abort();
    setIsRunning(false);
  }

  const primarySurface = surfaces["indexpilot-workbench"];

  return (
    <div className="min-h-screen bg-slate-50/70">
      <header className="sticky top-0 z-10 border-b border-border bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-600 text-white shadow-sm">
              <Layers className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight text-slate-900">
                IndexPilot AI
              </h1>
              <p className="text-xs text-muted-foreground">
                Index governance, methodology audits &amp; risk workbench
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setShowAiModal(true)}
              className="inline-flex h-9 items-center gap-2 rounded-lg border border-border bg-white px-3 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
              title="Configure local or cloud AI provider"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  aiConfig.provider === "offline"
                    ? "bg-slate-400"
                    : "bg-emerald-500"
                }`}
              />
              <span className="max-w-[160px] truncate">{aiConfig.display_label}</span>
              <Settings className="h-3.5 w-3.5 text-slate-500" />
            </button>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-white text-slate-700 shadow-sm hover:bg-slate-50"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-5 px-6 py-8">
        {primarySurface ? (
          <Card>
            <CardContent className="space-y-4 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 pb-3">
                <div className="flex flex-wrap items-center gap-2.5">
                  <label
                    htmlFor="index-basket-select"
                    className="text-xs font-medium text-slate-600"
                  >
                    Index Basket
                  </label>
                  <select
                    id="index-basket-select"
                    aria-label="Select index basket"
                    value={selectedIndexId}
                    onChange={(e) => setSelectedIndexId(e.target.value)}
                    disabled={isRunning}
                    className="h-9 rounded-lg border border-border bg-white px-3 text-sm text-slate-800 shadow-sm focus:outline-none focus:ring-2 focus:ring-sky-500"
                  >
                    {indices.map((idx) => (
                      <option key={idx.id} value={idx.id}>
                        {idx.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={isRunning}
                    onClick={() => void handleAction("reset_session", {})}
                    title="Restore baseline constituent weights and rules"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Reset Demo
                  </Button>
                  {isRunning ? (
                    <Button variant="outline" onClick={handleStop}>
                      <Square className="h-3.5 w-3.5 fill-current" />
                      Stop
                    </Button>
                  ) : (
                    <Button onClick={handleRunAudit}>
                      <Play className="h-3.5 w-3.5 fill-current" />
                      Run Governance Audit
                    </Button>
                  )}
                </div>
              </div>

              <form onSubmit={handlePromptSubmit} className="flex flex-wrap gap-2">
                <input
                  type="text"
                  value={promptInput}
                  onChange={(e) => setPromptInput(e.target.value)}
                  disabled={isRunning}
                  placeholder="Ask e.g. “Exclude IT sector and compare turnover” or “Trim cap breaches”…"
                  className="h-9 min-w-[260px] flex-1 rounded-lg border border-border bg-slate-50/70 px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:ring-2 focus:ring-sky-500"
                />
                <Button type="submit" disabled={isRunning || !promptInput.trim()}>
                  <Send className="h-3.5 w-3.5" />
                  Run Command
                </Button>
              </form>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-medium text-muted-foreground">
                  Quick actions:
                </span>
                {QUICK_PROMPTS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    disabled={isRunning}
                    onClick={() => void handleAction("run_prompt", { prompt: q })}
                    className="rounded-full border border-border bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </CardContent>
          </Card>
        ) : null}

        {isRunning || hasCompleted ? (
          <div className="flex items-center gap-2 text-xs font-medium text-slate-700">
            <Radio
              className={`h-3.5 w-3.5 ${
                isRunning ? "animate-pulse text-sky-600" : "text-emerald-600"
              }`}
            />
            <span>{statusLabel}</span>
          </div>
        ) : null}

        {error ? (
          <Card className="border-rose-200 bg-rose-50/70">
            <CardContent className="p-4 text-sm text-rose-800">{error}</CardContent>
          </Card>
        ) : null}

        {primarySurface ? (
          <A2UISurface
            surface={primarySurface}
            onAction={(fn, args) => void handleAction(fn, args)}
            busy={isRunning}
          />
        ) : (
          <Card className="border-dashed bg-white">
            <CardContent className="flex flex-col items-center justify-center px-6 py-20 text-center">
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-sky-50 text-sky-600">
                <Activity className="h-6 w-6" />
              </div>
              <h2 className="text-lg font-semibold text-slate-900">
                Start an index governance review
              </h2>
              <p className="mt-2 max-w-md text-sm text-muted-foreground">
                Select an index basket below to audit caps, simulate rebalances,
                preview corporate-action divisor adjustments, and export a committee
                memo.
              </p>
              <div className="mt-6 flex flex-wrap items-center justify-center gap-2.5">
                <select
                  aria-label="Select index basket"
                  value={selectedIndexId}
                  onChange={(e) => setSelectedIndexId(e.target.value)}
                  disabled={isRunning}
                  className="h-9 rounded-lg border border-border bg-white px-3 text-sm text-slate-800 shadow-sm focus:outline-none focus:ring-2 focus:ring-sky-500"
                >
                  {indices.map((idx) => (
                    <option key={idx.id} value={idx.id}>
                      {idx.name}
                    </option>
                  ))}
                </select>
                {isRunning ? (
                  <Button variant="outline" onClick={handleStop}>
                    <Square className="h-3.5 w-3.5 fill-current" />
                    Stop
                  </Button>
                ) : (
                  <Button onClick={handleRunAudit}>
                    <Play className="h-3.5 w-3.5 fill-current" />
                    Run Governance Audit
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>
        )}
      </main>

      <AIConnectionModal
        open={showAiModal}
        onClose={() => setShowAiModal(false)}
        presets={aiPresets}
        activeConfig={aiConfig}
        onSaved={(next) => setAiConfig(next)}
      />
    </div>
  );
}

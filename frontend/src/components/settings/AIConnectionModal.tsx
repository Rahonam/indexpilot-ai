"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Cloud, Laptop, Loader2, Shield, X, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  resetAIConfig,
  saveAIConfig,
  testAIConnection,
} from "@/lib/agui-client";
import type {
  AIConfigPublic,
  AIProviderPreset,
  AIProviderType,
  AITestResult,
} from "@/lib/protocol-types";

export interface AIConnectionModalProps {
  open: boolean;
  onClose: () => void;
  presets: AIProviderPreset[];
  activeConfig: AIConfigPublic;
  onSaved: (next: AIConfigPublic) => void;
}

export function AIConnectionModal({
  open,
  onClose,
  presets,
  activeConfig,
  onSaved,
}: AIConnectionModalProps) {
  const [provider, setProvider] = useState<AIProviderType>(activeConfig.provider);
  const [baseUrl, setBaseUrl] = useState(activeConfig.base_url);
  const [model, setModel] = useState(activeConfig.model);
  const [apiKey, setApiKey] = useState("");
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testResult, setTestResult] = useState<AITestResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setProvider(activeConfig.provider);
      setBaseUrl(activeConfig.base_url);
      setModel(activeConfig.model);
      setApiKey("");
      setTestResult(null);
      setError(null);
    }
  }, [open, activeConfig]);

  if (!open) return null;

  const preset = presets.find((p) => p.id === provider);
  const hasSavedKeyForSameProvider =
    activeConfig.provider === provider && activeConfig.has_api_key;

  function handleSelectProvider(nextId: AIProviderType) {
    setProvider(nextId);
    const nextPreset = presets.find((p) => p.id === nextId);
    setBaseUrl(nextPreset?.default_base_url ?? "");
    setModel(nextPreset?.default_model ?? "");
    setApiKey("");
    setTestResult(null);
    setError(null);
  }

  function buildPayload() {
    return {
      provider,
      base_url: baseUrl || undefined,
      model: model || undefined,
      api_key: apiKey || undefined,
      keep_existing_key: !apiKey && hasSavedKeyForSameProvider,
    };
  }

  async function handleTest() {
    setTesting(true);
    setError(null);
    setTestResult(null);
    try {
      const res = await testAIConnection(buildPayload());
      setTestResult(res);
      if (res.ok && res.models.length > 0 && !res.models.includes(model)) {
        setModel(res.models[0]);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setTesting(false);
    }
  }

  async function handleSave() {
    setSaving(true);
    setError(null);
    try {
      const saved = await saveAIConfig(buildPayload());
      onSaved(saved);
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function handleReset() {
    setSaving(true);
    setError(null);
    try {
      const cleared = await resetAIConfig();
      onSaved(cleared);
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="ai-connection-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-xl border border-border bg-white shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between border-b border-border px-5 py-4">
          <div>
            <h2 id="ai-connection-title" className="text-base font-semibold text-slate-900">
              AI Connection Settings
            </h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Connect a local model (Ollama, vLLM, LM Studio) or your own cloud API key.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 px-5 py-4">
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-slate-700">Provider</label>
            <select
              value={provider}
              onChange={(e) => handleSelectProvider(e.target.value as AIProviderType)}
              className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm text-slate-800 shadow-sm focus:outline-none focus:ring-2 focus:ring-sky-500"
            >
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
            {preset ? (
              <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                {preset.is_local ? (
                  <Laptop className="h-3.5 w-3.5 text-emerald-600" />
                ) : (
                  <Cloud className="h-3.5 w-3.5 text-sky-600" />
                )}
                {preset.description}
              </p>
            ) : null}
          </div>

          {provider !== "offline" ? (
            <>
              {preset?.supports_custom_url ? (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-slate-700">
                    Endpoint URL
                  </label>
                  <input
                    type="text"
                    value={baseUrl}
                    onChange={(e) => setBaseUrl(e.target.value)}
                    placeholder={preset.default_base_url}
                    className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-sky-500"
                  />
                </div>
              ) : null}

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-700">Model</label>
                {testResult?.models && testResult.models.length > 0 ? (
                  <div className="space-y-1.5">
                    <select
                      value={testResult.models.includes(model) ? model : ""}
                      onChange={(e) => {
                        if (e.target.value) setModel(e.target.value);
                      }}
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-sky-500"
                    >
                      <option value="">Select discovered model…</option>
                      {testResult.models.map((m) => (
                        <option key={m} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      value={model}
                      onChange={(e) => setModel(e.target.value)}
                      placeholder="Or enter model name manually"
                      className="h-8 w-full rounded-lg border border-border bg-slate-50 px-3 text-xs text-slate-800 focus:bg-white focus:outline-none focus:ring-2 focus:ring-sky-500"
                    />
                  </div>
                ) : (
                  <input
                    type="text"
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    placeholder={preset?.default_model}
                    className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-sky-500"
                  />
                )}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-medium text-slate-700">
                    API Key{" "}
                    <span className="font-normal text-muted-foreground">
                      ({preset?.requires_api_key ? "required" : "optional for local"})
                    </span>
                  </label>
                  {hasSavedKeyForSameProvider ? (
                    <Badge variant="pass">Key configured</Badge>
                  ) : null}
                </div>
                <input
                  type="password"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={
                    hasSavedKeyForSameProvider
                      ? "Leave blank to keep current key"
                      : "Enter API key…"
                  }
                  className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-sky-500"
                />
              </div>

              <div className="flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-[11px] text-slate-600">
                <Shield className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                <span>
                  Keys stay in server memory for this session only — never stored in
                  browser storage, logs, or exported committee memos. All index math
                  stays deterministic in Python.
                </span>
              </div>
            </>
          ) : null}

          {error ? (
            <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
              <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
              <span>{error}</span>
            </div>
          ) : null}

          {testResult ? (
            <div
              className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs ${
                testResult.ok
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-rose-200 bg-rose-50 text-rose-800"
              }`}
            >
              {testResult.ok ? (
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              ) : (
                <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
              )}
              <span>{testResult.message}</span>
            </div>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-slate-50/70 px-5 py-3">
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={testing || saving}
              onClick={handleTest}
            >
              {testing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
              Test Connection
            </Button>
            {activeConfig.source === "session" ? (
              <Button
                variant="ghost"
                size="sm"
                disabled={saving || testing}
                onClick={handleReset}
              >
                Reset to Default
              </Button>
            ) : null}
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={onClose}>
              Cancel
            </Button>
            <Button size="sm" disabled={saving || testing} onClick={handleSave}>
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
              Save Connection
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}

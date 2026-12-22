import { applyJsonPatch, setPointer } from "@/lib/json-patch";
import {
  A2UI_MIME_TYPE,
  type A2UIMessage,
  type A2UISurfaceState,
  type AGUIEvent,
  type AIConfigPublic,
  type AIProviderPreset,
  type AIProviderType,
  type AITestResult,
  type AgentActionName,
} from "@/lib/protocol-types";

export const DEFAULT_API_BASE =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function getCommitteeMemoUrl(
  threadId: string,
  format: "md" | "json"
): string {
  return `${DEFAULT_API_BASE}/api/sessions/${encodeURIComponent(threadId)}/memo?format=${format}`;
}

export interface AIConfigDraftPayload {
  provider: AIProviderType;
  base_url?: string;
  model?: string;
  api_key?: string;
  keep_existing_key?: boolean;
  thread_id?: string | null;
}

export async function fetchAIPresets(): Promise<AIProviderPreset[]> {
  const res = await fetch(`${DEFAULT_API_BASE}/api/ai/presets`);
  if (!res.ok) throw new Error("Failed to load provider presets");
  return (await res.json()) as AIProviderPreset[];
}

export async function fetchAIConfig(threadId?: string | null): Promise<AIConfigPublic> {
  const qs = threadId ? `?thread_id=${encodeURIComponent(threadId)}` : "";
  const res = await fetch(`${DEFAULT_API_BASE}/api/ai/config${qs}`);
  if (!res.ok) throw new Error("Failed to load AI configuration");
  return (await res.json()) as AIConfigPublic;
}

export async function saveAIConfig(
  payload: AIConfigDraftPayload
): Promise<AIConfigPublic> {
  const res = await fetch(`${DEFAULT_API_BASE}/api/ai/config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : "Failed to save AI configuration");
  }
  return data as AIConfigPublic;
}

export async function resetAIConfig(threadId?: string | null): Promise<AIConfigPublic> {
  const qs = threadId ? `?thread_id=${encodeURIComponent(threadId)}` : "";
  const res = await fetch(`${DEFAULT_API_BASE}/api/ai/config${qs}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error("Failed to reset AI configuration");
  return (await res.json()) as AIConfigPublic;
}

export async function testAIConnection(
  payload: AIConfigDraftPayload
): Promise<AITestResult> {
  const res = await fetch(`${DEFAULT_API_BASE}/api/ai/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : "Connection test failed");
  }
  return data as AITestResult;
}

export interface StreamCallbacks {
  onEvent?: (event: AGUIEvent) => void;
  onThreadId?: (threadId: string) => void;
  onStateChange?: (state: Record<string, unknown>) => void;
  onSurfacesChange?: (surfaces: Record<string, A2UISurfaceState>) => void;
  onError?: (message: string) => void;
  onDone?: () => void;
}

export function reduceA2UIMessage(
  surfaces: Record<string, A2UISurfaceState>,
  msg: A2UIMessage
): Record<string, A2UISurfaceState> {
  if (msg.version !== "1.0") {
    return surfaces;
  }

  const next = { ...surfaces };

  if (msg.type === "createSurface") {
    const componentsMap: Record<string, A2UISurfaceState["components"][string]> = {};
    for (const node of msg.components ?? []) {
      componentsMap[node.id] = node;
    }
    next[msg.surfaceId] = {
      surfaceId: msg.surfaceId,
      catalogId: msg.catalogId,
      rootComponentId: msg.rootComponentId ?? msg.components?.[0]?.id ?? "root",
      components: componentsMap,
      dataModel: msg.dataModel ? structuredClone(msg.dataModel) : {},
    };
    return next;
  }

  const existing = next[msg.surfaceId];
  if (!existing) {
    return surfaces;
  }

  if (msg.type === "updateComponents") {
    const updatedComponents = { ...existing.components };
    for (const node of msg.components) {
      updatedComponents[node.id] = node;
    }
    next[msg.surfaceId] = {
      ...existing,
      components: updatedComponents,
    };
    return next;
  }

  if (msg.type === "updateDataModel") {
    let dataModel = existing.dataModel;
    for (const update of msg.updates) {
      dataModel = setPointer(dataModel, update.path, update.value);
    }
    next[msg.surfaceId] = {
      ...existing,
      dataModel,
    };
    return next;
  }

  if (msg.type === "deleteSurface") {
    delete next[msg.surfaceId];
    return next;
  }

  return surfaces;
}

async function consumeSSEStream(
  response: Response,
  initialState: Record<string, unknown>,
  initialSurfaces: Record<string, A2UISurfaceState>,
  callbacks: StreamCallbacks
): Promise<{
  state: Record<string, unknown>;
  surfaces: Record<string, A2UISurfaceState>;
}> {
  if (!response.ok || !response.body) {
    throw new Error(`Request failed (${response.status} ${response.statusText})`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let currentState = initialState;
  let currentSurfaces = initialSurfaces;

  const processFrame = (frame: string) => {
    const line = frame
      .split("\n")
      .find((entry) => entry.startsWith("data: "));
    if (!line) return;

    const event = JSON.parse(line.slice(6)) as AGUIEvent;
    callbacks.onEvent?.(event);

    if (event.threadId) {
      callbacks.onThreadId?.(event.threadId);
    }

    if (event.type === "STATE_SNAPSHOT") {
      currentState = structuredClone(event.snapshot);
      callbacks.onStateChange?.(currentState);
    } else if (event.type === "STATE_DELTA") {
      currentState = applyJsonPatch(currentState, event.delta);
      callbacks.onStateChange?.(currentState);
    } else if (event.type === "CUSTOM" && event.name === A2UI_MIME_TYPE) {
      currentSurfaces = reduceA2UIMessage(currentSurfaces, event.value);
      callbacks.onSurfacesChange?.(currentSurfaces);
    } else if (event.type === "RUN_ERROR") {
      callbacks.onError?.(event.message);
    } else if (event.type === "RUN_FINISHED") {
      callbacks.onDone?.();
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      processFrame(frame);
    }
  }

  // Flush any trailing SSE frame emitted without terminating blank line
  buffer += decoder.decode();
  if (buffer.trim()) {
    processFrame(buffer);
  }

  return { state: currentState, surfaces: currentSurfaces };
}

async function fetchWithRetry(
  url: string,
  init: RequestInit,
  maxRetries = 1
): Promise<Response> {
  let attempt = 0;
  while (true) {
    try {
      const res = await fetch(url, init);
      if (res.status >= 502 && res.status <= 504 && attempt < maxRetries) {
        attempt += 1;
        await new Promise((resolve) => setTimeout(resolve, 350 * attempt));
        continue;
      }
      return res;
    } catch (err) {
      if ((err as Error).name === "AbortError" || attempt >= maxRetries) {
        throw err;
      }
      attempt += 1;
      await new Promise((resolve) => setTimeout(resolve, 350 * attempt));
    }
  }
}

/** Stream the initial governance review from FastAPI POST /api/agent/stream. */
export async function streamGovernanceRun(
  params: { indexId: string; threadId?: string; prompt?: string; streamDelayMs?: number },
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<{
  state: Record<string, unknown>;
  surfaces: Record<string, A2UISurfaceState>;
}> {
  const response = await fetchWithRetry(`${DEFAULT_API_BASE}/api/agent/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      index_id: params.indexId,
      thread_id: params.threadId,
      prompt:
        params.prompt ??
        "Run quarterly governance audit and concentration risk check",
      stream_delay_ms: params.streamDelayMs ?? 180,
    }),
    signal,
  });

  return consumeSSEStream(response, {}, {}, callbacks);
}

/** Dispatch a bi-directional action or analyst command to POST /api/agent/action. */
export async function streamAgentAction(
  params: {
    threadId: string;
    indexId: string;
    fnName: AgentActionName;
    args?: Record<string, unknown>;
    streamDelayMs?: number;
  },
  existingState: Record<string, unknown>,
  existingSurfaces: Record<string, A2UISurfaceState>,
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<{
  state: Record<string, unknown>;
  surfaces: Record<string, A2UISurfaceState>;
}> {
  const response = await fetchWithRetry(`${DEFAULT_API_BASE}/api/agent/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      thread_id: params.threadId,
      index_id: params.indexId,
      surface_id: "indexpilot-workbench",
      function: params.fnName,
      args: params.args ?? {},
      stream_delay_ms: params.streamDelayMs ?? 40,
    }),
    signal,
  });

  return consumeSSEStream(response, existingState, existingSurfaces, callbacks);
}

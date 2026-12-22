import type { JsonPatchOp } from "@/lib/protocol-types";

function decodeToken(token: string): string {
  return token.replace(/~1/g, "/").replace(/~0/g, "~");
}

function splitPointer(path: string): string[] {
  if (!path || path === "/") return [];
  return path
    .replace(/^\//, "")
    .split("/")
    .map(decodeToken);
}

/** Resolve an RFC 6901 JSON Pointer against an object. */
export function resolvePointer(root: unknown, path: string): unknown {
  const tokens = splitPointer(path);
  let cur: unknown = root;
  for (const token of tokens) {
    if (cur === null || cur === undefined || typeof cur !== "object") {
      return undefined;
    }
    if (Array.isArray(cur)) {
      const idx = Number(token);
      if (!Number.isInteger(idx) || idx < 0 || idx >= cur.length) return undefined;
      cur = cur[idx];
    } else {
      cur = (cur as Record<string, unknown>)[token];
    }
  }
  return cur;
}

/** Set a value at a JSON Pointer path (immutably cloning touched parents). */
export function setPointer(
  root: Record<string, unknown>,
  path: string,
  value: unknown
): Record<string, unknown> {
  const tokens = splitPointer(path);
  if (tokens.length === 0) {
    return (value && typeof value === "object"
      ? structuredClone(value)
      : root) as Record<string, unknown>;
  }

  const next = structuredClone(root);
  let cur: Record<string, unknown> = next;
  for (let i = 0; i < tokens.length - 1; i++) {
    const key = tokens[i];
    const child = cur[key];
    if (child === null || child === undefined || typeof child !== "object") {
      cur[key] = {};
    }
    cur = cur[key] as Record<string, unknown>;
  }

  const leaf = tokens[tokens.length - 1];
  if (value === null) {
    // Explicit null deletes the key (A2UI v1.0 updateDataModel semantics)
    delete cur[leaf];
  } else {
    cur[leaf] = structuredClone(value);
  }
  return next;
}

/** Remove a key at a JSON Pointer path (used by RFC 6902 remove ops). */
export function deletePointer(
  root: Record<string, unknown>,
  path: string
): Record<string, unknown> {
  return setPointer(root, path, null);
}

/** Apply RFC 6902 JSON Patch operations from AG-UI STATE_DELTA events. */
export function applyJsonPatch(
  base: Record<string, unknown>,
  ops: JsonPatchOp[]
): Record<string, unknown> {
  let state = structuredClone(base);
  for (const op of ops) {
    if (op.op === "remove") {
      state = deletePointer(state, op.path);
    } else if (op.op === "add" || op.op === "replace") {
      state = setPointer(state, op.path, op.value);
    }
  }
  return state;
}

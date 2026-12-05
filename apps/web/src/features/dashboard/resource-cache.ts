"use client";

import {
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

import { ConversationRequestError } from "./conversations/conversation-api";

type Entry = {
  data: unknown;
  expiresAt: number;
  touchedAt: number;
};

type Result<T> = {
  key: string | null;
  revision: number;
  data?: T;
  error?: string;
};

const MAX_ENTRIES = 40;
const entries = new Map<string, Entry>();
const inflight = new Map<string, Promise<unknown>>();
const sequences = new Map<string, number>();
const listeners = new Set<() => void>();
let generation = 0;

export function resourceScope(
  apiBase: string,
  userId?: string | null,
  orgId?: string | null,
  sessionId?: string | null,
) {
  return JSON.stringify([
    apiBase,
    userId ?? null,
    orgId ?? null,
    sessionId ?? null,
  ]);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function emit() {
  for (const listener of listeners) listener();
}

function evict() {
  if (entries.size <= MAX_ENTRIES) return;
  const oldest = [...entries.entries()]
    .sort((left, right) => left[1].touchedAt - right[1].touchedAt)
    .slice(0, entries.size - MAX_ENTRIES);
  for (const [key] of oldest) entries.delete(key);
}

export function invalidateResources(prefix = "", clear = false) {
  let changed = false;
  for (const key of [
    ...entries.keys(),
    ...inflight.keys(),
    ...sequences.keys(),
  ]) {
    if (!key.startsWith(prefix)) continue;
    if (clear) {
      entries.delete(key);
    } else {
      const entry = entries.get(key);
      if (entry) entries.set(key, { ...entry, expiresAt: 0 });
    }
    inflight.delete(key);
    sequences.set(key, (sequences.get(key) ?? 0) + 1);
    changed = true;
  }
  if (!changed) return;
  generation += 1;
  emit();
}

export async function fetchResource<T>(
  key: string,
  load: (signal: AbortSignal) => Promise<T>,
  ttlMs: number,
  force = false,
): Promise<T> {
  const pending = inflight.get(key) as Promise<T> | undefined;
  if (pending && !force) return pending;

  const sequence = (sequences.get(key) ?? 0) + 1;
  sequences.set(key, sequence);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort("timeout"), 20_000);
  const promise = load(controller.signal)
    .then((data) => {
      if ((sequences.get(key) ?? 0) === sequence) {
        entries.set(key, {
          data,
          expiresAt: Date.now() + ttlMs,
          touchedAt: Date.now(),
        });
        evict();
        emit();
      }
      return data;
    })
    .finally(() => {
      clearTimeout(timeout);
      if (inflight.get(key) === promise) inflight.delete(key);
    });
  inflight.set(key, promise);
  return promise;
}

function errorMessage(error: unknown) {
  if (error instanceof DOMException && error.name === "AbortError")
    return "The request timed out. Please retry.";
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please retry.";
}

export function useCachedResource<T>(
  key: string | null,
  load: (signal: AbortSignal) => Promise<T>,
  options: { ttlMs?: number; revision?: number; retainData?: boolean } = {},
) {
  const { ttlMs = 15_000, revision = 0, retainData = false } = options;
  const loadRef = useRef(load);
  useEffect(() => {
    loadRef.current = load;
  });
  const entry = useSyncExternalStore(
    subscribe,
    () => (key === null ? null : (entries.get(key) ?? null)),
    () => null,
  );
  const invalidated = useSyncExternalStore(
    subscribe,
    () => generation,
    () => 0,
  );
  const [result, setResult] = useState<Result<T>>({
    key: null,
    revision: 0,
  });
  const started = useRef<string | null>(null);
  const failed = useRef<{ key: string; revision: number } | null>(null);

  useEffect(() => {
    if (key === null) {
      started.current = null;
      failed.current = null;
      return;
    }
    const signature = JSON.stringify([invalidated, key, revision, ttlMs]);
    if (started.current === signature) return;
    if (failed.current && failed.current.key !== key) failed.current = null;
    if (failed.current?.key === key && failed.current.revision === revision)
      return;
    const cached = entries.get(key);
    if (revision === 0 && cached && cached.expiresAt > Date.now()) {
      started.current = signature;
      return;
    }
    started.current = signature;

    let disposed = false;
    fetchResource(
      key,
      (signal) => loadRef.current(signal),
      ttlMs,
      revision > 0,
    )
      .then((data) => {
        failed.current = null;
        if (!disposed) setResult({ key, revision, data });
      })
      .catch((error: unknown) => {
        const accessLost =
          error instanceof ConversationRequestError &&
          [401, 403, 404].includes(error.status);
        failed.current = { key, revision };
        if (accessLost) invalidateResources("", true);
        if (!disposed)
          setResult({
            key,
            revision,
            error: errorMessage(error),
          });
      });
    return () => {
      disposed = true;
    };
  }, [invalidated, key, revision, ttlMs]);

  if (key === null) return { key, data: undefined, pending: false };
  const current =
    result.key === key && result.revision === revision ? result : null;
  let data = entry?.data as T | undefined;
  if (data === undefined && retainData) data = result.data;
  return {
    key,
    data,
    pending: current === null && (revision > 0 || entry === null),
    error: current?.error,
  };
}

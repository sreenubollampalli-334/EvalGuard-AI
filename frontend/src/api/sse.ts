import { getAccessToken, refreshSession } from "./client";
import type { RunEventItem } from "../types/phase3";

export type StreamConnectionState = "connecting" | "live" | "reconnecting" | "polling" | "closed";

export interface StreamHandlers {
  onEvent: (event: RunEventItem) => void;
  onTerminal: () => void;
  onStateChange: (state: StreamConnectionState) => void;
}

/**
 * Authenticated fetch-based SSE client (never puts access tokens in URLs or query params).
 * Supports Last-Event-ID resume cursor, bounded reconnection, deduplication, and cleanup.
 */
export function connectRunEventStream(
  runId: string,
  initialCursor: number,
  handlers: StreamHandlers,
  { maxRetries = 4 }: { maxRetries?: number } = {}
): () => void {
  const controller = new AbortController();
  const seenIds = new Set<number>();
  let cursor = initialCursor;
  let closed = false;
  let attempt = 0;

  async function runStream(): Promise<void> {
    while (!closed && attempt <= maxRetries) {
      handlers.onStateChange(attempt === 0 ? "connecting" : "reconnecting");
      try {
        const token = getAccessToken();
        const headers: Record<string, string> = { Accept: "text/event-stream" };
        if (token) headers["Authorization"] = `Bearer ${token}`;
        if (cursor > 0) headers["Last-Event-ID"] = String(cursor);

        const response = await fetch(`/api/v1/runs/${runId}/stream?after_id=${cursor}`, {
          method: "GET",
          headers,
          credentials: "include",
          signal: controller.signal,
        });

        if (response.status === 401 && attempt < maxRetries) {
          const refreshed = await refreshSession();
          if (refreshed) {
            attempt += 1;
            continue;
          }
          handlers.onStateChange("polling");
          return;
        }

        if (!response.ok || !response.body) {
          attempt += 1;
          if (attempt > maxRetries) {
            handlers.onStateChange("polling");
            return;
          }
          await new Promise((r) => setTimeout(r, Math.min(500 * 2 ** attempt, 4000)));
          continue;
        }

        handlers.onStateChange("live");
        attempt = 0;

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!closed) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          const blocks = buffer.split("\n\n");
          buffer = blocks.pop() ?? "";

          for (const block of blocks) {
            let eventType = "message";
            let dataText = "";
            for (const line of block.split("\n")) {
              if (line.startsWith("event:")) {
                eventType = line.slice(6).trim();
              } else if (line.startsWith("data:")) {
                dataText += line.slice(5).trim();
              }
            }
            if (!dataText) continue;
            if (eventType === "run_event") {
              const parsed = JSON.parse(dataText) as RunEventItem;
              if (!seenIds.has(parsed.id)) {
                seenIds.add(parsed.id);
                cursor = Math.max(cursor, parsed.id);
                handlers.onEvent(parsed);
              }
            } else if (eventType === "terminal") {
              handlers.onStateChange("closed");
              handlers.onTerminal();
              return;
            }
          }
        }
        if (closed) return;
      } catch {
        if (closed) return;
        attempt += 1;
        if (attempt > maxRetries) {
          handlers.onStateChange("polling");
          return;
        }
        await new Promise((r) => setTimeout(r, Math.min(500 * 2 ** attempt, 4000)));
      }
    }
    if (!closed) {
      handlers.onStateChange("polling");
    }
  }

  void runStream();

  return () => {
    closed = true;
    controller.abort();
  };
}

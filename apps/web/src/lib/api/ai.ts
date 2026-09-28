"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError, authedFetch, type Schemas, unwrap } from "./client";
import { nutritionKeys } from "./nutrition";

export type Scan = Schemas["ScanOut"];
export type ScanItem = Schemas["ScanItemOut"];
export type ChatMessage = Schemas["ChatMessageOut"];

export const aiKeys = {
  status: ["ai", "status"] as const,
  insights: ["ai", "insights"] as const,
  scan: (id: string) => ["ai", "scan", id] as const,
  conversations: ["ai", "conversations"] as const,
  conversation: (id: string) => ["ai", "conversation", id] as const,
};

export function useAIStatus() {
  return useQuery({ queryKey: aiKeys.status, queryFn: () => unwrap(api.GET("/api/v1/ai/status")) });
}

export function useInsights() {
  return useQuery({
    queryKey: aiKeys.insights,
    queryFn: () => unwrap(api.GET("/api/v1/ai/insights")),
    staleTime: 5 * 60_000,
  });
}

// --- Food scan --------------------------------------------------------------------------------

const ANALYSING = new Set<Scan["status"]>(["pending", "processing"]);

export function useScan(id: string | null) {
  return useQuery({
    queryKey: aiKeys.scan(id ?? "none"),
    queryFn: () =>
      unwrap(api.GET("/api/v1/nutrition/scans/{scan_id}", { params: { path: { scan_id: id! } } })),
    enabled: !!id,
    // Poll while the photo is being analysed, then stop.
    refetchInterval: (query) => (query.state.data && ANALYSING.has(query.state.data.status) ? 1200 : false),
  });
}

export function isAnalysing(scan: Scan | undefined): boolean {
  return !!scan && ANALYSING.has(scan.status);
}

export function useStartScan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return unwrap(
        api.POST("/api/v1/nutrition/scans", {
          body: form as unknown as Schemas["Body_create_scan_api_v1_nutrition_scans_post"],
          bodySerializer: (body) => body as unknown as FormData,
        }),
      );
    },
    onSuccess: (scan) => {
      queryClient.setQueryData(aiKeys.scan(scan.id), scan);
      void queryClient.invalidateQueries({ queryKey: aiKeys.status });
    },
  });
}

/** Every edit returns the whole scan; the cache is replaced with it. */
export function useScanEdits(scanId: string) {
  const queryClient = useQueryClient();
  const onSuccess = (scan: Scan) => queryClient.setQueryData(aiKeys.scan(scanId), scan);
  const path = { scan_id: scanId };
  return {
    update: useMutation({
      mutationFn: ({ itemId, body }: { itemId: string; body: Schemas["ScanItemUpdate"] }) =>
        unwrap(
          api.PATCH("/api/v1/nutrition/scans/{scan_id}/items/{item_id}", {
            params: { path: { ...path, item_id: itemId } },
            body,
          }),
        ),
      onSuccess,
    }),
    add: useMutation({
      mutationFn: (body: Schemas["ScanItemCreate"]) =>
        unwrap(api.POST("/api/v1/nutrition/scans/{scan_id}/items", { params: { path }, body })),
      onSuccess,
    }),
    remove: useMutation({
      mutationFn: (itemId: string) =>
        unwrap(
          api.DELETE("/api/v1/nutrition/scans/{scan_id}/items/{item_id}", {
            params: { path: { ...path, item_id: itemId } },
          }),
        ),
      onSuccess,
    }),
    confirm: useMutation({
      mutationFn: (body: Schemas["ScanConfirm"]) =>
        unwrap(api.POST("/api/v1/nutrition/scans/{scan_id}/confirm", { params: { path }, body })),
      onSuccess: (scan) => {
        onSuccess(scan);
        void queryClient.invalidateQueries({ queryKey: nutritionKeys.all });
        void queryClient.invalidateQueries({ queryKey: aiKeys.insights });
      },
    }),
    discard: useMutation({
      mutationFn: () => unwrap(api.DELETE("/api/v1/nutrition/scans/{scan_id}", { params: { path } })),
    }),
  };
}

// --- FitCoach ---------------------------------------------------------------------------------

export function useConversations() {
  return useQuery({
    queryKey: aiKeys.conversations,
    queryFn: () => unwrap(api.GET("/api/v1/ai/conversations")),
  });
}

export function useConversation(id: string | null) {
  return useQuery({
    queryKey: aiKeys.conversation(id ?? "none"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/ai/conversations/{conversation_id}", { params: { path: { conversation_id: id! } } }),
      ),
    enabled: !!id,
  });
}

export async function createConversation() {
  return unwrap(api.POST("/api/v1/ai/conversations"));
}

export async function deleteConversation(id: string) {
  return unwrap(
    api.DELETE("/api/v1/ai/conversations/{conversation_id}", { params: { path: { conversation_id: id } } }),
  );
}

export type CoachEvent =
  | { type: "delta"; text: string }
  | { type: "tool"; name: string; label: string }
  | { type: "done"; message: ChatMessage }
  | { type: "error"; code: string; message: string; note: ChatMessage };

/** Parses a server-sent event stream into coach events. */
export async function* readCoachEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<CoachEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary: number;
    while ((boundary = buffer.indexOf("\n\n")) >= 0) {
      const chunk = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const data = chunk
        .split("\n")
        .filter((line) => line.startsWith("data: "))
        .map((line) => line.slice(6))
        .join("\n");
      if (data) yield JSON.parse(data) as CoachEvent;
    }
  }
}

/** Sends a message and yields the reply as it streams. Errors before streaming throw ApiError. */
export async function* sendCoachMessage(
  conversationId: string,
  text: string,
  signal?: AbortSignal,
): AsyncGenerator<CoachEvent> {
  const response = await authedFetch(`/api/v1/ai/conversations/${conversationId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ text }),
    signal,
  });
  if (!response.ok || !response.body) {
    let message = "The coach couldn't answer. Please try again.";
    let code = "HTTP_ERROR";
    try {
      const body = (await response.json()) as { error?: { code?: string; message?: string } };
      message = body.error?.message ?? message;
      code = body.error?.code ?? code;
    } catch {
      // Not JSON; keep the generic message.
    }
    throw new ApiError(response.status, code, message);
  }
  yield* readCoachEvents(response.body);
}

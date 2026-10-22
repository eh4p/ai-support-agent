import type { ChatResponse, Health } from "@/types/api";

const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export async function health(signal?: AbortSignal): Promise<Health> {
  const response = await fetch(`${baseUrl}/health`, { signal });
  if (!response.ok) throw new Error("Local API unavailable.");
  return response.json() as Promise<Health>;
}

export async function sendMessage(
  message: string, threadId: string | undefined, signal?: AbortSignal,
): Promise<ChatResponse> {
  let response: Response;
  try {
    response = await fetch(`${baseUrl}/chat`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, ...(threadId ? { thread_id: threadId } : {}) }), signal,
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new Error("Cannot reach the local API. Start FastAPI on port 8000 and try again.");
  }
  if (!response.ok) {
    const body: { detail?: unknown } = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "Check your message and try again.");
  }
  return response.json() as Promise<ChatResponse>;
}

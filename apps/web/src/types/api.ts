// Mirrored from FastAPI's ChatResponse; OpenAPI remains the authoritative contract.
export type Source = {
  chunk_id: string; document_id: string; title: string; section: string;
  path: string; snippet: string; score: number | null;
};
export type ToolName = "search_knowledge_base" | "calculate_subscription_price";
export type ChatResponse = {
  thread_id: string; answer: string; sources: Source[]; tools_used: ToolName[];
  provider: "mock" | "openai" | "deepseek"; abstained: boolean;
};
export type Health = {
  status: "ok" | "degraded"; provider: "mock" | "openai" | "deepseek";
  index_ready: boolean; inference_ready: boolean; fictional: boolean;
};

import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Chat } from "@/components/chat";
import { health, sendMessage } from "@/lib/api";
import type { ChatResponse } from "@/types/api";

vi.mock("@/lib/api", () => ({ health: vi.fn(), sendMessage: vi.fn() }));
const response: ChatResponse = {
  thread_id: "thread-a", answer: "The fictional refund request window is 14 days.",
  tools_used: ["search_knowledge_base"], provider: "mock", abstained: false,
  sources: [{ chunk_id: "refunds:0:0:real", document_id: "refunds", title: "Refund policy",
    section: "First subscription refund", path: "data/knowledge_base/refunds.md",
    snippet: "Request within 14 days.", score: .8 }],
};

beforeEach(() => {
  vi.mocked(health).mockResolvedValue({ status: "ok", provider: "mock", index_ready: true,
    inference_ready: true, fictional: true });
  vi.mocked(sendMessage).mockResolvedValue(response);
});

describe("chat", () => {
  it("labels DeepSeek live health and answers accurately", async () => {
    vi.mocked(health).mockResolvedValue({ status: "ok", provider: "deepseek", index_ready: true,
      inference_ready: true, fictional: true });
    vi.mocked(sendMessage).mockResolvedValue({ ...response, provider: "deepseek" });
    const user = userEvent.setup(); render(<Chat />);
    expect(await screen.findByText("Live DeepSeek")).toBeVisible();
    expect(screen.getByText(/Answers use live DeepSeek inference/)).toBeVisible();
    await user.type(screen.getByRole("textbox"), "Refund{Enter}");
    expect(await screen.findByText(response.answer)).toBeVisible();
    expect(screen.getByRole("article", { name: "Assistant response" })).toHaveTextContent("LIVE");
  });
  it("shows an honest empty state and a disabled blank submission", async () => {
    render(<Chat />);
    expect(screen.getByRole("region", { name: "Start a conversation" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();
    expect(await screen.findByText("Local mock demo")).toBeVisible();
  });

  it("submits, renders sources, and preserves the backend thread", async () => {
    const user = userEvent.setup(); render(<Chat />);
    await user.type(screen.getByRole("textbox"), "How do refunds work?");
    await user.click(screen.getByRole("button", { name: "Send message" }));
    expect(await screen.findByText(response.answer)).toBeVisible();
    await user.click(screen.getByText("Refund policy"));
    expect(screen.getByText("Request within 14 days.")).toBeVisible();
    expect(screen.getByLabelText("Tools used")).toHaveTextContent("Documentation search");
    await user.type(screen.getByRole("textbox"), "What about renewals?{Enter}");
    await waitFor(() => expect(sendMessage).toHaveBeenCalledTimes(2));
    expect(vi.mocked(sendMessage).mock.calls[1][1]).toBe("thread-a");
  });

  it("shows loading and prevents duplicate sends", async () => {
    let resolve!: (value: ChatResponse) => void;
    vi.mocked(sendMessage).mockReturnValue(new Promise((done) => { resolve = done; }));
    const user = userEvent.setup(); render(<Chat />);
    await user.type(screen.getByRole("textbox"), "Refund");
    await user.click(screen.getByRole("button", { name: "Send message" }));
    expect(screen.getByRole("status")).toHaveTextContent("Searching");
    expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();
    resolve(response);
    expect(await screen.findByText(response.answer)).toBeVisible();
  });

  it("shows an API error and restores the draft for retry", async () => {
    vi.mocked(sendMessage).mockRejectedValueOnce(new Error("Local index missing"));
    const user = userEvent.setup(); render(<Chat />);
    await user.type(screen.getByRole("textbox"), "Refund{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Local index missing");
    expect(screen.getByRole("textbox")).toHaveValue("Refund");
  });

  it("resets the thread when starting a new conversation", async () => {
    const user = userEvent.setup(); render(<Chat />);
    await user.type(screen.getByRole("textbox"), "Refund{Enter}");
    await screen.findByText(response.answer);
    await user.click(screen.getAllByRole("button", { name: /New conversation/i })[0]);
    expect(screen.queryByText(response.answer)).not.toBeInTheDocument();
    await user.type(screen.getByRole("textbox"), "Hello{Enter}");
    await waitFor(() => expect(sendMessage).toHaveBeenCalledTimes(2));
    expect(vi.mocked(sendMessage).mock.calls[1][1]).toBeUndefined();
  });

  it("keeps Shift+Enter as a newline and Enter as submission", async () => {
    const user = userEvent.setup(); render(<Chat />);
    await user.type(screen.getByRole("textbox"), "First{Shift>}{Enter}{/Shift}Second");
    expect(screen.getByRole("textbox")).toHaveValue("First\nSecond");
    expect(sendMessage).not.toHaveBeenCalled();
    await user.keyboard("{Enter}");
    expect(await screen.findByText(response.answer)).toBeVisible();
  });

  it("ignores a cancelled in-flight answer after reset", async () => {
    let resolve!: (value: ChatResponse) => void;
    vi.mocked(sendMessage).mockReturnValue(new Promise((done) => { resolve = done; }));
    const user = userEvent.setup(); render(<Chat />);
    await user.type(screen.getByRole("textbox"), "Refund{Enter}");
    await user.click(screen.getAllByRole("button", { name: /New conversation/i })[0]);
    resolve(response);
    await waitFor(() => expect(screen.queryByText(response.answer)).not.toBeInTheDocument());
    expect(screen.getByRole("region", { name: "Start a conversation" })).toBeVisible();
  });
});

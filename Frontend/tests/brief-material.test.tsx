import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeMaterial } from "./fixtures";

const apiMock = vi.fn();
vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return { ...actual, api: (...args: unknown[]) => apiMock(...args) };
});

import { ApiError } from "../lib/api";
import { BriefMaterial } from "../components/settings/brief-material";

function calls(method: string, path: string) {
  return apiMock.mock.calls.filter(([p, o]) => p === path && ((o as { method?: string })?.method ?? "GET") === method);
}

beforeEach(() => apiMock.mockReset());
afterEach(() => vi.useRealTimers());

describe("Brief material", () => {
  it("shows the pool, how much you've seen, and which AI will invent", async () => {
    apiMock.mockResolvedValue(makeMaterial());
    render(<BriefMaterial />);
    expect(await screen.findByText(/71% seen in your recent briefs · running low/)).toBeInTheDocument();
    expect(screen.getByText("Your brief material")).toBeInTheDocument();
    expect(screen.getByText(/Ollama \(local\)/)).toBeInTheDocument();
    expect(screen.getByText("llama3.2")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /Cities/ })).toBeChecked(); // auto kinds pre-selected
    expect(screen.getByRole("checkbox", { name: /Moods/ })).not.toBeChecked();
    expect(screen.getByText(/About 12 new items/)).toBeInTheDocument();
  });

  it("generates the chosen kinds, shows progress, then the result", async () => {
    let state = makeMaterial();
    apiMock.mockImplementation(async (path: string, opts: { method?: string; body?: unknown } = {}) => {
      if (opts.method === "POST" && path === "/settings/material/generate") {
        state = makeMaterial({ status: { ...state.status, state: "running", trigger: "manual" } });
        return state;
      }
      return state;
    });
    render(<BriefMaterial />);
    await userEvent.click(await screen.findByRole("checkbox", { name: /Constraints/ })); // untick one
    await userEvent.click(screen.getByRole("checkbox", { name: /Moods/ })); // tick another
    await userEvent.click(screen.getByRole("button", { name: "Generate new material" }));
    expect(calls("POST", "/settings/material/generate")[0][1]).toMatchObject({
      body: { kinds: ["location", "client_type", "name_word", "mood"] },
    });
    expect(await screen.findByText(/Your AI is inventing new material/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Inventing…" })).toBeDisabled();

    // The job finishes; the next poll shows what was added.
    state = makeMaterial({
      status: { state: "done", message: "Added 7 new items to your brief material.", added: { location: 3 },
                trigger: "manual", started_at: null, finished_at: null },
      terms: [{ id: "t1", kind: "location", label: "Valparaíso", summary: "a hill city of stairs", created_at: null }],
      limits: { max_terms: 600, used: 1 },
    });
    expect(await screen.findByText("Added 7 new items to your brief material.", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText("Valparaíso")).toBeInTheDocument();
    expect(screen.getByText(/Made by your AI · 1 of 600/)).toBeInTheDocument();
  });

  it("explains when the AI isn't ready and blocks generating", async () => {
    apiMock.mockResolvedValue(makeMaterial({
      ai: { available: false, reason: "Your Google Gemini connection isn't active.", provider_label: "Google Gemini",
            model: "gemini-2.5-flash", source: "user" },
    }));
    render(<BriefMaterial />);
    expect(await screen.findByText(/connection isn't active/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Set up your AI above/ })).toHaveAttribute("href", "#ai-choice");
    expect(screen.getByRole("button", { name: "Generate new material" })).toBeDisabled();
  });

  it("shows a failed run and server errors in plain words", async () => {
    apiMock.mockImplementation(async (path: string, opts: { method?: string } = {}) => {
      if (opts.method === "POST") throw new ApiError("That's a lot of generating. Wait a few minutes, then try again.", 429);
      return makeMaterial({
        status: { state: "failed", message: "We couldn't reach your local AI.", added: {}, trigger: "auto",
                  started_at: null, finished_at: null },
      });
    });
    render(<BriefMaterial />);
    expect(await screen.findByText("We couldn't reach your local AI.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Generate new material" }));
    expect(await screen.findByText(/That's a lot of generating/)).toBeInTheDocument();
  });

  it("switches automatic top-ups on", async () => {
    apiMock.mockImplementation(async (_p: string, opts: { method?: string; body?: { auto_generate?: boolean } } = {}) =>
      makeMaterial({ auto_generate: opts.method === "PUT" ? !!opts.body?.auto_generate : false }));
    render(<BriefMaterial />);
    const toggle = await screen.findByRole("checkbox", { name: /Top up automatically/ });
    expect(toggle).not.toBeChecked();
    await userEvent.click(toggle);
    expect(calls("PUT", "/settings/material")[0][1]).toMatchObject({ body: { auto_generate: true } });
    expect(await screen.findByRole("checkbox", { name: /Top up automatically/ })).toBeChecked();
  });

  it("removes one item, or everything after confirming", async () => {
    const withTerms = makeMaterial({
      terms: [
        { id: "t1", kind: "location", label: "Valparaíso", summary: "stairs", created_at: null },
        { id: "t2", kind: "name_word", label: "KALINDA", summary: "", created_at: null },
      ],
      limits: { max_terms: 600, used: 2 },
    });
    apiMock.mockImplementation(async (path: string, opts: { method?: string } = {}) => {
      if (opts.method === "DELETE" && path === "/settings/material/terms/t1")
        return { ...withTerms, terms: withTerms.terms.slice(1) };
      if (opts.method === "DELETE" && path === "/settings/material/terms") return { ...withTerms, terms: [] };
      return withTerms;
    });
    vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    render(<BriefMaterial />);
    const cities = (await screen.findByText("Cities", { selector: "h4" })).parentElement!;
    expect(within(cities).getByText("Valparaíso")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove Valparaíso" }));
    await act(async () => {});
    expect(screen.queryByText("Valparaíso")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Remove all" }));
    expect(calls("DELETE", "/settings/material/terms")).toHaveLength(0); // cancelled
    await userEvent.click(screen.getByRole("button", { name: "Remove all" }));
    expect(await screen.findByText(/Nothing yet/)).toBeInTheDocument();
  });
});

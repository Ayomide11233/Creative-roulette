import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { KEY, localResult, makeMaterial, makeView } from "./fixtures";

// --- mocks: the backend (api), auth and routing -------------------------------------

const apiMock = vi.fn();
vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return { ...actual, api: (...args: unknown[]) => apiMock(...args) };
});

const user = { id: "u1", handle: "ayo", email: "a@x.test", display_name: "A", portfolio_public: true, created_at: "" };
vi.mock("../lib/auth", () => ({
  useAuth: () => ({ user, loading: false, signOut: vi.fn() }),
  useRequireAuth: () => ({ user, loading: false }),
}));

let pathname = "/settings";
vi.mock("next/navigation", () => ({
  usePathname: () => pathname,
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

import { ApiError } from "../lib/api";
import SettingsPage from "../app/settings/page";
import { SiteHeader } from "../components/site-header";

function routes(handlers: Record<string, (body?: unknown) => unknown>) {
  // The brief-material section on the same page loads too; give it a quiet default.
  const all: Record<string, (body?: unknown) => unknown> = { "GET /settings/material": () => makeMaterial(), ...handlers };
  apiMock.mockImplementation(async (path: string, opts: { method?: string; body?: unknown } = {}) => {
    const key = `${opts.method ?? "GET"} ${path}`;
    const h = all[key];
    if (!h) throw new Error(`unexpected call ${key}`);
    return h(opts.body);
  });
}

function calls(method: string, path: string) {
  return apiMock.mock.calls.filter(([p, o]) => p === path && ((o as { method?: string })?.method ?? "GET") === method);
}

beforeEach(() => {
  apiMock.mockReset();
  pathname = "/settings";
});

describe("Settings page", () => {
  it("loads and explains the two options", async () => {
    routes({ "GET /settings/ai": () => makeView() });
    render(<SettingsPage />);
    expect(await screen.findByText("Choose how your AI works")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Local AI/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /Cloud AI/ })).not.toBeChecked();
    expect(screen.getByText(/You don't have to set anything up/)).toBeInTheDocument();
    expect(screen.getByText(/localhost/, { selector: "code" })).toBeInTheDocument();
    expect(screen.getByText(/host.docker.internal:11434/)).toBeInTheDocument();
    expect(screen.getByDisplayValue("http://localhost:11434")).toBeInTheDocument();
  });

  it("shows a friendly error and retries when loading fails", async () => {
    let fail = true;
    routes({
      "GET /settings/ai": () => {
        if (fail) throw new ApiError("Can't reach the machine. Check your connection and try again.", 0);
        return makeView();
      },
    });
    render(<SettingsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the machine");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Choose how your AI works")).toBeInTheDocument();
  });

  it("local: test connection fills the model lists, labels vision, and shows install commands", async () => {
    routes({
      "GET /settings/ai": () => makeView(),
      "POST /settings/ai/test": () => localResult(),
    });
    render(<SettingsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Test connection" }));
    expect(await screen.findByText(/Connected, and found 2 models/)).toBeInTheDocument();
    const textSelect = screen.getAllByRole("combobox")[0];
    expect(within(textSelect).getByRole("option", { name: "gemma3:4b · can see images" })).toBeInTheDocument();
    expect(within(textSelect).getByRole("option", { name: "llama3.2:latest · text only" })).toBeInTheDocument();
    expect(screen.getByText("ollama pull qwen2.5vl:7b")).toBeInTheDocument();
    expect(screen.getByText("Your vision model isn't installed yet.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh installed models" })).toBeInTheDocument();
    expect(calls("POST", "/settings/ai/test")[0][1]).toMatchObject({
      body: { provider: "ollama", base_url: "http://localhost:11434" },
    });
  });

  it("local: manual model entry is saved", async () => {
    let saved: unknown = null;
    routes({
      "GET /settings/ai": () => makeView(),
      "POST /settings/ai/test": () => localResult({ vision_model: null, text_model: null, problems: [], ok: true }),
      "PUT /settings/ai": (body) => {
        saved = body;
        return makeView({
          mode: "custom",
          settings: { provider: "ollama", base_url: "http://localhost:11434", text_model: "llama3.2:latest", vision_model: "my-own-vision:latest", updated_at: null },
        });
      },
    });
    render(<SettingsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Test connection" }));
    await screen.findByText(/Connected/);
    const [textSelect, visionSelect] = screen.getAllByRole("combobox");
    await userEvent.selectOptions(textSelect, "llama3.2:latest");
    await userEvent.selectOptions(visionSelect, "Type a model name…");
    const input = screen.getByPlaceholderText("e.g. gemma3:4b");
    await userEvent.clear(input);
    await userEvent.type(input, "my-own-vision:latest");
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText(/Saved. Client questions and reviews now use this AI/)).toBeInTheDocument();
    expect(saved).toEqual({
      provider: "ollama", base_url: "http://localhost:11434", text_model: "llama3.2:latest", vision_model: "my-own-vision:latest",
    });
    expect(screen.queryByText("Unsaved changes")).not.toBeInTheDocument();
  });

  it("shows understandable errors for invalid configurations", async () => {
    routes({
      "GET /settings/ai": () => makeView(),
      "PUT /settings/ai": () => {
        throw new ApiError("Remove the username or password from the address. Keys go in the API key box.", 422);
      },
    });
    render(<SettingsPage />);
    const address = await screen.findByDisplayValue("http://localhost:11434");
    await userEvent.clear(address);
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter your Ollama address");
    expect(calls("PUT", "/settings/ai")).toHaveLength(0); // caught before calling the server

    await userEvent.type(address, "http://localhost:11434");
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Remove the username or password");
  });

  it("reset asks first, then returns to defaults", async () => {
    const custom = makeView({
      mode: "custom",
      settings: { provider: "ollama", base_url: "http://box:11434", text_model: "qwen3", vision_model: "qwen2.5vl:7b", updated_at: null },
    });
    routes({ "GET /settings/ai": () => custom, "DELETE /settings/ai": () => makeView() });
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    render(<SettingsPage />);
    await screen.findByDisplayValue("http://box:11434");
    await userEvent.click(screen.getByRole("button", { name: "Reset to defaults" }));
    expect(calls("DELETE", "/settings/ai")).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Reset to defaults" }));
    expect(await screen.findByText(/Back to the default/)).toBeInTheDocument();
    expect(screen.getByDisplayValue("http://localhost:11434")).toBeInTheDocument();
    expect(confirm).toHaveBeenCalledTimes(2);
  });

  it("cloud: key field is masked, links to the provider, and is cleared after connecting", async () => {
    const connectedView = makeView({
      mode: "custom",
      settings: { provider: "anthropic", base_url: null, text_model: "claude-opus-5-5", vision_model: "claude-opus-5-5", updated_at: null },
      connection: { provider: "anthropic", base_url: null, expires_at: new Date(Date.now() + 3 * 3600_000).toISOString() },
    });
    routes({
      "GET /settings/ai": () => makeView(),
      "POST /settings/ai/connection": () => ({
        connection: connectedView.connection,
        settings: connectedView,
        test: {
          ok: true, reachable: true, error: null, problems: [], warnings: [],
          models: [{ name: "claude-opus-5-5", vision: true }, { name: "claude-haiku-5-5", vision: true }],
          text_model: { name: "claude-opus-5-5", found: true, vision: true, install_command: null, message: null },
          vision_model: { name: "claude-opus-5-5", found: true, vision: true, install_command: null, message: null },
        },
      }),
    });
    render(<SettingsPage />);
    await userEvent.click(await screen.findByRole("radio", { name: /Cloud AI/ }));
    expect(await screen.findByRole("radio", { name: /Anthropic/ })).toBeChecked();
    const keyInput = screen.getByLabelText(/^API key/);
    expect(keyInput).toHaveAttribute("type", "password");
    expect(screen.getByRole("link", { name: /Get an API key from Anthropic/ })).toHaveAttribute(
      "href", "https://platform.claude.com/settings/keys",
    );
    expect(screen.getByText(/Never share your key with anyone/)).toBeInTheDocument();
    expect(screen.getByText(/Not connected to Anthropic/)).toBeInTheDocument();

    await userEvent.type(keyInput, KEY);
    await userEvent.click(screen.getByRole("button", { name: "Connect" }));
    expect(await screen.findByText(/Connected to Anthropic \(Claude\) ·/)).toBeInTheDocument();
    expect(keyInput).toHaveValue("");
    expect(calls("POST", "/settings/ai/connection")[0][1]).toMatchObject({ body: { provider: "anthropic", api_key: KEY } });

    // Nothing about the key in browser storage or the page.
    const stored = JSON.stringify({ ...window.localStorage }) + JSON.stringify({ ...window.sessionStorage });
    expect(stored).not.toContain(KEY);
    expect(document.body.innerHTML).not.toContain(KEY);
    expect(window.location.href).not.toContain(KEY);
  });

  it("cloud: a failed connection never shows a connected state", async () => {
    routes({
      "GET /settings/ai": () => makeView(),
      "POST /settings/ai/connection": () => {
        throw new ApiError("OpenAI didn't accept your API key. Check that you copied all of it.", 400);
      },
    });
    render(<SettingsPage />);
    await userEvent.click(await screen.findByRole("radio", { name: /Cloud AI/ }));
    await userEvent.click(await screen.findByRole("radio", { name: /^OpenAI/ }));
    await userEvent.type(screen.getByLabelText(/^API key/), KEY);
    await userEvent.click(screen.getByRole("button", { name: "Connect" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("didn't accept your API key");
    expect(screen.queryByText(/Connected to OpenAI ·/)).not.toBeInTheDocument();
    expect(screen.getByText(/Not connected to OpenAI/)).toBeInTheDocument();
    expect(screen.getByLabelText(/^API key/)).toHaveValue("");
    expect(document.body.innerHTML).not.toContain(KEY);
  });

  it("cloud: connect without a key asks for one instead of calling the server", async () => {
    routes({ "GET /settings/ai": () => makeView() });
    render(<SettingsPage />);
    await userEvent.click(await screen.findByRole("radio", { name: /Cloud AI/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Connect" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Paste your API key");
    expect(calls("POST", "/settings/ai/connection")).toHaveLength(0);
  });

  it("cloud: disconnect removes the connection", async () => {
    const connected = makeView({
      mode: "custom",
      settings: { provider: "gemini", base_url: null, text_model: "gemini-2.5-flash", vision_model: "gemini-2.5-flash", updated_at: null },
      connection: { provider: "gemini", base_url: null, expires_at: new Date(Date.now() + 3600_000).toISOString() },
    });
    routes({
      "GET /settings/ai": () => connected,
      "DELETE /settings/ai/connection": () => ({ ...connected, connection: null }),
    });
    render(<SettingsPage />);
    expect(await screen.findByText(/Connected to Google Gemini ·/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Disconnect" }));
    expect(await screen.findByText(/Disconnected. The key was removed/)).toBeInTheDocument();
    expect(screen.getByText(/Not connected to Google Gemini/)).toBeInTheDocument();
  });
});

describe("Navigation", () => {
  it("the header links to Settings", () => {
    pathname = "/spin";
    render(<SiteHeader />);
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");
  });

  it("the Settings link is highlighted on the settings page", async () => {
    pathname = "/settings";
    render(<SiteHeader />);
    await waitFor(() => expect(screen.getByRole("link", { name: "Settings" }).className).toContain("text-signal"));
  });
});

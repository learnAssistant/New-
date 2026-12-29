import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Provider } from "react-redux";
import { MemoryRouter } from "react-router-dom";
import { makeStore } from "../app/store";
import { api } from "../api/baseApi";
import { setCredentials, clearCredentials } from "../api/credentials";
import { AssistantPage } from "../features/assistant/AssistantPage";
const stores: ReturnType<typeof makeStore>[] = [];
function wrap(page: string) {
  const store = makeStore();
  stores.push(store);
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <AssistantPage page={page} />
      </MemoryRouter>
    </Provider>,
  );
}
function response(value: unknown) {
  return new Response(JSON.stringify(value), {
    headers: { "Content-Type": "application/json" },
  });
}
beforeEach(() =>
  setCredentials("http://127.0.0.1:8000", "assistant-test-token"),
);
afterEach(() => {
  for (const store of stores.splice(0))
    store.dispatch(api.util.resetApiState());
  clearCredentials();
  vi.unstubAllGlobals();
});
it("renders model registry and posts an authenticated model update", async () => {
  const mock = vi.fn(async (url: URL, options: RequestInit) => {
    expect(url.origin).toBe("http://127.0.0.1:8000");
    expect(options.headers).toMatchObject({
      Authorization: "Bearer assistant-test-token",
    });
    if (options.method === "POST") {
      expect(JSON.parse(String(options.body))).toMatchObject({
        name: "My model",
        model: "provider-model",
      });
      return response({ saved: true });
    }
    return response({
      items: [],
      settings: {
        default: "",
        fallbacks: [],
        retries: 1,
        delay: 0.5,
        timeout: 30,
        budget_micros: 10000000,
      },
    });
  });
  vi.stubGlobal("fetch", mock);
  wrap("models");
  fireEvent.change(screen.getByLabelText("Display name"), {
    target: { value: "My model" },
  });
  fireEvent.change(screen.getByLabelText("Provider model ID"), {
    target: { value: "provider-model" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save model" }));
  expect(await screen.findByText("Saved.")).toBeInTheDocument();
  await waitFor(() =>
    expect(mock.mock.calls.some(([, o]) => o.method === "POST")).toBe(true),
  );
});
it("shows a no-evidence answer rather than inventing sources", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: URL, options: RequestInit) =>
      options.method === "POST"
        ? response({
            found: false,
            answer: "No evidence found.",
            sources: [],
            possible_conflict: [],
            method: "Local search",
          })
        : response({ folders: [] }),
    ),
  );
  wrap("documents");
  fireEvent.change(screen.getByLabelText("Question"), {
    target: { value: "Unknown question" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Find evidence" }));
  expect(await screen.findByText("No evidence found.")).toBeInTheDocument();
});

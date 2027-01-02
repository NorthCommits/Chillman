import { describe, it, expect, vi, beforeEach, afterEach, assertType } from "vitest";
import { runPlayground } from "./api";
import type { IdentifierType } from "./api";

assertType<IdentifierType>("BANK_ACCOUNT");
// @ts-expect-error - "ACCOUNT" must not be part of the IdentifierType union
assertType<IdentifierType>("ACCOUNT");
// @ts-expect-error - unknown strings must not pass; the union must not fall back to string
assertType<IdentifierType>("UNKNOWN");

describe("runPlayground", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("POSTs JSON with text and use_model, returns ok on 200", async () => {
    const body = {
      masked_text: "x",
      detections: [],
      reply_masked: null,
      reply_restored: null,
      model_error: null,
    };
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const result = await runPlayground("hello", true);
    expect(result).toEqual({ kind: "ok", data: body });
    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ text: "hello", use_model: true });
  });

  it("returns throttled with rate_limited reason on 429 without a body reason", async () => {
    fetchMock.mockResolvedValueOnce(new Response("nope", { status: 429 }));
    const result = await runPlayground("x", false);
    expect(result).toEqual({ kind: "throttled", reason: "rate_limited" });
  });

  it("returns throttled with daily_limit reason on 429 when the body says so", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ reason: "daily_limit" }), {
        status: 429,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const result = await runPlayground("x", false);
    expect(result).toEqual({ kind: "throttled", reason: "daily_limit" });
  });

  it("returns error with status on other non-200", async () => {
    fetchMock.mockResolvedValueOnce(new Response("boom", { status: 500 }));
    const result = await runPlayground("x", false);
    expect(result).toEqual({ kind: "error", status: 500 });
  });

  it("uses a relative path when VITE_API_URL is empty, so the Vite dev proxy can handle it", async () => {
    vi.stubEnv("VITE_API_URL", "");
    fetchMock.mockResolvedValueOnce(new Response("{}", { status: 200 }));
    await runPlayground("x", false);
    const [url] = fetchMock.mock.calls[0];
    expect(url).toBe("/v1/playground/run");
    vi.unstubAllEnvs();
  });

  it("uses VITE_API_URL as the base when set, for production builds", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.example");
    fetchMock.mockResolvedValueOnce(new Response("{}", { status: 200 }));
    await runPlayground("x", false);
    const [url] = fetchMock.mock.calls[0];
    expect(url).toBe("https://api.example/v1/playground/run");
    vi.unstubAllEnvs();
  });
});

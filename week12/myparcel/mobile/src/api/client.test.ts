import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiClient,
  ApiError,
  DEFAULT_API_BASE_URL,
  normalizeBaseUrl,
  validateBaseUrl,
} from "./client";

function mockFetch(status: number, body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    text: async () => (body === undefined ? "" : JSON.stringify(body)),
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("normalizeBaseUrl", () => {
  it("adds an http scheme and trims trailing slashes", () => {
    expect(normalizeBaseUrl(" 192.168.1.20:8000/api/ ")).toBe(
      "http://192.168.1.20:8000/api",
    );
  });

  it("keeps an explicit https URL", () => {
    expect(normalizeBaseUrl("https://api.example.test/api")).toBe(
      "https://api.example.test/api",
    );
  });

  it("falls back to the emulator default for a blank value", () => {
    expect(normalizeBaseUrl("   ")).toBe(
      DEFAULT_API_BASE_URL.replace(/\/+$/, ""),
    );
  });
});

describe("validateBaseUrl", () => {
  it("rejects an empty URL", () => {
    expect(validateBaseUrl("")).toMatch(/enter/i);
  });

  it("accepts a LAN URL with a port and path", () => {
    expect(validateBaseUrl("http://192.168.1.20:8000/api")).toBeNull();
  });

  it("accepts a host without an explicit scheme", () => {
    expect(validateBaseUrl("192.168.1.20:8000/api")).toBeNull();
  });

  it("rejects garbage", () => {
    expect(validateBaseUrl("http://not a host")).toMatch(/valid url/i);
  });
});

describe("ApiClient", () => {
  it("logs in without an Authorization header", async () => {
    const fetchMock = mockFetch(200, { token: "demo-token", demo: true });
    const client = new ApiClient("http://localhost:8000/api");

    await expect(client.login("demo-owner")).resolves.toEqual({
      token: "demo-token",
      demo: true,
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://localhost:8000/api/owner/session");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({
      access_code: "demo-owner",
    });
    const headers = init.headers as Record<string, string>;
    expect(headers.Authorization).toBeUndefined();
  });

  it("sends the demo bearer token on owner reads", async () => {
    const fetchMock = mockFetch(200, {
      pending_requests: 4,
      in_progress: 1,
      completed: 1,
      partner_leads: 0,
      demo_date: "2026-11-20",
    });
    const client = new ApiClient("http://localhost:8000/api", "demo-token");

    await client.dashboard();

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://localhost:8000/api/owner/dashboard");
    expect((init.headers as Record<string, string>).Authorization).toBe(
      "Bearer demo-token",
    );
  });

  it("maps a validation-style error envelope to ApiError", async () => {
    mockFetch(401, {
      error: { code: "UNAUTHORIZED", message: "Invalid demo access code" },
    });
    const client = new ApiClient("http://localhost:8000/api");

    await expect(client.login("wrong")).rejects.toMatchObject({
      name: "ApiError",
      status: 401,
      code: "UNAUTHORIZED",
      message: "Invalid demo access code",
    });
  });

  it("reports an unreachable backend with the configured URL", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new Error("network down")),
    );
    const client = new ApiClient("http://192.168.1.20:8000/api", "demo-token");

    await expect(client.dashboard()).rejects.toSatisfy((error: unknown) => {
      return (
        error instanceof ApiError &&
        error.code === "network_error" &&
        error.message.includes("192.168.1.20:8000") &&
        error.message.includes("10.0.2.2:8000")
      );
    });
  });

  it("encodes shipment ids in detail paths", async () => {
    const fetchMock = mockFetch(404, {
      error: { code: "NOT_FOUND", message: "Shipment not found" },
    });
    const client = new ApiClient("http://localhost:8000/api", "demo-token");

    await expect(client.getShipment("S 1001")).rejects.toBeInstanceOf(ApiError);
    const [url] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://localhost:8000/api/owner/shipments/S%201001");
  });

  it("sends explicit approval for simulated outreach", async () => {
    const fetchMock = mockFetch(200, {
      status: "CONTACTED",
      conversation_id: "PC-1",
      sent_message_id: "M-101",
      thread_id: "T-101",
      simulated: true,
    });
    const client = new ApiClient("http://localhost:8000/api", "demo-token");

    await client.approveOutreach("L-1", true);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      "http://localhost:8000/api/owner/scout/leads/L-1/approve-outreach",
    );
    expect(JSON.parse(String(init.body))).toEqual({ approve: true });
  });

  it("assigns a compatible offer with the chosen offer id", async () => {
    const fetchMock = mockFetch(200, {
      id: "S-1009",
      reference: "MP-2026-1009",
      status: "ASSIGNED",
    });
    const client = new ApiClient("http://localhost:8000/api", "demo-token");

    await client.assignOffer("S-1009", "O-2001");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      "http://localhost:8000/api/owner/shipments/S-1009/assign",
    );
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ offer_id: "O-2001" });
  });

  it("sends a status transition with an optional note", async () => {
    const fetchMock = mockFetch(200, { id: "S-1009", status: "IN_TRANSIT" });
    const client = new ApiClient("http://localhost:8000/api", "demo-token");

    await client.updateStatus("S-1009", "IN_TRANSIT", "Departed Prague");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      "http://localhost:8000/api/owner/shipments/S-1009/status",
    );
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(String(init.body))).toEqual({
      status: "IN_TRANSIT",
      note: "Departed Prague",
    });
  });

  it("asks the backend to auto-select a simulated reply", async () => {
    const fetchMock = mockFetch(200, {
      conversation_id: "PC-2",
      message_id: "M-002",
      thread_id: "T-001",
      classification: "INTERESTED",
      rationale: "ok",
      extracted_terms: {},
      next_action: "review",
      lead_status: "REPLIED",
      simulated: true,
    });
    const client = new ApiClient("http://localhost:8000/api", "demo-token");

    await client.simulateReply("L-1");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      "http://localhost:8000/api/owner/scout/leads/L-1/simulate-reply",
    );
    expect(JSON.parse(String(init.body))).toEqual({});
  });
});

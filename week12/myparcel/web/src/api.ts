import type {
  IntakeMessageResponse,
  PublicTracking,
  ShipmentCreatePayload,
  ShipmentCreated,
} from "./types";

const API_BASE = (
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ??
  // Use the IPv4 loopback explicitly. On Windows, "localhost" can resolve to
  // ::1 first while Uvicorn listens on IPv4 only, which breaks the portal.
  "http://127.0.0.1:8000/api"
).replace(/\/$/, "");

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(
    status: number,
    code: string,
    message: string,
    details: unknown = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

interface ErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new ApiError(
      0,
      "network_error",
      "Could not reach the MyParcel service. Check that the API is running.",
    );
  }

  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }

  if (!response.ok) {
    const envelope = (body ?? {}) as ErrorEnvelope;
    const info = envelope.error;
    throw new ApiError(
      response.status,
      info?.code ?? "http_error",
      info?.message ?? `Request failed (${response.status}).`,
      info?.details ?? null,
    );
  }

  return body as T;
}

export function createShipment(
  payload: ShipmentCreatePayload,
): Promise<ShipmentCreated> {
  return request<ShipmentCreated>("/shipments", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getTracking(token: string): Promise<PublicTracking> {
  return request<PublicTracking>(`/tracking/${encodeURIComponent(token)}`);
}

export function sendIntakeMessage(payload: {
  session_id?: string | null;
  message: string;
  confirm?: boolean;
}): Promise<IntakeMessageResponse> {
  const body: Record<string, unknown> = {
    message: payload.message,
    confirm: payload.confirm ?? false,
  };
  if (payload.session_id) {
    body.session_id = payload.session_id;
  }
  return request<IntakeMessageResponse>("/intake/message", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

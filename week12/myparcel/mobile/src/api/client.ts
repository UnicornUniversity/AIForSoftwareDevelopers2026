import type {
  ApprovalResult,
  Campaign,
  CampaignCreate,
  CampaignDetail,
  CampaignList,
  Dashboard,
  DraftResult,
  Lead,
  LeadList,
  MatchResponse,
  OwnerSession,
  ReplyResult,
  Shipment,
  ShipmentList,
  ShipmentStatus,
} from "./types";

export const DEMO_CAMPAIGN: CampaignCreate = {
  target_country: "NL",
  target_routes: [
    { origin: "Rotterdam", destination: "Prague" },
    { origin: "Amsterdam", destination: "Brno" },
    { origin: "Utrecht", destination: "Prague" },
  ],
  criteria: {
    groupage_required: true,
    min_capacity_m3: 40,
    max_lead_time_days: 5,
  },
};

export const DEFAULT_API_BASE_URL =
  process.env.EXPO_PUBLIC_API_URL?.trim() || "http://10.0.2.2:8000/api";

/** Add a scheme when omitted and remove trailing slashes. */
export function normalizeBaseUrl(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) {
    return DEFAULT_API_BASE_URL.replace(/\/+$/, "");
  }
  const withScheme = /^https?:\/\//i.test(trimmed)
    ? trimmed
    : `http://${trimmed}`;
  return withScheme.replace(/\/+$/, "");
}

/** Returns a user-facing error message, or null when the value looks usable. */
export function validateBaseUrl(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed) {
    return "Enter the backend API URL.";
  }
  let parsed: URL;
  try {
    parsed = new URL(normalizeBaseUrl(trimmed));
  } catch {
    return "Enter a valid URL, for example http://10.0.2.2:8000/api.";
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return "Use an http:// or https:// URL.";
  }
  if (!parsed.hostname) {
    return "The URL is missing a host name.";
  }
  return null;
}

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

const TIMEOUT_MS = 15_000;

export class ApiClient {
  readonly baseUrl: string;
  private readonly token: string | null;

  constructor(baseUrl: string, token?: string | null) {
    this.baseUrl = normalizeBaseUrl(baseUrl);
    this.token = token ?? null;
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), TIMEOUT_MS);
    const headers: Record<string, string> = {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...(this.token ? { Authorization: `Bearer ${this.token}` } : {}),
    };

    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${path}`, {
        ...init,
        headers,
        signal: controller.signal,
      });
    } catch {
      if (controller.signal.aborted) {
        throw new ApiError(
          0,
          "timeout",
          `The backend at ${this.baseUrl} did not respond in time. Check that it is running and reachable from this device. In the Android emulator use http://10.0.2.2:8000/api and allow Expo Go's nearby-devices/local-network permission.`,
        );
      }
      throw new ApiError(
        0,
        "network_error",
        `Cannot reach the backend at ${this.baseUrl}. In the Android emulator use http://10.0.2.2:8000/api and allow Expo Go's nearby-devices/local-network permission. On a physical phone, use the laptop's LAN address (not localhost), keep both devices on the same network, and allow port 8000 through the firewall.`,
      );
    } finally {
      clearTimeout(timeout);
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
      throw new ApiError(
        response.status,
        envelope.error?.code ?? "http_error",
        envelope.error?.message ??
          `Request failed with status ${response.status}.`,
        envelope.error?.details ?? null,
      );
    }

    return body as T;
  }

  login(accessCode: string): Promise<OwnerSession> {
    return this.request<OwnerSession>("/owner/session", {
      method: "POST",
      body: JSON.stringify({ access_code: accessCode }),
    });
  }

  dashboard(): Promise<Dashboard> {
    return this.request<Dashboard>("/owner/dashboard");
  }

  listShipments(status?: ShipmentStatus): Promise<ShipmentList> {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    return this.request<ShipmentList>(`/owner/shipments${query}`);
  }

  getShipment(shipmentId: string): Promise<Shipment> {
    return this.request<Shipment>(
      `/owner/shipments/${encodeURIComponent(shipmentId)}`,
    );
  }

  getMatches(shipmentId: string): Promise<MatchResponse> {
    return this.request<MatchResponse>(
      `/owner/shipments/${encodeURIComponent(shipmentId)}/matches`,
    );
  }

  assignOffer(shipmentId: string, offerId: string): Promise<Shipment> {
    return this.request<Shipment>(
      `/owner/shipments/${encodeURIComponent(shipmentId)}/assign`,
      {
        method: "POST",
        body: JSON.stringify({ offer_id: offerId }),
      },
    );
  }

  updateStatus(
    shipmentId: string,
    status: ShipmentStatus,
    note?: string,
  ): Promise<Shipment> {
    return this.request<Shipment>(
      `/owner/shipments/${encodeURIComponent(shipmentId)}/status`,
      {
        method: "PATCH",
        body: JSON.stringify(note ? { status, note } : { status }),
      },
    );
  }

  listLeads(): Promise<LeadList> {
    return this.request<LeadList>("/owner/scout/leads");
  }

  listCampaigns(): Promise<CampaignList> {
    return this.request<CampaignList>("/owner/scout/campaigns");
  }

  createCampaign(payload: CampaignCreate = DEMO_CAMPAIGN): Promise<Campaign> {
    return this.request<Campaign>("/owner/scout/campaigns", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  getCampaign(campaignId: string): Promise<CampaignDetail> {
    return this.request<CampaignDetail>(
      `/owner/scout/campaigns/${encodeURIComponent(campaignId)}`,
    );
  }

  runCampaign(campaignId: string): Promise<CampaignDetail> {
    return this.request<CampaignDetail>(
      `/owner/scout/campaigns/${encodeURIComponent(campaignId)}/run`,
      { method: "POST" },
    );
  }

  draftLead(leadId: string): Promise<DraftResult> {
    return this.request<DraftResult>(
      `/owner/scout/leads/${encodeURIComponent(leadId)}/draft`,
      { method: "POST" },
    );
  }

  approveOutreach(
    leadId: string,
    approve: boolean,
  ): Promise<ApprovalResult> {
    return this.request<ApprovalResult>(
      `/owner/scout/leads/${encodeURIComponent(leadId)}/approve-outreach`,
      {
        method: "POST",
        body: JSON.stringify({ approve }),
      },
    );
  }

  simulateReply(leadId: string, messageId?: string): Promise<ReplyResult> {
    return this.request<ReplyResult>(
      `/owner/scout/leads/${encodeURIComponent(leadId)}/simulate-reply`,
      {
        method: "POST",
        body: JSON.stringify(messageId ? { message_id: messageId } : {}),
      },
    );
  }

  decideLead(
    leadId: string,
    decision: "APPROVED" | "REJECTED",
    reason?: string,
  ): Promise<Lead> {
    return this.request<Lead>(
      `/owner/scout/leads/${encodeURIComponent(leadId)}/decision`,
      {
        method: "POST",
        body: JSON.stringify(reason ? { decision, reason } : { decision }),
      },
    );
  }
}

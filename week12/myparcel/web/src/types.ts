export type ShipmentStatus =
  | "REQUESTED"
  | "MATCHED"
  | "ASSIGNED"
  | "IN_TRANSIT"
  | "DELIVERED"
  | "CANCELLED";

export interface ShipmentCreatePayload {
  origin: string;
  destination: string;
  pickup_date: string;
  pickup_window?: string;
  cargo_description: string;
  volume_m3: number;
  dimensions?: string;
  weight_kg?: number;
  contact_name: string;
  contact_email: string;
  handling_notes?: string;
}

export interface ShipmentCreated {
  id: string;
  reference: string;
  public_token: string;
  status: ShipmentStatus;
  tracking_path?: string;
}

export interface IntakeToolEvent {
  tool: string;
  arguments: Record<string, unknown>;
  ok: boolean;
  result: string;
}

export interface IntakeDraft {
  origin?: string;
  destination?: string;
  pickup_date?: string;
  pickup_window?: string;
  cargo_description?: string;
  volume_m3?: number;
  dimensions?: string;
  weight_kg?: number;
  contact_name?: string;
  contact_email?: string;
  handling_notes?: string;
}

export interface IntakeMessageResponse {
  session_id: string;
  reply: string;
  awaiting_confirmation: boolean;
  draft: IntakeDraft | null;
  created: ShipmentCreated | null;
  tool_events: IntakeToolEvent[];
  trace_ids: string[];
}

export interface PublicTracking {
  reference: string;
  status: ShipmentStatus;
  origin: string;
  destination: string;
  pickup_date: string;
  pickup_window: string | null;
  volume_m3: number;
}

export const STATUS_LABELS: Record<ShipmentStatus, string> = {
  REQUESTED: "Requested",
  MATCHED: "Matched",
  ASSIGNED: "Assigned",
  IN_TRANSIT: "In transit",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

export type ShipmentStatus =
  | "REQUESTED"
  | "MATCHED"
  | "ASSIGNED"
  | "IN_TRANSIT"
  | "DELIVERED"
  | "CANCELLED";

export interface OwnerSession {
  token: string;
  demo: boolean;
}

export interface Assignment {
  id: string;
  offer_id: string;
  carrier_id: string;
  carrier_name: string;
  assigned_at: string;
  status: string;
}

export interface Shipment {
  id: string;
  reference: string;
  public_token: string;
  origin: string;
  destination: string;
  pickup_date: string;
  pickup_window: string | null;
  cargo_description: string;
  volume_m3: number;
  dimensions: string | null;
  weight_kg: number | null;
  contact_name: string;
  contact_email: string;
  handling_notes: string | null;
  status: ShipmentStatus;
  assignment: Assignment | null;
  created_at: string;
  updated_at: string;
}

export interface ShipmentList {
  items: Shipment[];
  count: number;
}

export interface Dashboard {
  pending_requests: number;
  in_progress: number;
  completed: number;
  partner_leads: number;
  demo_date: string;
}

export interface CarrierBrief {
  id: string;
  name: string;
  city: string | null;
}

export interface Offer {
  id: string;
  carrier_id: string;
  origin: string;
  destination: string;
  available_from: string;
  available_to: string;
  capacity_m3: number;
  rate_eur_per_m3: number | null;
  lead_time_days: number;
  groupage: boolean;
  status: string;
  source: string;
}

export interface MatchItem {
  offer: Offer;
  carrier: CarrierBrief;
  rank: number;
  components: Record<string, number | string | boolean>;
  reasons: string[];
}

export interface MatchResponse {
  shipment_id: string;
  matches: MatchItem[];
  no_match_reason: string | null;
}

export interface RouteOption {
  origin: string;
  destination: string;
  capacity_m3: number | null;
  frequency: string | null;
  minimum_volume_m3: number | null;
  note: string | null;
}

export interface EvidenceItem {
  field: string;
  quote: string;
  source: string;
}

export interface ExtractedTerms {
  routes: RouteOption[];
  rate_eur_per_m3: number | null;
  lead_time_days: number | null;
  lead_time_text: string | null;
  frequency: string | null;
  minimum_volume_m3: number | null;
  capacity_m3: number | null;
  groupage: boolean | null;
  conditions: string[];
  source_message_id: string | null;
}

export interface Conversation {
  id: string;
  lead_id: string;
  message_id: string | null;
  direction: string;
  subject: string | null;
  body: string;
  language: string;
  classification: string | null;
  extracted_terms_json: ExtractedTerms | null;
  simulated: boolean;
  created_at: string;
}

export interface Draft {
  subject_nl: string;
  subject_en: string;
  dutch: string;
  english: string;
  simulated: boolean;
  mode: string;
  notice: string | null;
}

export interface Lead {
  id: string;
  campaign_id: string;
  carrier_name: string;
  domain: string | null;
  website: string | null;
  city: string | null;
  contact_email: string | null;
  routes_json: RouteOption[];
  groupage: boolean | null;
  groupage_min_m3: number | null;
  capacity_m3: number | null;
  lead_time_days: number | null;
  lead_time_text: string | null;
  frequency: string | null;
  rate_eur_per_m3: number | null;
  rate_conditions: string | null;
  minimum_volume_m3: number | null;
  conditions_json: string[];
  serves_target_country: boolean | null;
  fit_note: string | null;
  evidence_json: EvidenceItem[];
  score: number;
  score_breakdown_json: Record<string, number>;
  missing_facts_json: string[];
  draft_json: Draft | null;
  next_action: string | null;
  decision_reason: string | null;
  status: string;
  created_at: string;
  conversations: Conversation[];
}

export interface LeadList {
  items: Lead[];
  count: number;
}

export interface Campaign {
  id: string;
  target_country: string;
  target_routes_json: { origin: string; destination: string }[];
  criteria_json: {
    groupage_required?: boolean;
    min_capacity_m3?: number;
    max_lead_time_days?: number;
  };
  status: string;
  lead_count: number;
  created_at: string;
}

export interface CampaignDetail extends Campaign {
  leads: Lead[];
}

export interface CampaignCreate {
  target_country: string;
  target_routes: { origin: string; destination: string }[];
  criteria: {
    groupage_required: boolean;
    min_capacity_m3: number;
    max_lead_time_days: number;
  };
}

export interface CampaignList {
  items: Campaign[];
  count: number;
}

export interface DraftResult extends Draft {
  status: string;
}

export interface ApprovalResult {
  status: string;
  conversation_id: string;
  sent_message_id: string;
  thread_id: string;
  simulated: boolean;
}

export interface ReplyResult {
  conversation_id: string;
  message_id: string;
  thread_id: string;
  classification: string;
  rationale: string;
  extracted_terms: ExtractedTerms;
  next_action: string;
  lead_status: string;
  simulated: boolean;
}

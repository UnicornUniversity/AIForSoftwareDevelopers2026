import type { ShipmentCreatePayload } from "./types";

export const DEMO_DATE =
  (import.meta.env.VITE_DEMO_DATE as string | undefined) ?? "2026-11-20";

/** Public token of seeded shipment S-1001 (deterministic from fixtures/seed/seed.json). */
export const DEMO_TRACKING_TOKEN = "tok_9f2c7a1e4b";

export interface ShipmentFormValues {
  origin: string;
  destination: string;
  pickup_date: string;
  pickup_window: string;
  cargo_description: string;
  volume_m3: string;
  dimensions: string;
  weight_kg: string;
  contact_name: string;
  contact_email: string;
  handling_notes: string;
}

export type FieldErrors = Partial<Record<keyof ShipmentFormValues, string>>;

/** Synthetic demo defaults so the visual form is ready to review in one click. */
export const DEFAULT_SHIPMENT_FORM: ShipmentFormValues = {
  origin: "Prague",
  destination: "Rotterdam",
  pickup_date: "2026-11-24",
  pickup_window: "08:00–12:00",
  cargo_description: "Palletised furniture",
  volume_m3: "120",
  dimensions: "13.6 × 2.4 × 2.6 m",
  weight_kg: "18000",
  contact_name: "Demo Shipper",
  contact_email: "shipper@example.test",
  handling_notes: "Call on arrival.",
};

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

export function validateShipment(values: ShipmentFormValues): FieldErrors {
  const errors: FieldErrors = {};

  if (!values.origin.trim()) {
    errors.origin = "Enter the origin city.";
  }
  if (!values.destination.trim()) {
    errors.destination = "Enter the destination city.";
  }
  if (
    values.origin.trim() &&
    values.destination.trim() &&
    values.origin.trim().toLowerCase() === values.destination.trim().toLowerCase()
  ) {
    errors.destination = "Origin and destination must be different cities.";
  }

  if (!values.pickup_date) {
    errors.pickup_date = "Choose a pickup date.";
  } else if (
    !DATE_PATTERN.test(values.pickup_date) ||
    Number.isNaN(Date.parse(values.pickup_date))
  ) {
    errors.pickup_date = "Use a valid date.";
  } else if (values.pickup_date < DEMO_DATE) {
    errors.pickup_date = `Pickup cannot be earlier than the demo date (${DEMO_DATE}).`;
  }

  if (!values.cargo_description.trim()) {
    errors.cargo_description = "Describe the cargo.";
  }

  if (!values.volume_m3.trim()) {
    errors.volume_m3 = "Enter the volume in m³.";
  } else {
    const volume = Number(values.volume_m3);
    if (!Number.isFinite(volume) || volume <= 0) {
      errors.volume_m3 = "Volume must be a number greater than 0.";
    } else if (volume > 200) {
      errors.volume_m3 = "One shipment is limited to 200 m³.";
    }
  }

  if (values.weight_kg.trim()) {
    const weight = Number(values.weight_kg);
    if (!Number.isFinite(weight) || weight <= 0) {
      errors.weight_kg = "Weight must be a number greater than 0.";
    }
  }

  if (!values.contact_name.trim()) {
    errors.contact_name = "Enter a contact name.";
  }

  if (!values.contact_email.trim()) {
    errors.contact_email = "Enter a contact email.";
  } else if (!EMAIL_PATTERN.test(values.contact_email.trim())) {
    errors.contact_email = "Enter a valid email address.";
  }

  return errors;
}

export function toShipmentPayload(
  values: ShipmentFormValues,
): ShipmentCreatePayload {
  return {
    origin: values.origin.trim(),
    destination: values.destination.trim(),
    pickup_date: values.pickup_date,
    pickup_window: values.pickup_window.trim() || undefined,
    cargo_description: values.cargo_description.trim(),
    volume_m3: Number(values.volume_m3),
    dimensions: values.dimensions.trim() || undefined,
    weight_kg: values.weight_kg.trim() ? Number(values.weight_kg) : undefined,
    contact_name: values.contact_name.trim(),
    contact_email: values.contact_email.trim(),
    handling_notes: values.handling_notes.trim() || undefined,
  };
}

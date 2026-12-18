import { describe, expect, it } from "vitest";
import {
  DEFAULT_SHIPMENT_FORM,
  DEMO_DATE,
  toShipmentPayload,
  validateShipment,
  type ShipmentFormValues,
} from "../validation";

const validValues: ShipmentFormValues = { ...DEFAULT_SHIPMENT_FORM };

describe("validateShipment", () => {
  it("accepts a complete request", () => {
    expect(validateShipment(validValues)).toEqual({});
  });

  it("ships with valid defaults for every field", () => {
    expect(Object.values(DEFAULT_SHIPMENT_FORM).every((v) => v !== "")).toBe(true);
    expect(validateShipment(DEFAULT_SHIPMENT_FORM)).toEqual({});
  });

  it("requires origin and destination", () => {
    const errors = validateShipment({
      ...validValues,
      origin: " ",
      destination: "",
    });
    expect(errors.origin).toMatch(/origin/i);
    expect(errors.destination).toMatch(/destination/i);
  });

  it("rejects an identical origin and destination", () => {
    const errors = validateShipment({
      ...validValues,
      destination: " prague ",
    });
    expect(errors.destination).toMatch(/different/i);
  });

  it("rejects a pickup before the fixed demo date", () => {
    const errors = validateShipment({
      ...validValues,
      pickup_date: "2026-11-19",
    });
    expect(errors.pickup_date).toContain(DEMO_DATE);
  });

  it("accepts a pickup on the demo date", () => {
    const errors = validateShipment({
      ...validValues,
      pickup_date: DEMO_DATE,
    });
    expect(errors.pickup_date).toBeUndefined();
  });

  it("rejects a non-positive volume", () => {
    expect(
      validateShipment({ ...validValues, volume_m3: "0" }).volume_m3,
    ).toMatch(/greater than 0/);
    expect(
      validateShipment({ ...validValues, volume_m3: "abc" }).volume_m3,
    ).toMatch(/greater than 0/);
  });

  it("rejects an invalid email and accepts a valid one", () => {
    expect(
      validateShipment({ ...validValues, contact_email: "not-an-email" })
        .contact_email,
    ).toMatch(/valid email/);
    expect(
      validateShipment({ ...validValues, contact_email: "ops@example.test" })
        .contact_email,
    ).toBeUndefined();
  });

  it("ignores an empty optional weight", () => {
    expect(
      validateShipment({ ...validValues, weight_kg: "" }).weight_kg,
    ).toBeUndefined();
  });

  it("rejects a non-positive optional weight when provided", () => {
    expect(
      validateShipment({ ...validValues, weight_kg: "-5" }).weight_kg,
    ).toMatch(/greater than 0/);
  });
});

describe("toShipmentPayload", () => {
  it("trims strings and converts numbers", () => {
    const payload = toShipmentPayload({
      ...validValues,
      origin: "  Prague ",
      destination: " Rotterdam  ",
      volume_m3: "120.5",
      weight_kg: " 18000 ",
    });
    expect(payload.origin).toBe("Prague");
    expect(payload.destination).toBe("Rotterdam");
    expect(payload.volume_m3).toBe(120.5);
    expect(payload.weight_kg).toBe(18000);
  });

  it("omits empty optional fields", () => {
    const payload = toShipmentPayload({
      ...validValues,
      pickup_window: "",
      dimensions: "",
      weight_kg: "",
      handling_notes: "",
    });
    expect(payload.pickup_window).toBeUndefined();
    expect(payload.dimensions).toBeUndefined();
    expect(payload.weight_kg).toBeUndefined();
    expect(payload.handling_notes).toBeUndefined();
  });
});

import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, createShipment } from "../api";
import {
  DEFAULT_SHIPMENT_FORM,
  DEMO_DATE,
  toShipmentPayload,
  validateShipment,
  type FieldErrors,
  type ShipmentFormValues,
} from "../validation";

const FIELD_NAMES = Object.keys(DEFAULT_SHIPMENT_FORM) as (keyof ShipmentFormValues)[];

function isFieldName(value: string): value is keyof ShipmentFormValues {
  return (FIELD_NAMES as string[]).includes(value);
}

interface ServerFieldError {
  loc?: unknown;
  msg?: string;
}

function mapServerError(error: ApiError): {
  banner: string;
  fields: FieldErrors;
} {
  const fields: FieldErrors = {};
  let banner = error.message;

  if (Array.isArray(error.details)) {
    for (const raw of error.details as ServerFieldError[]) {
      const loc = Array.isArray(raw.loc) ? raw.loc : [];
      const field = [...loc]
        .reverse()
        .find((part): part is keyof ShipmentFormValues => {
          return typeof part === "string" && isFieldName(part);
        });
      if (field) {
        fields[field] = raw.msg ?? "Invalid value.";
      }
    }
  }

  if (Object.keys(fields).length > 0) {
    banner = "The service rejected some fields. Review the highlighted inputs.";
  }

  return { banner, fields };
}

interface TextFieldProps {
  id: keyof ShipmentFormValues;
  label: string;
  value: string;
  onChange: (value: string) => void;
  error?: string;
  hint?: string;
  required?: boolean;
  type?: "text" | "email" | "date" | "number";
  placeholder?: string;
  min?: string;
  max?: string;
  inputMode?: "text" | "decimal" | "email" | "numeric";
  autoComplete?: string;
  multiline?: boolean;
  rows?: number;
}

function TextField({
  id,
  label,
  value,
  onChange,
  error,
  hint,
  required,
  type = "text",
  placeholder,
  min,
  max,
  inputMode,
  autoComplete,
  multiline,
  rows = 3,
}: TextFieldProps) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;

  const common = {
    id,
    name: id,
    value,
    placeholder,
    "aria-invalid": error ? true : undefined,
    "aria-describedby": describedBy,
    "aria-required": required ? true : undefined,
  };

  const control: ReactNode = multiline ? (
    <textarea
      {...common}
      rows={rows}
      onChange={(event) => onChange(event.target.value)}
    />
  ) : (
    <input
      {...common}
      type={type}
      min={min}
      max={max}
      inputMode={inputMode}
      autoComplete={autoComplete}
      onChange={(event) => onChange(event.target.value)}
    />
  );

  return (
    <div className={`field ${error ? "field--invalid" : ""}`}>
      <label htmlFor={id}>
        {label}
        {required ? (
          <span className="required" aria-hidden="true">
            {" "}
            *
          </span>
        ) : null}
      </label>
      {control}
      {hint ? (
        <p id={hintId} className="hint">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="error-text" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export default function NewShipmentPage() {
  const navigate = useNavigate();
  const formRef = useRef<HTMLFormElement>(null);
  const [values, setValues] = useState<ShipmentFormValues>(DEFAULT_SHIPMENT_FORM);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  function update(field: keyof ShipmentFormValues, value: string) {
    setValues((current) => ({ ...current, [field]: value }));
    setErrors((current) => {
      if (!current[field]) {
        return current;
      }
      const next = { ...current };
      delete next[field];
      return next;
    });
  }

  function startReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextErrors = validateShipment(values);
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      setBanner("Check the highlighted fields before continuing.");
      const first = Object.keys(nextErrors)[0];
      window.setTimeout(() => {
        const element = document.getElementById(first);
        element?.focus();
        element?.scrollIntoView({ block: "center", behavior: "smooth" });
      }, 0);
      return;
    }
    setErrors({});
    setBanner(null);
    setReviewing(true);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function confirmRequest() {
    setSubmitting(true);
    setBanner(null);
    try {
      const created = await createShipment(toShipmentPayload(values));
      navigate(`/confirmation/${created.public_token}`, {
        state: { reference: created.reference },
      });
    } catch (error) {
      const mapped =
        error instanceof ApiError
          ? mapServerError(error)
          : {
              banner:
                "Something went wrong while sending the request. Please try again.",
              fields: {},
            };
      setErrors(mapped.fields);
      setBanner(mapped.banner);
      setReviewing(false);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } finally {
      setSubmitting(false);
    }
  }

  if (reviewing) {
    return (
      <section className="section">
        <div className="shell narrow">
          <p className="eyebrow">Step 2 of 2</p>
          <h1>Review your request</h1>
          <p className="lede">
            Check the details below. Nothing is sent until you confirm.
          </p>
          <div className="card review">
            <div className="review-route">
              <strong>{values.origin}</strong>
              <span aria-hidden="true">→</span>
              <strong>{values.destination}</strong>
            </div>
            <dl className="detail-grid">
              <div>
                <dt>Pickup date</dt>
                <dd>{values.pickup_date}</dd>
              </div>
              <div>
                <dt>Pickup window</dt>
                <dd>{values.pickup_window || "Not specified"}</dd>
              </div>
              <div>
                <dt>Volume</dt>
                <dd>{values.volume_m3} m³</dd>
              </div>
              <div>
                <dt>Cargo</dt>
                <dd>{values.cargo_description}</dd>
              </div>
              <div>
                <dt>Dimensions</dt>
                <dd>{values.dimensions || "Not specified"}</dd>
              </div>
              <div>
                <dt>Weight</dt>
                <dd>
                  {values.weight_kg ? `${values.weight_kg} kg` : "Not specified"}
                </dd>
              </div>
              <div>
                <dt>Contact</dt>
                <dd>
                  {values.contact_name} · {values.contact_email}
                </dd>
              </div>
              <div>
                <dt>Handling notes</dt>
                <dd>{values.handling_notes || "None"}</dd>
              </div>
            </dl>
            {banner ? (
              <p className="alert alert--error" role="alert">
                {banner}
              </p>
            ) : null}
            <div className="form-actions">
              <button
                className="button button--primary"
                type="button"
                onClick={confirmRequest}
                disabled={submitting}
              >
                {submitting ? "Sending request…" : "Confirm request"}
              </button>
              <button
                className="button button--ghost"
                type="button"
                onClick={() => setReviewing(false)}
                disabled={submitting}
              >
                Edit details
              </button>
            </div>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="section">
      <div className="shell narrow">
        <p className="eyebrow">Step 1 of 2</p>
        <h1>Request a shipment</h1>
        <p className="lede">
          Tell us what needs to move. We match one full truck to your load and
          return a public reference for tracking.
        </p>

        {banner ? (
          <p className="alert alert--error" role="alert">
            {banner}
          </p>
        ) : null}

        <form className="form card" onSubmit={startReview} noValidate ref={formRef}>
          <fieldset>
            <legend>Route</legend>
            <div className="field-row">
              <TextField
                id="origin"
                label="Origin city"
                value={values.origin}
                onChange={(value) => update("origin", value)}
                error={errors.origin}
                placeholder="Prague"
                required
                autoComplete="off"
              />
              <TextField
                id="destination"
                label="Destination city"
                value={values.destination}
                onChange={(value) => update("destination", value)}
                error={errors.destination}
                placeholder="Rotterdam"
                required
                autoComplete="off"
              />
            </div>
            <div className="field-row">
              <TextField
                id="pickup_date"
                label="Pickup date"
                type="date"
                min={DEMO_DATE}
                value={values.pickup_date}
                onChange={(value) => update("pickup_date", value)}
                error={errors.pickup_date}
                hint={`Demo date is ${DEMO_DATE}. Earlier dates are rejected.`}
                required
              />
              <TextField
                id="pickup_window"
                label="Pickup window"
                value={values.pickup_window}
                onChange={(value) => update("pickup_window", value)}
                hint="Optional, for example 08:00–12:00."
                placeholder="08:00–12:00"
              />
            </div>
          </fieldset>

          <fieldset>
            <legend>Cargo</legend>
            <TextField
              id="cargo_description"
              label="Cargo description"
              value={values.cargo_description}
              onChange={(value) => update("cargo_description", value)}
              error={errors.cargo_description}
              placeholder="Palletised furniture"
              required
            />
            <div className="field-row">
              <TextField
                id="volume_m3"
                label="Volume (m³)"
                type="number"
                inputMode="decimal"
                min="0"
                value={values.volume_m3}
                onChange={(value) => update("volume_m3", value)}
                error={errors.volume_m3}
                hint="One shipment uses one truck — maximum 200 m³."
                placeholder="120"
                required
              />
              <TextField
                id="weight_kg"
                label="Weight (kg)"
                type="number"
                inputMode="decimal"
                min="0"
                value={values.weight_kg}
                onChange={(value) => update("weight_kg", value)}
                error={errors.weight_kg}
                hint="Optional."
                placeholder="18000"
              />
            </div>
            <TextField
              id="dimensions"
              label="Dimensions"
              value={values.dimensions}
              onChange={(value) => update("dimensions", value)}
              hint="Optional, for example 13.6 × 2.4 × 2.6 m."
              placeholder="13.6 × 2.4 × 2.6 m"
            />
            <TextField
              id="handling_notes"
              label="Handling notes"
              value={values.handling_notes}
              onChange={(value) => update("handling_notes", value)}
              hint="Optional. No special equipment is guaranteed."
              multiline
            />
          </fieldset>

          <fieldset>
            <legend>Contact</legend>
            <div className="field-row">
              <TextField
                id="contact_name"
                label="Contact name"
                value={values.contact_name}
                onChange={(value) => update("contact_name", value)}
                error={errors.contact_name}
                autoComplete="name"
                required
              />
              <TextField
                id="contact_email"
                label="Contact email"
                type="email"
                inputMode="email"
                value={values.contact_email}
                onChange={(value) => update("contact_email", value)}
                error={errors.contact_email}
                autoComplete="email"
                placeholder="name@example.test"
                required
              />
            </div>
            <p className="hint">
              Contact details are used only for this request and are never shown
              on the public tracking page.
            </p>
          </fieldset>

          <div className="form-actions">
            <button className="button button--primary" type="submit">
              Review request
            </button>
            <p className="form-actions-note">You can review before sending.</p>
          </div>
        </form>
      </div>
    </section>
  );
}

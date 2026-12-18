import { formatDate } from "../format";
import {
  STATUS_LABELS,
  type PublicTracking,
  type ShipmentStatus,
} from "../types";

const STEPS: { status: ShipmentStatus; label: string }[] = [
  { status: "REQUESTED", label: "Requested" },
  { status: "MATCHED", label: "Matched" },
  { status: "ASSIGNED", label: "Assigned" },
  { status: "IN_TRANSIT", label: "In transit" },
  { status: "DELIVERED", label: "Delivered" },
];

export function StatusBadge({ status }: { status: ShipmentStatus }) {
  return (
    <span className={`badge badge--${status.toLowerCase()}`}>
      {STATUS_LABELS[status]}
    </span>
  );
}

export function StatusTimeline({ status }: { status: ShipmentStatus }) {
  if (status === "CANCELLED") {
    return (
      <p className="cancelled-note" role="status">
        This shipment was cancelled. Contact MyParcel if you need a new booking.
      </p>
    );
  }

  const currentIndex = STEPS.findIndex((step) => step.status === status);

  return (
    <ol className="timeline" aria-label="Shipment progress">
      {STEPS.map((step, index) => {
        const state =
          index < currentIndex
            ? "complete"
            : index === currentIndex
              ? "current"
              : "upcoming";
        return (
          <li
            key={step.status}
            className={`timeline-step timeline-step--${state}`}
            aria-current={state === "current" ? "step" : undefined}
          >
            <span className="timeline-dot" aria-hidden="true" />
            <span className="timeline-label">{step.label}</span>
          </li>
        );
      })}
    </ol>
  );
}

export function TrackingSummary({ tracking }: { tracking: PublicTracking }) {
  return (
    <div className="tracking-summary">
      <div className="tracking-route">
        <div>
          <span className="field-caption">From</span>
          <strong>{tracking.origin}</strong>
        </div>
        <span className="route-arrow" aria-hidden="true">
          →
        </span>
        <div>
          <span className="field-caption">To</span>
          <strong>{tracking.destination}</strong>
        </div>
      </div>
      <dl className="detail-grid">
        <div>
          <dt>Reference</dt>
          <dd>{tracking.reference}</dd>
        </div>
        <div>
          <dt>Pickup date</dt>
          <dd>{formatDate(tracking.pickup_date)}</dd>
        </div>
        <div>
          <dt>Pickup window</dt>
          <dd>{tracking.pickup_window ?? "Not specified"}</dd>
        </div>
        <div>
          <dt>Volume</dt>
          <dd>{tracking.volume_m3} m³</dd>
        </div>
      </dl>
    </div>
  );
}


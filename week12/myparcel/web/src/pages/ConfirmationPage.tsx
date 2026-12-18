import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, getTracking } from "../api";
import { StatusBadge } from "../components/Tracking";
import { formatDate } from "../format";
import type { PublicTracking } from "../types";

export default function ConfirmationPage() {
  const { token = "" } = useParams();
  const [tracking, setTracking] = useState<PublicTracking | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let active = true;
    getTracking(token)
      .then((result) => {
        if (active) {
          setTracking(result);
        }
      })
      .catch((caught: unknown) => {
        if (!active) {
          return;
        }
        const message =
          caught instanceof ApiError
            ? caught.message
            : "Could not load the shipment details.";
        setError(message);
      });
    return () => {
      active = false;
    };
  }, [token]);

  const trackingPath = `/track/${token}`;
  const trackingUrl =
    typeof window === "undefined"
      ? trackingPath
      : `${window.location.origin}${trackingPath}`;

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(trackingUrl);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <section className="section">
      <div className="shell narrow">
        <div className="success-mark" aria-hidden="true">
          ✓
        </div>
        <p className="eyebrow">Request received</p>
        <h1>Your shipment is in the system</h1>
        <p className="lede">
          Keep the reference and tracking link. The next step is matching your
          request to a carrier with spare capacity.
        </p>

        <div className="card confirmation">
          {error ? (
            <p className="alert alert--error" role="alert">
              {error} The request may still have been created — check with the
              MyParcel team if this persists.
            </p>
          ) : null}

          <dl className="detail-grid">
            <div>
              <dt>Reference</dt>
              <dd className="reference-value">
                {tracking?.reference ?? "Loading…"}
              </dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>{tracking ? <StatusBadge status={tracking.status} /> : "—"}</dd>
            </div>
            <div>
              <dt>Route</dt>
              <dd>
                {tracking
                  ? `${tracking.origin} → ${tracking.destination}`
                  : "—"}
              </dd>
            </div>
            <div>
              <dt>Pickup date</dt>
              <dd>{tracking ? formatDate(tracking.pickup_date) : "—"}</dd>
            </div>
            <div>
              <dt>Volume</dt>
              <dd>{tracking ? `${tracking.volume_m3} m³` : "—"}</dd>
            </div>
          </dl>

          <div className="tracking-link-block">
            <label htmlFor="tracking-url">Public tracking link</label>
            <div className="copy-row">
              <input id="tracking-url" readOnly value={trackingUrl} />
              <button
                className="button button--ghost"
                type="button"
                onClick={copyLink}
              >
                {copied ? "Copied" : "Copy link"}
              </button>
            </div>
            <p className="hint">
              This link can be shared. It shows the route and status only — never
              contact details or pricing.
            </p>
          </div>

          <div className="form-actions">
            <Link className="button button--primary" to={trackingPath}>
              Track this shipment
            </Link>
            <Link className="button button--ghost" to="/request">
              Request another
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}

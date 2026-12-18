import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, getTracking } from "../api";
import {
  StatusBadge,
  StatusTimeline,
  TrackingSummary,
} from "../components/Tracking";
import type { PublicTracking } from "../types";

type LoadState =
  | { kind: "loading" }
  | { kind: "ready"; tracking: PublicTracking }
  | { kind: "not-found" }
  | { kind: "error"; message: string };

export default function TrackingPage() {
  const { token = "" } = useParams();
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  useEffect(() => {
    let active = true;
    setState({ kind: "loading" });
    getTracking(token)
      .then((tracking) => {
        if (active) {
          setState({ kind: "ready", tracking });
        }
      })
      .catch((caught: unknown) => {
        if (!active) {
          return;
        }
        if (caught instanceof ApiError && caught.status === 404) {
          setState({ kind: "not-found" });
          return;
        }
        setState({
          kind: "error",
          message:
            caught instanceof ApiError
              ? caught.message
              : "Could not load this shipment.",
        });
      });
    return () => {
      active = false;
    };
  }, [token]);

  if (state.kind === "loading") {
    return (
      <section className="section">
        <div className="shell narrow">
          <p className="eyebrow">Public tracking</p>
          <h1>Loading shipment…</h1>
          <p className="lede" role="status">
            Fetching the latest status for this reference.
          </p>
        </div>
      </section>
    );
  }

  if (state.kind === "not-found") {
    return (
      <section className="section">
        <div className="shell narrow">
          <p className="eyebrow">Public tracking</p>
          <h1>Shipment not found</h1>
          <p className="lede">
            This tracking reference does not exist. Check that the link is
            complete and was copied exactly.
          </p>
          <div className="form-actions">
            <Link className="button button--primary" to="/track">
              Try another reference
            </Link>
            <Link className="button button--ghost" to="/">
              Back to home
            </Link>
          </div>
        </div>
      </section>
    );
  }

  if (state.kind === "error") {
    return (
      <section className="section">
        <div className="shell narrow">
          <p className="eyebrow">Public tracking</p>
          <h1>Tracking is unavailable</h1>
          <p className="alert alert--error" role="alert">
            {state.message}
          </p>
          <p className="lede">
            The MyParcel service may be offline. Try again in a moment.
          </p>
          <div className="form-actions">
            <Link className="button button--primary" to="/track">
              Try again
            </Link>
          </div>
        </div>
      </section>
    );
  }

  const { tracking } = state;

  return (
    <section className="section">
      <div className="shell narrow">
        <p className="eyebrow">Public tracking</p>
        <div className="tracking-heading">
          <h1>{tracking.reference}</h1>
          <StatusBadge status={tracking.status} />
        </div>
        <p className="lede">
          Live status for this shipment. Only non-sensitive details are shown on
          this page.
        </p>

        <div className="card">
          <StatusTimeline status={tracking.status} />
          <TrackingSummary tracking={tracking} />
        </div>

        <p className="privacy-note">
          Privacy: this public page never shows the contact name, email, handling
          notes or carrier rate. Share the reference only with people who should
          see the route and status.
        </p>
      </div>
    </section>
  );
}

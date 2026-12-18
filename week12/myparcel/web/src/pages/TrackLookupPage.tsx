import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { DEMO_TRACKING_TOKEN } from "../validation";

function normalizeToken(raw: string): string {
  const value = raw.trim();
  if (!value) {
    return "";
  }
  const marker = "/track/";
  const markerIndex = value.indexOf(marker);
  if (markerIndex >= 0) {
    return value.slice(markerIndex + marker.length).split(/[?#]/)[0];
  }
  return value;
}

export default function TrackLookupPage() {
  const navigate = useNavigate();
  const [value, setValue] = useState(DEMO_TRACKING_TOKEN);
  const [error, setError] = useState<string | null>(null);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = normalizeToken(value);
    if (!token) {
      setError("Enter the tracking reference from your confirmation.");
      return;
    }
    setError(null);
    navigate(`/track/${encodeURIComponent(token)}`);
  }

  return (
    <section className="section">
      <div className="shell narrow">
        <p className="eyebrow">Public tracking</p>
        <h1>Track your shipment</h1>
        <p className="lede">
          Enter the tracking reference from your confirmation. It starts with{" "}
          <code>tok_</code>.
        </p>
        <form className="card form" onSubmit={handleSubmit} noValidate>
          <div className={`field ${error ? "field--invalid" : ""}`}>
            <label htmlFor="tracking-token">Tracking reference</label>
            <input
              id="tracking-token"
              name="tracking-token"
              value={value}
              onChange={(event) => setValue(event.target.value)}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? "tracking-token-error" : "tracking-token-hint"}
              placeholder="tok_…"
              autoComplete="off"
              spellCheck={false}
            />
            <p id="tracking-token-hint" className="hint">
              You can also paste the full tracking link.
            </p>
            {error ? (
              <p id="tracking-token-error" className="error-text" role="alert">
                {error}
              </p>
            ) : null}
          </div>
          <button className="button button--primary" type="submit">
            Open tracking
          </button>
        </form>
      </div>
    </section>
  );
}

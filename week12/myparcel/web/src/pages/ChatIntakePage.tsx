import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ApiError, sendIntakeMessage } from "../api";
import type { IntakeDraft, ShipmentCreated } from "../types";

interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
}

const GREETING =
  "Hi! Describe the shipment you need (route, pickup date, volume in m³, cargo and contact details). I will collect the details and ask you to confirm before creating the request.";

const DEFAULT_MESSAGE =
  "I need to ship 30 m³ of machine parts from Prague to Rotterdam on 2026-11-25";

function draftRows(draft: IntakeDraft): { label: string; value: string }[] {
  const rows: { label: string; value: string }[] = [];
  if (draft.origin && draft.destination) {
    rows.push({ label: "Route", value: `${draft.origin} → ${draft.destination}` });
  }
  if (draft.pickup_date) {
    rows.push({ label: "Pickup date", value: draft.pickup_date });
  }
  if (draft.pickup_window) {
    rows.push({ label: "Pickup window", value: draft.pickup_window });
  }
  if (draft.cargo_description) {
    rows.push({ label: "Cargo", value: draft.cargo_description });
  }
  if (draft.volume_m3 !== undefined) {
    rows.push({ label: "Volume", value: `${draft.volume_m3} m³` });
  }
  if (draft.dimensions) {
    rows.push({ label: "Dimensions", value: draft.dimensions });
  }
  if (draft.weight_kg !== undefined) {
    rows.push({ label: "Weight", value: `${draft.weight_kg} kg` });
  }
  if (draft.contact_name && draft.contact_email) {
    rows.push({
      label: "Contact",
      value: `${draft.contact_name} (${draft.contact_email})`,
    });
  }
  if (draft.handling_notes) {
    rows.push({ label: "Handling notes", value: draft.handling_notes });
  }
  return rows;
}

export default function ChatIntakePage() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    { id: 0, role: "assistant", content: GREETING },
  ]);
  const [input, setInput] = useState(DEFAULT_MESSAGE);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [awaitingConfirmation, setAwaitingConfirmation] = useState(false);
  const [draft, setDraft] = useState<IntakeDraft | null>(null);
  const [created, setCreated] = useState<ShipmentCreated | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nextId = useRef(1);
  const inputRef = useRef<HTMLInputElement>(null);

  function addMessage(role: ChatMessage["role"], content: string) {
    const id = nextId.current;
    nextId.current += 1;
    setMessages((current) => [...current, { id, role, content }]);
  }

  async function send(text: string, confirm = false) {
    const clean = text.trim();
    if (!clean || sending || created) {
      return;
    }
    const outgoing = confirm ? "Yes, create the shipment." : clean;
    setError(null);
    setSending(true);
    addMessage("user", outgoing);
    setInput("");
    try {
      const response = await sendIntakeMessage({
        session_id: sessionId,
        message: outgoing,
        confirm,
      });
      setSessionId(response.session_id);
      setAwaitingConfirmation(response.awaiting_confirmation);
      setDraft(response.draft);
      if (response.created) {
        setCreated(response.created);
        setAwaitingConfirmation(false);
        setDraft(null);
      }
      addMessage("assistant", response.reply);
    } catch (caught) {
      const message =
        caught instanceof ApiError
          ? caught.message
          : "The chat service could not be reached.";
      setError(message);
    } finally {
      setSending(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void send(input);
  }

  const rows = draft ? draftRows(draft) : [];

  return (
    <section className="section chat-page">
      <div className="shell narrow">
        <p className="eyebrow">Request a shipment in chat</p>
        <h1>Describe the load, confirm, done</h1>
        <p className="lede">
          The assistant collects the shipment fields, validates them and creates the
          request only after you explicitly confirm the summary. Synthetic demo only.
        </p>

        <div className="chat-log" aria-live="polite" aria-label="Chat messages">
          {messages.map((message) => (
            <div
              key={message.id}
              className={`chat-message chat-message--${message.role}`}
            >
              {message.content}
            </div>
          ))}
        </div>

        {error ? (
          <p className="error-text" role="alert">
            {error}
          </p>
        ) : null}

        {awaitingConfirmation && draft && !created ? (
          <div className="card chat-draft" aria-label="Pending shipment summary">
            <h2>Confirm the shipment request</h2>
            <dl className="chat-draft-list">
              {rows.map((row) => (
                <div key={row.label} className="chat-draft-row">
                  <dt>{row.label}</dt>
                  <dd>{row.value}</dd>
                </div>
              ))}
            </dl>
            <div className="form-actions">
              <button
                type="button"
                className="button button--primary"
                onClick={() => void send("Yes, create the shipment.", true)}
                disabled={sending}
              >
                Confirm and create shipment
              </button>
              <button
                type="button"
                className="button button--ghost"
                onClick={() => inputRef.current?.focus()}
                disabled={sending}
              >
                Edit details
              </button>
            </div>
          </div>
        ) : null}

        {created ? (
          <div className="card chat-success" role="status">
            <h2>Shipment created</h2>
            <p>
              Reference: <strong>{created.reference}</strong> (status{" "}
              {created.status}).
            </p>
            <div className="form-actions">
              <Link
                className="button button--primary"
                to={`/confirmation/${encodeURIComponent(created.public_token)}`}
              >
                View confirmation
              </Link>
              <Link
                className="button button--ghost"
                to={`/track/${encodeURIComponent(created.public_token)}`}
              >
                Tracking page
              </Link>
            </div>
          </div>
        ) : null}

        <form className="card form chat-form" onSubmit={handleSubmit} noValidate>
          <div className="field">
            <label htmlFor="chat-input">Message</label>
            <input
              id="chat-input"
              ref={inputRef}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="I need to ship 30 m³ of machine parts from Prague to Rotterdam on 2026-11-25"
              autoComplete="off"
              disabled={Boolean(created)}
            />
            <p className="hint">
              Demo date is 20 November 2026. Nothing is created until you confirm the
              summary.
            </p>
          </div>
          <div className="form-actions">
            <button
              type="submit"
              className="button button--primary"
              disabled={sending || Boolean(created) || !input.trim()}
            >
              {sending ? "Sending…" : "Send"}
            </button>
            <Link className="button button--ghost" to="/request">
              Use the form instead
            </Link>
          </div>
        </form>
      </div>
    </section>
  );
}

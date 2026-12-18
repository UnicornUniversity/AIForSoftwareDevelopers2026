import { Link } from "react-router-dom";

const STEPS = [
  {
    title: "Describe the load",
    body: "Origin, destination, pickup date and volume in m³. One shipment, one truck.",
  },
  {
    title: "We find the capacity",
    body: "MyParcel matches your request against spare capacity offered by independent carriers.",
  },
  {
    title: "Track the reference",
    body: "You receive a public reference you can share with your customer — no personal details exposed.",
  },
];

export default function LandingPage() {
  return (
    <>
      <section className="hero">
        <div className="shell hero-inner">
          <div className="hero-copy">
            <p className="eyebrow">Fictional freight-capacity broker</p>
            <h1>Spare truck capacity, matched to your load.</h1>
            <p className="hero-lede">
              MyParcel does not own trucks. We connect shippers with independent
              carriers that already have a vehicle heading the right way.
            </p>
            <div className="hero-actions">
              <Link className="button button--primary" to="/request">
                Request a shipment
              </Link>
              <Link className="button button--ghost" to="/track">
                Track a shipment
              </Link>
            </div>
            <p className="hero-note">
              Demonstration only — synthetic shipments, carriers and prices.
            </p>
          </div>
          <div className="hero-card" aria-label="Example shipment">
            <p className="hero-card-label">Example request</p>
            <div className="route-line">
              <span>Prague</span>
              <span className="route-arrow" aria-hidden="true">
                →
              </span>
              <span>Rotterdam</span>
            </div>
            <dl className="hero-card-details">
              <div>
                <dt>Volume</dt>
                <dd>120 m³</dd>
              </div>
              <div>
                <dt>Pickup</dt>
                <dd>24 Nov 2026</dd>
              </div>
              <div>
                <dt>Status</dt>
                <dd>
                  <span className="badge badge--matched">Matched</span>
                </dd>
              </div>
            </dl>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="shell">
          <h2>How it works</h2>
          <ol className="steps">
            {STEPS.map((step, index) => (
              <li className="step" key={step.title}>
                <span className="step-number" aria-hidden="true">
                  {index + 1}
                </span>
                <h3>{step.title}</h3>
                <p>{step.body}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="section section--tinted">
        <div className="shell split">
          <div>
            <h2>Built for a teaching demo</h2>
            <p>
              Every company, contact and price in this portal is invented for a
              teaching demonstration. The demo runs on a fixed synthetic date, so
              results stay reproducible.
            </p>
          </div>
          <ul className="check-list">
            <li>One shipment uses one truck — no partial loads.</li>
            <li>Cities are matched exactly, without fuzzy geocoding.</li>
            <li>Public tracking never shows contact details or rates.</li>
            <li>No real freight is booked and no real carrier is contacted.</li>
          </ul>
        </div>
      </section>
    </>
  );
}

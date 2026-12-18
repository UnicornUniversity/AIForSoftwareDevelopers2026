import { Link } from "react-router-dom";

export default function NotFoundPage() {
  return (
    <section className="section">
      <div className="shell narrow">
        <p className="eyebrow">404</p>
        <h1>Page not found</h1>
        <p className="lede">
          The page you asked for does not exist in this demo.
        </p>
        <div className="form-actions">
          <Link className="button button--primary" to="/">
            Back to home
          </Link>
          <Link className="button button--ghost" to="/request">
            Request a shipment
          </Link>
        </div>
      </div>
    </section>
  );
}

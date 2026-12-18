import { Link, NavLink, Route, Routes } from "react-router-dom";
import ChatIntakePage from "./pages/ChatIntakePage";
import ConfirmationPage from "./pages/ConfirmationPage";
import LandingPage from "./pages/LandingPage";
import NewShipmentPage from "./pages/NewShipmentPage";
import NotFoundPage from "./pages/NotFoundPage";
import TrackingPage from "./pages/TrackingPage";
import TrackLookupPage from "./pages/TrackLookupPage";

function navClass({ isActive }: { isActive: boolean }): string {
  return isActive ? "nav-link nav-link--active" : "nav-link";
}

export default function App() {
  return (
    <div className="site">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <div className="demo-banner" role="note">
        <span className="shell">
          Synthetic demo — this portal is not a real freight service and every
          shipment, carrier and price is fictional.
        </span>
      </div>
      <header className="site-header">
        <div className="shell header-inner">
          <Link className="brand" to="/" aria-label="MyParcel home">
            <span className="brand-mark" aria-hidden="true">
              MP
            </span>
            <span className="brand-name">MyParcel</span>
          </Link>
          <nav className="site-nav" aria-label="Main">
            <NavLink to="/request" className={navClass}>
              Request a shipment
            </NavLink>
            <NavLink to="/request/chat" className={navClass}>
              Request in chat
            </NavLink>
            <NavLink to="/track" className={navClass}>
              Track
            </NavLink>
          </nav>
        </div>
      </header>

      <main id="main" className="site-main">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/request" element={<NewShipmentPage />} />
          <Route path="/request/chat" element={<ChatIntakePage />} />
          <Route path="/confirmation/:token" element={<ConfirmationPage />} />
          <Route path="/track" element={<TrackLookupPage />} />
          <Route path="/track/:token" element={<TrackingPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </main>

      <footer className="site-footer">
        <div className="shell">
          <p>
            MyParcel is a fictional freight-capacity broker built as a
            teaching demo. All shipments, carriers and prices are synthetic.
          </p>
          <p className="footer-muted">
            Demo date 20 November 2026 · No real freight is booked.
          </p>
        </div>
      </footer>
    </div>
  );
}

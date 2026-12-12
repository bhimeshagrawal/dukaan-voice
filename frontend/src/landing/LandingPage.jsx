import ProductPreview from "./ProductPreview.jsx";
import LandingIcon from "./LandingIcon.jsx";
import "./landing.css";

const sections = [
  ["features", "Features"],
  ["how-it-works", "How it works"],
  ["why-dukaanvoice", "Why DukaanVoice"],
];

const features = [
  ["mic", "Record credit & payments", "Say who bought on udhaar or who paid you. Their balance updates when the entry is saved."],
  ["receipt", "Make itemized bills", "Say the items and quantities in one go. DukaanVoice uses your saved rates to total cash or credit bills."],
  ["coins", "Check balances", "Ask how much a customer owes and hear the answer while you’re at the counter."],
  ["undo", "Review & undo", "Check your recent entries, replay saved voice commands, and undo a mistaken entry."],
];

const steps = [
  ["mic", "Speak", "Tap the microphone and speak a sale, payment, or balance question in Hindi or English."],
  ["review", "Review", "Check what DukaanVoice heard. Entries usually save right away, and you can remove a mistaken entry."],
  ["check", "Move on", "Your saved entries and itemized bills are ready to look up when you need them."],
];

const benefits = [
  ["bolt", "Keep serving customers", "Say an entry while you’re weighing, packing, or handing over an order."],
  ["shop", "Use familiar shop language", "Speak in Hindi or English the way you would across the counter."],
  ["book", "Keep a clear khata", "Find what customers owe alongside their payments and sales in one place."],
];

function BrandLink() {
  return (
    <a className="brand landing-brand" href="/" aria-label="DukaanVoice home">
      <img src="/dukaan-voice-icon.png" width="36" height="36" alt="" />
      DukaanVoice
    </a>
  );
}

function SectionLinks({ label }) {
  return (
    <nav className="landing-nav" aria-label={label}>
      {sections.map(([id, name]) => <a key={id} href={`#${id}`}>{name}</a>)}
    </nav>
  );
}

function LedgerLink({ variant = "primary", arrow = true }) {
  return (
    <a className={`landing-button landing-button--${variant}`} href="/ledger">
      Open ledger
      {arrow && <LandingIcon name="arrow" />}
    </a>
  );
}

export default function LandingPage() {
  return (
    <div className="landing">
      <a className="landing-skip" href="#landing-main">Skip to content</a>
      <header className="landing-header landing-shell">
        <BrandLink />
        <SectionLinks label="Main navigation" />
        <LedgerLink arrow={false} />
      </header>
      <main id="landing-main" className="landing-main" tabIndex={-1}>
        <section className="landing-hero landing-shell" aria-labelledby="landing-title">
          <div className="landing-hero-copy">
            <h1 id="landing-title">Your shop’s<br />khata, <em>by voice.</em></h1>
            <p className="landing-lede">
              Record udhaar, make itemized bills, and check customer balances in Hindi or English.
            </p>
            <div className="landing-actions">
              <LedgerLink />
              <a className="landing-button landing-button--text" href="#features">Explore features</a>
            </div>
          </div>
          <ProductPreview />
        </section>

        <section id="features" className="landing-section landing-features landing-shell" aria-labelledby="features-title">
          <h2 id="features-title">What you can do by voice</h2>
          <ul className="landing-feature-grid">
            {features.map(([icon, title, description]) => (
              <li key={icon}>
                <span className="landing-tile-icon"><LandingIcon name={icon} /></span>
                <div><h3>{title}</h3><p>{description}</p></div>
              </li>
            ))}
          </ul>
        </section>

        <section id="how-it-works" className="landing-section landing-workflow" aria-labelledby="workflow-title">
          <div className="landing-shell">
            <h2 id="workflow-title">How it works</h2>
            <ol className="landing-columns">
              {steps.map(([icon, title, description], index) => (
                <li key={icon}>
                  <span className="landing-step-number" aria-hidden="true">{index + 1}</span>
                  <div><h3>{title}</h3><p>{description}</p></div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="why-dukaanvoice" className="landing-section landing-benefits" aria-labelledby="benefits-title">
          <div className="landing-shell">
            <h2 id="benefits-title">Built for the shop counter</h2>
            <ul className="landing-columns">
              {benefits.map(([icon, title, description]) => (
                <li key={icon}>
                  <span className="landing-tile-icon"><LandingIcon name={icon} /></span>
                  <div><h3>{title}</h3><p>{description}</p></div>
                </li>
              ))}
            </ul>
            <LedgerLink variant="light" />
          </div>
        </section>
      </main>
      <footer className="landing-footer landing-shell">
        <BrandLink />
        <SectionLinks label="Footer navigation" />
        <LedgerLink variant="text" />
      </footer>
    </div>
  );
}

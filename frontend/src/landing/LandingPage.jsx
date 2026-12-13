import ProductPreview from "./ProductPreview.jsx";
import LandingIcon from "./LandingIcon.jsx";
import { LanguagePicker, useLanguage } from "../i18n/LanguageProvider.jsx";
import "./landing.css";

const sections = [
  ["features", "features"],
  ["how-it-works", "howItWorks"],
  ["why-dukaanvoice", "whyDukaanVoice"],
];

const features = [
  ["mic", "recordCredit"],
  ["receipt", "makeBills"],
  ["coins", "checkBalances"],
  ["undo", "reviewUndo"],
];

const steps = [["mic", "speak"], ["review", "review"], ["check", "moveOn"]];
const benefits = [["bolt", "keepServing"], ["shop", "shopLanguage"], ["book", "clearKhata"]];

function BrandLink() {
  const { t } = useLanguage();
  return (
    <a className="brand landing-brand" href="/" aria-label={t("home")}>
      <img src="/dukaan-voice-icon.png" width="36" height="36" alt="" />
      DukaanVoice
    </a>
  );
}

function SectionLinks({ label }) {
  const { t } = useLanguage();
  return (
    <nav className="landing-nav" aria-label={label}>
      {sections.map(([id, name]) => <a key={id} href={`#${id}`}>{t(name)}</a>)}
    </nav>
  );
}

function LedgerLink({ variant = "primary", arrow = true }) {
  const { t } = useLanguage();
  return (
    <a className={`landing-button landing-button--${variant}`} href="/ledger">
      {t(variant === "text" ? "openMyLedger" : "openLedger")}
      {arrow && <LandingIcon name="arrow" />}
    </a>
  );
}

export default function LandingPage() {
  const { t } = useLanguage();
  return (
    <div className="landing">
      <a className="landing-skip" href="#landing-main">{t("skip")}</a>
      <header className="landing-header landing-shell">
        <BrandLink />
        <SectionLinks label={t("mainNav")} />
        <div className="landing-header-actions"><LanguagePicker /><LedgerLink arrow={false} /></div>
      </header>
      <main id="landing-main" className="landing-main" tabIndex={-1}>
        <section className="landing-hero landing-shell" aria-labelledby="landing-title">
          <div className="landing-hero-copy">
            <h1 id="landing-title">{t("heroTitle")} <em>{t("heroEmphasis")}</em></h1>
            <p className="landing-lede">
              {t("heroDescription")}
            </p>
            <div className="landing-actions">
              <a className="landing-button landing-button--primary" href="#sample-preview">
                {t("trySample")} <LandingIcon name="arrow" />
              </a>
              <LedgerLink variant="text" arrow={false} />
            </div>
          </div>
          <ProductPreview />
        </section>

        <section id="features" className="landing-section landing-features landing-shell" aria-labelledby="features-title">
          <h2 id="features-title">{t("voiceFeatures")}</h2>
          <ul className="landing-feature-grid">
            {features.map(([icon, title]) => (
              <li key={icon}>
                <span className="landing-tile-icon"><LandingIcon name={icon} /></span>
                <div><h3>{t(title)}</h3><p>{t(`${title}Description`)}</p></div>
              </li>
            ))}
          </ul>
        </section>

        <section id="how-it-works" className="landing-section landing-workflow" aria-labelledby="workflow-title">
          <div className="landing-shell">
            <h2 id="workflow-title">{t("howItWorks")}</h2>
            <ol className="landing-columns">
              {steps.map(([icon, title], index) => (
                <li key={icon}>
                  <span className="landing-step-number" aria-hidden="true">{index + 1}</span>
                  <div><h3>{t(title)}</h3><p>{t(`${title}Description`)}</p></div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="why-dukaanvoice" className="landing-section landing-benefits" aria-labelledby="benefits-title">
          <div className="landing-shell">
            <h2 id="benefits-title">{t("shopCounter")}</h2>
            <ul className="landing-columns">
              {benefits.map(([icon, title]) => (
                <li key={icon}>
                  <span className="landing-tile-icon"><LandingIcon name={icon} /></span>
                  <div><h3>{t(title)}</h3><p>{t(`${title}Description`)}</p></div>
                </li>
              ))}
            </ul>
            <LedgerLink variant="light" />
          </div>
        </section>
      </main>
      <footer className="landing-footer landing-shell">
        <BrandLink />
        <SectionLinks label={t("footerNav")} />
        <LedgerLink variant="text" />
      </footer>
    </div>
  );
}

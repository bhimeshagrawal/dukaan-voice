import { LanguagePicker, useLanguage } from "../i18n/LanguageProvider.jsx";

export default function AppHeader({ connection }) {
  const { t } = useLanguage();
  return (
    <header className="app-bar">
      <div className="app-bar-content">
        <a className="brand" href="/" aria-label={t("home")}>
          <img className="brand-icon" src="/dukaan-voice-icon.png" alt="" width="40" height="40" />
          DukaanVoice
        </a>
        <div className="app-bar-actions">
          {connection !== "ready" && (
            <span className="connection-status" data-state={connection} role="status">{t(connection)}</span>
          )}
          <LanguagePicker />
        </div>
      </div>
    </header>
  );
}

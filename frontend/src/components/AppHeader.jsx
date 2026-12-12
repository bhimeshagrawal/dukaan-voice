import { useState } from "react";
import { requestAccount } from "../features/auth/accountApi.js";
import { LanguagePicker, useLanguage } from "../i18n/LanguageProvider.jsx";

export default function AppHeader({ connection = "ready", accountId, showLanguage = true }) {
  const { t, savingLanguage } = useLanguage();
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState("");

  async function signOut() {
    setSigningOut(true);
    setError("");
    try {
      await requestAccount("signout", {}, accountId);
    } catch (failure) {
      if (failure.messageKey !== "signInRequired") {
        setError("signOutFailed");
        setSigningOut(false);
        return;
      }
    }
    window.location.reload();
  }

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
          {showLanguage && <LanguagePicker disabled={signingOut} />}
          {accountId && <button className="account-switch" type="button" onClick={signOut}
            disabled={signingOut || savingLanguage}>{t(signingOut ? "signingOut" : "signOut")}</button>}
          {error && <small className="account-error" role="alert">{t(error)}</small>}
        </div>
      </div>
    </header>
  );
}

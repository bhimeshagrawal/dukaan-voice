import { useEffect, useRef, useState } from "react";
import { requestAccount } from "../features/auth/accountApi.js";
import { LanguagePicker, useLanguage } from "../i18n/LanguageProvider.jsx";

export default function AppHeader({ connection = "ready", accountId, showLanguage = true, navigation }) {
  const { t, savingLanguage } = useLanguage();
  const profile = useRef(null);
  const profileButton = useRef(null);
  const [profileOpen, setProfileOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!profileOpen) return;
    function dismiss(event) {
      if (!profile.current?.contains(event.target)) setProfileOpen(false);
    }
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [profileOpen]);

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
    <header className={navigation ? "app-bar app-bar--workspace" : "app-bar"}>
      <div className={`app-bar-content${navigation ? " app-bar-content--workspace" : ""}`}>
        <a className="brand" href="/" aria-label={t("home")}>
          <img className="brand-icon" src="/dukaan-voice-icon.png" alt="" width="40" height="40" />
          DukaanVoice
        </a>
        {navigation}
        <div className="app-bar-actions">
          {connection !== "ready" && (
            <span className="connection-status" data-state={connection} role="status">{t(connection)}</span>
          )}
          {showLanguage && <LanguagePicker disabled={signingOut} />}
          {accountId && (
            <div className="profile" ref={profile}
              onBlur={(event) => {
                if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setProfileOpen(false);
              }}
              onKeyDown={(event) => {
                if (event.key !== "Escape" || !profileOpen) return;
                setProfileOpen(false);
                profileButton.current.focus();
              }}>
              <button className="profile-toggle" type="button" ref={profileButton} aria-label={t("profile")}
                aria-expanded={profileOpen} aria-controls="profile-actions" onClick={() => setProfileOpen((open) => !open)}>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                  <circle cx="12" cy="8" r="3.25" />
                  <path d="M5 20v-1a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v1" />
                </svg>
              </button>
              <div id="profile-actions" className="profile-actions" hidden={!profileOpen}>
                <button type="button" onClick={signOut} disabled={signingOut || savingLanguage}>
                  {t(signingOut ? "signingOut" : "signOut")}
                </button>
                {error && <small className="account-error" role="alert">{t(error)}</small>}
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}

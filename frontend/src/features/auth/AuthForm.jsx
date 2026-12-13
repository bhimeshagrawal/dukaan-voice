import { useState } from "react";
import AppHeader from "../../components/AppHeader.jsx";
import { LanguagePicker, useLanguage } from "../../i18n/LanguageProvider.jsx";
import { legacyLedgerId, requestAccount } from "./accountApi.js";

export default function AuthForm({ onAuthenticated }) {
  const { language, t } = useLanguage();
  const [signup, setSignup] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const heading = signup ? "signUp" : "signIn";

  async function submit(event) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const payload = { username: fields.get("username"), password: fields.get("password") };
    if (signup) Object.assign(payload, { language, legacyId: legacyLedgerId() });
    setPending(true);
    setError("");
    try {
      onAuthenticated(await requestAccount(signup ? "signup" : "signin", payload));
    } catch (failure) {
      setError(failure.messageKey);
      setPending(false);
    }
  }

  return (
    <>
      <AppHeader showLanguage={false} />
      <main className="account-layout">
        <section className="account-card" aria-labelledby="account-title">
          <h1 id="account-title">{t(heading)}</h1>
          <form onSubmit={submit}>
            <label htmlFor="username">{t("username")}</label>
            <input id="username" name="username" dir="ltr" autoComplete="username" autoCapitalize="none"
              spellCheck={false} required readOnly={pending} aria-describedby={signup ? "username-hint" : undefined} />
            {signup && <small id="username-hint">{t("invalidUsername")}</small>}
            <label htmlFor="password">{t("password")}</label>
            <input key={heading} id="password" name="password" type="password"
              autoComplete={signup ? "new-password" : "current-password"} required readOnly={pending}
              aria-describedby={signup ? "password-hint" : undefined} />
            {signup && <small id="password-hint">{t("invalidPassword")}</small>}
            <label htmlFor="account-language">{t("language")}</label>
            <LanguagePicker id="account-language" disabled={pending} />
            {error && <p className="account-error" role="alert">{t(error)}</p>}
            <button className="account-submit" type="submit" disabled={pending}>
              {t(pending ? (signup ? "signingUp" : "signingIn") : heading)}
            </button>
          </form>
          <button className="account-switch" type="button" disabled={pending} onClick={() => {
            setError("");
            setSignup(!signup);
          }}>{t(signup ? "alreadyHaveAccount" : "needAccount")}</button>
        </section>
      </main>
    </>
  );
}

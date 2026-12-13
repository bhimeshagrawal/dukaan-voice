import { createContext, useContext, useEffect, useState } from "react";
import { requestAccount } from "../features/auth/accountApi.js";
import { getPreferredLanguage, languages, savePreferredLanguage, translate } from "./messages.js";

const LanguageContext = createContext(null);

export function useLanguage() {
  return useContext(LanguageContext);
}

export function LanguageProvider({ ledger = false, account, onAccountChange, onGuestLanguageChange, children }) {
  const [guestLanguage, setGuestLanguage] = useState(getPreferredLanguage);
  const [savingLanguage, setSavingLanguage] = useState(false);
  const [languageError, setLanguageError] = useState("");
  const language = account?.language ?? guestLanguage;
  const inWorkspace = ledger && Boolean(account);
  const t = (key, values) => translate(language, key, values);

  useEffect(() => {
    const settings = languages[language];
    document.documentElement.lang = settings?.locale ?? language;
    document.documentElement.dir = settings?.dir ?? "ltr";
    if (inWorkspace) return;
    const title = translate(language, ledger ? "ledgerTitle" : "homeTitle");
    document.title = ledger ? `${title} | DukaanVoice` : `DukaanVoice | ${title}`;
  }, [language, ledger, inWorkspace]);

  async function selectLanguage(code) {
    setLanguageError("");
    if (!account) {
      onGuestLanguageChange?.();
      setGuestLanguage(code);
      savePreferredLanguage(code);
      return;
    }
    setSavingLanguage(true);
    try {
      onAccountChange(await requestAccount("language", { language: code }, account.id));
    } catch (error) {
      if (error.messageKey === "signInRequired") window.location.reload();
      else setLanguageError("languageSaveFailed");
    } finally {
      setSavingLanguage(false);
    }
  }

  return <LanguageContext value={{ language, t, selectLanguage, savingLanguage, languageError }}>
    {children}
  </LanguageContext>;
}

export function LanguagePicker({ id, disabled = false }) {
  const { language, t, selectLanguage, savingLanguage, languageError } = useLanguage();
  return (
    <>
      <select id={id} className="language-picker" aria-label={t("language")} value={language}
        disabled={disabled || savingLanguage} onChange={(event) => void selectLanguage(event.target.value)}>
        {Object.entries(languages).map(([code, { name, locale, dir }]) =>
          <option key={code} value={code} lang={locale} dir={dir}>{name}</option>)}
      </select>
      {languageError && <small className="account-error" role="alert">{t(languageError)}</small>}
    </>
  );
}

export function VoiceExample() {
  const { t } = useLanguage();
  return <span>“{t("example")}”</span>;
}

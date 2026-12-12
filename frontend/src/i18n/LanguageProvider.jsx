import { createContext, useContext, useEffect, useState } from "react";
import { getPreferredLanguage, languages, savePreferredLanguage, translate } from "./messages.js";

const LanguageContext = createContext(null);

export function useLanguage() {
  return useContext(LanguageContext);
}

export function LanguageProvider({ ledger = false, children }) {
  const [language, setLanguage] = useState(getPreferredLanguage);
  const t = (key, values) => translate(language, key, values);

  useEffect(() => {
    document.documentElement.lang = language;
    const title = translate(language, ledger ? "ledgerTitle" : "homeTitle");
    document.title = ledger ? `${title} | DukaanVoice` : `DukaanVoice | ${title}`;
  }, [language, ledger]);

  function selectLanguage(code) {
    setLanguage(code);
    savePreferredLanguage(code);
  }

  return <LanguageContext value={{ language, t, selectLanguage }}>{children}</LanguageContext>;
}

export function LanguagePicker() {
  const { language, t, selectLanguage } = useLanguage();
  return (
    <select className="language-picker" aria-label={t("language")} value={language}
      onChange={(event) => selectLanguage(event.target.value)}>
      {Object.entries(languages).map(([code, name]) => <option key={code} value={code} lang={code}>{name}</option>)}
    </select>
  );
}

export function VoiceExample() {
  const { language, t } = useLanguage();
  return <span lang={language === "hi" ? "hi" : "en"}>“{t("example")}”</span>;
}

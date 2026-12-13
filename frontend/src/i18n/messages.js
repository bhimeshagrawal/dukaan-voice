import as from "./as.json";
import bn from "./bn.json";
import en from "./en.json";
import gu from "./gu.json";
import hi from "./hi.json";
import kn from "./kn.json";
import mai from "./mai.json";
import ml from "./ml.json";
import mr from "./mr.json";
import ne from "./ne.json";
import or from "./or.json";
import pa from "./pa.json";
import sa from "./sa.json";
import sd from "./sd.json";
import ta from "./ta.json";
import te from "./te.json";
import languages from "./languages.json";

export { languages };
const catalogs = { en, hi, as, bn, gu, kn, mai, ml, mr, ne, or, pa, sa, sd, ta, te };
const storageKey = "dukaan-ui-language";

export function getPreferredLanguage() {
  try {
    const saved = localStorage.getItem(storageKey);
    if (Object.hasOwn(languages, saved)) return saved;
  } catch { /* The browser may restrict access to storage. */ }
  const preferences = navigator.languages?.length ? navigator.languages : [navigator.language];
  return preferences
    .map((tag) => tag?.toLowerCase().split("-")[0])
    .find((code) => Object.hasOwn(languages, code)) ?? "en";
}

export function savePreferredLanguage(language) {
  try {
    localStorage.setItem(storageKey, language);
  } catch { /* The choice still applies to the current page. */ }
}

export function translate(language, key, values) {
  const catalog = Object.hasOwn(catalogs, language) ? catalogs[language] : en;
  const template = Object.hasOwn(catalog, key) ? catalog[key] : Object.hasOwn(en, key) ? en[key] : key;
  return template?.replace(/\{(\w+)\}/g, (placeholder, name) => values?.[name] ?? placeholder);
}

export function uiError(key) {
  return Object.assign(new Error(translate("en", key)), { messageKey: key });
}

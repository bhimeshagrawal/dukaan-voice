import { localizedCustomerName, localizedItemName } from "../../i18n/ledgerNames.js";
import languages from "../../i18n/languages.json";

const formatters = new Map();

function getFormatters(language) {
  if (!formatters.has(language)) {
    const { locale, script } = languages[language] ?? languages.en;
    const locales = script === "DEVANAGARI" ? [locale, "hi-IN", "en-IN"] : [locale, "en-IN"];
    formatters.set(language, {
      time: new Intl.DateTimeFormat(locales, { dateStyle: "long", timeStyle: "short", hourCycle: "h23" }),
      currency: new Intl.NumberFormat(locales, { style: "currency", currency: "INR", trailingZeroDisplay: "stripIfInteger" }),
      number: new Intl.NumberFormat(locales, { maximumFractionDigits: 3 }),
      plural: new Intl.PluralRules(locales),
    });
  }
  return formatters.get(language);
}

export function money(language, paise) {
  return getFormatters(language).currency.format(paise / 100);
}

export function formatNumber(language, value) {
  return getFormatters(language).number.format(value);
}

// Positive = customer owes the shop, negative = customer paid in advance, zero = settled.
export function balanceText(t, language, paise) {
  if (paise === 0) return t("settled");
  return t(paise > 0 ? "due" : "advance", { amount: money(language, Math.abs(paise)) });
}

export function rateText(t, language, paise, unit) {
  return `${money(language, paise)}/${t(unit)}`;
}

export function lineDetail(t, language, line) {
  const quantity = line.quantity == null ? "" : `${formatNumber(language, line.quantity)} ${t(line.unit)}`;
  const rate = line.unitPaise == null ? "" : rateText(t, language, line.unitPaise, line.priceUnit);
  return [quantity, rate].filter(Boolean).join(" × ");
}

export function lineName(t, language, name) {
  return name === "Round-off" ? t("roundOff") : localizedItemName(language, name);
}

export function customerName(t, language, name) {
  return name === "Walk-in" ? t("walkIn") : localizedCustomerName(language, name);
}

export function kindLabel(t, kind) {
  return t(["credit", "payment", "cash_sale"].includes(kind) ? kind : "entry");
}

export function formatEntryTime(language, timestamp) {
  return getFormatters(language).time.format(new Date(timestamp));
}

export function billMessage(t, language, entry, namedCustomer) {
  const items = (entry.items ?? []).map((line) => {
    const description = [lineName(t, language, line.name), lineDetail(t, language, line)].filter(Boolean).join(" · ");
    return `• ${description}: ${money(language, line.paise)}`;
  });
  return [
    t("whatsAppBillTitle"),
    ...(namedCustomer ? [t("whatsAppBillCustomer", { customer: customerName(t, language, entry.customer) })] : []),
    `${formatEntryTime(language, entry.created_at)} · ${kindLabel(t, entry.kind)}`,
    ...(items.length ? ["", ...items] : []),
    "",
    `${t("total")}: ${money(language, entry.paise)}`,
  ].join("\n");
}

export function itemCount(t, language, count) {
  const singular = getFormatters(language).plural.select(count) === "one";
  return t(singular ? "itemCount_one" : "itemCount_other", { count: formatNumber(language, count) });
}

// "919876543210" -> "+91 98765 43210" so a number can be checked at a glance.
export function formatPhone(phone) {
  if (!phone) return "";
  const digits = String(phone).replace(/\D/g, "");
  if (digits.length === 12 && digits.startsWith("91")) return `+91 ${digits.slice(2, 7)} ${digits.slice(7)}`;
  return `+${digits}`;
}

export function commandMessage(t, language, { messageKey, values = {} }) {
  const { customer, item, paise, unit, entryKind, balance, phone } = values;
  return t(messageKey, {
    customer: customerName(t, language, customer),
    item: lineName(t, language, item),
    amount: paise == null ? undefined : money(language, paise),
    rate: paise == null || unit == null ? undefined : rateText(t, language, paise, unit),
    kind: entryKind == null ? undefined : kindLabel(t, entryKind),
    balance: balance == null ? undefined : balanceText(t, language, balance),
    phone: phone == null ? undefined : formatPhone(phone),
  });
}

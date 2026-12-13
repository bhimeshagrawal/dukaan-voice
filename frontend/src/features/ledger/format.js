const currency = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0 });
const number = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 3 });
const formatters = new Map();

function getFormatters(language) {
  if (!formatters.has(language)) {
    const locale = `${language}-IN`;
    formatters.set(language, {
      time: new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }),
      plural: new Intl.PluralRules(locale),
    });
  }
  return formatters.get(language);
}

export function money(paise) {
  return currency.format(paise / 100);
}

// Positive = customer owes the shop, negative = customer paid in advance, zero = settled.
export function balanceText(t, paise) {
  if (paise === 0) return t("settled");
  return t(paise > 0 ? "due" : "advance", { amount: money(Math.abs(paise)) });
}

export function rateText(t, paise, unit) {
  return `${money(paise)}/${t(unit)}`;
}

export function lineDetail(t, line) {
  const quantity = line.quantity == null ? "" : `${number.format(line.quantity)} ${t(line.unit)}`;
  const rate = line.unitPaise == null ? "" : rateText(t, line.unitPaise, line.priceUnit);
  return [quantity, rate].filter(Boolean).join(" × ");
}

export function lineName(t, name) {
  return name === "Round-off" ? t("roundOff") : name;
}

export function customerName(t, name) {
  return name === "Walk-in" ? t("walkIn") : name;
}

export function kindLabel(t, kind) {
  return t(["credit", "payment", "cash_sale"].includes(kind) ? kind : "entry");
}

export function formatEntryTime(language, timestamp) {
  return getFormatters(language).time.format(new Date(timestamp));
}

export function billMessage(t, language, entry, namedCustomer) {
  const items = (entry.items ?? []).map((line) => {
    const description = [lineName(t, line.name), lineDetail(t, line)].filter(Boolean).join(" · ");
    return `• ${description}: ${money(line.paise)}`;
  });
  return [
    t("whatsAppBillTitle"),
    ...(namedCustomer ? [t("whatsAppBillCustomer", { customer: entry.customer })] : []),
    `${formatEntryTime(language, entry.created_at)} · ${kindLabel(t, entry.kind)}`,
    ...(items.length ? ["", ...items] : []),
    "",
    `${t("total")}: ${money(entry.paise)}`,
  ].join("\n");
}

export function itemCount(t, language, count) {
  return t(`itemCount_${getFormatters(language).plural.select(count)}`, { count });
}

// "919876543210" -> "+91 98765 43210" so a number can be checked at a glance.
export function formatPhone(phone) {
  if (!phone) return "";
  const digits = String(phone).replace(/\D/g, "");
  if (digits.length === 12 && digits.startsWith("91")) return `+91 ${digits.slice(2, 7)} ${digits.slice(7)}`;
  return `+${digits}`;
}

export function commandMessage(t, { messageKey, values = {} }) {
  const { customer, item, paise, unit, entryKind, balance, phone } = values;
  return t(messageKey, {
    customer: customerName(t, customer),
    item,
    amount: paise == null ? undefined : money(paise),
    rate: unit == null ? undefined : rateText(t, paise, unit),
    kind: entryKind == null ? undefined : kindLabel(t, entryKind),
    balance: balance == null ? undefined : balanceText(t, balance),
    phone: phone == null ? undefined : formatPhone(phone),
  });
}

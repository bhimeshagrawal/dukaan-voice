const currency = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0 });
const time = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });

export function money(paise) {
  return currency.format(paise / 100);
}

// Positive = customer owes the shop, negative = customer paid in advance, zero = settled.
export function balanceText(paise) {
  if (paise > 0) return `${money(paise)} due`;
  if (paise < 0) return `${money(-paise)} advance`;
  return "Paid up";
}

const unitLabels = { kg: "kg", g: "g", l: "l", ml: "ml", pc: "pc", dozen: "dozen" };

export function unitLabel(unit) {
  return unitLabels[unit] ?? unit;
}

export function quantityText(line) {
  return line.quantity == null ? "" : `${Number(line.quantity.toFixed(3))} ${unitLabel(line.unit)}`;
}

export function rateText(line) {
  return line.unitPaise == null ? "" : `${money(line.unitPaise)}/${unitLabel(line.priceUnit)}`;
}

export function lineDetail(line) {
  return [quantityText(line), rateText(line)].filter(Boolean).join(" × ");
}

export const kindLabels = { credit: "Credit sale", payment: "Payment received", cash_sale: "Cash sale" };

export function formatEntryTime(timestamp) {
  return time.format(new Date(timestamp));
}

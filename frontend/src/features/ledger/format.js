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

export function formatEntryTime(timestamp) {
  return time.format(new Date(timestamp));
}

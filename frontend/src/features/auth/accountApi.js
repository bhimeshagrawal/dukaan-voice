import { uiError } from "../../i18n/messages.js";

export async function requestAccount(action, payload, accountId) {
  const headers = {};
  if (payload) headers["Content-Type"] = "application/json";
  if (accountId) headers["X-Account-Id"] = accountId;
  let response, data;
  try {
    response = await fetch(`/api/auth/${action}`, {
      method: payload ? "POST" : "GET",
      headers,
      body: payload ? JSON.stringify(payload) : undefined,
      signal: AbortSignal.timeout(10_000),
    });
    data = await response.json();
  } catch (error) {
    throw uiError(error.name === "TimeoutError" ? "timeout" : "accountConnectionFailed");
  }
  if (!response.ok) throw uiError(data.errorKey || "accountConnectionFailed");
  return data.account;
}

export function legacyLedgerId() {
  try {
    return localStorage.getItem("dukaan-ledger");
  } catch {
    return null;
  }
}

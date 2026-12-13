import { uiError } from "../../i18n/messages.js";

let accountId;

export function setLedgerAccount(id) {
  accountId = id;
}

function ledgerHeaders() {
  return { "X-Account-Id": accountId };
}

function checkSession(response) {
  if (response.status === 401) {
    window.location.reload();
    throw uiError("signInRequired");
  }
}

export async function requestLedger(path, { payload, timeout = 8_000 } = {}) {
  const headers = ledgerHeaders();
  const options = { headers, signal: AbortSignal.timeout(timeout) };
  if (payload) {
    headers["Content-Type"] = "application/json";
    options.method = "POST";
    options.body = JSON.stringify(payload);
  }
  let response, data;
  try {
    response = await fetch(path, options);
    data = await response.json();
  } catch (error) {
    throw uiError(error.name === "TimeoutError" ? "timeout" : "connectionFailed");
  }
  checkSession(response);
  if (!response.ok) {
    const error = data.errorKey ? uiError(data.errorKey) : new Error(data.error);
    throw Object.assign(error, { transcript: data.transcript, language: data.language });
  }
  return data;
}

// Fetch saved audio with the active account ID before playing it from a blob URL.
export async function requestRecording(id) {
  const response = await fetch(`/api/recordings/${id}`, { headers: ledgerHeaders(), signal: AbortSignal.timeout(15_000) });
  checkSession(response);
  if (!response.ok) throw uiError("recordingUnavailable");
  return response.blob();
}

export async function requestSpeech(text, voice, signal) {
  const response = await fetch("/api/speech", {
    method: "POST",
    headers: { ...ledgerHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ text, voice }),
    signal,
  });
  checkSession(response);
  if (!response.ok) throw new Error("Speaker audio unavailable.");
  return response.arrayBuffer();
}

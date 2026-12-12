const id = localStorage.getItem("dukaan-ledger") ??
  [...crypto.getRandomValues(new Uint8Array(16))].map((byte) => byte.toString(16).padStart(2, "0")).join("");
localStorage.setItem("dukaan-ledger", id);

function ledgerHeaders() {
  return { "X-Ledger-Id": id };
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
    throw new Error(error.name === "TimeoutError" ? "The request timed out. Please try again." :
      "Couldn't reach the ledger. Check your connection and try again.");
  }
  if (!response.ok) {
    throw Object.assign(new Error(data.error), { transcript: data.transcript, language: data.language });
  }
  return data;
}

// A saved voice command for this ledger (spec 05). The browser can't add ledger headers to <audio>,
// so the recording is fetched here and played from a blob URL.
export async function requestRecording(id) {
  const response = await fetch(`/api/recordings/${id}`, { headers: ledgerHeaders(), signal: AbortSignal.timeout(15_000) });
  if (!response.ok) throw new Error("That recording is no longer available.");
  return response.blob();
}

export async function requestSpeech(text, voice, signal) {
  const response = await fetch("/api/speech", {
    method: "POST",
    headers: { ...ledgerHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ text, voice }),
    signal,
  });
  if (!response.ok) throw new Error("Speaker audio unavailable.");
  return response.arrayBuffer();
}

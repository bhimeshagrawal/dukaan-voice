const $ = (id) => document.getElementById(id);
const currency = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0 });
const spokenAmount = new Intl.NumberFormat("hi-IN-u-nu-latn");
const time = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });
const id = localStorage.getItem("dukaan-ledger") ??
  [...crypto.getRandomValues(new Uint8Array(16))].map((byte) => byte.toString(16).padStart(2, "0")).join("");
localStorage.setItem("dukaan-ledger", id);

let liveAvailable = false;
let mode = "sample";
let draft = null;
let entries = [];
let balances = [];
let phase = "loading";
let recorder;
let recordingTimer;

const examples = {
  credit: "Ramesh ko paanch hazaar ka udhaar diya.",
  payment: "Ramesh ne paanch sau rupaye diye.",
  balance: "Ramesh ka kitna baaki hai?",
  correct: "Teen hazaar rupaye.",
  customer: "Naam Ramesh hai.",
  yes: "Haan.",
  no: "Nahi.",
  cancel: "Cancel.",
};

const phaseMessages = {
  loading: "Connecting to your ledger…",
  opening: "Opening the microphone…",
  recording: "Listening… tap again to finish",
  preparing: "Preparing your recording…",
  processing: "Processing your voice command…",
  sample: "Checking the sample command…",
};

function money(paise) {
  return currency.format(paise / 100);
}

// Positive = customer owes the shop, negative = customer paid in advance, zero = settled.
function balanceText(paise) {
  if (paise > 0) return `${money(paise)} due`;
  if (paise < 0) return `${money(-paise)} advance`;
  return "Paid up";
}

function speak(text, english) {
  if (!window.speechSynthesis) return;
  const voices = speechSynthesis.getVoices();
  const hindiVoice = voices.find((voice) => voice.lang === "hi-IN") ??
    voices.find((voice) => voice.lang.startsWith("hi"));
  const englishVoice = voices.find((voice) => voice.lang === "en-IN") ??
    voices.find((voice) => voice.lang.startsWith("en"));
  const useHindi = hindiVoice || voices.length === 0;
  const utterance = new SpeechSynthesisUtterance(useHindi ? text : english.replaceAll("₹", " rupees "));
  utterance.voice = hindiVoice ?? englishVoice ?? null;
  utterance.lang = useHindi ? "hi-IN" : englishVoice?.lang ?? "en-IN";
  speechSynthesis.cancel();
  speechSynthesis.speak(utterance);
}

function show(message, transcript = "", kind = "", spoken = "") {
  $("response").hidden = false;
  $("response").dataset.kind = kind;
  $("reply").textContent = message;
  $("transcript").textContent = transcript ? `Heard “${transcript}”` : "";
  if (spoken) speak(spoken, message);
}

function showError(error) {
  $("error-message").textContent = error.message;
  $("error-transcript").textContent = error.transcript ? `Heard “${error.transcript}”` : "";
  $("command-error").hidden = false;
}

function showDraft(transcript = "", readAloud = false) {
  if (draft.correcting) {
    show("Say the corrected amount or customer name.", transcript, "draft",
      readAloud ? "सही रकम या ग्राहक का नाम बताइए।" : "");
    return;
  }
  const kind = draft.kind === "credit" ? "credit sale" : "payment received";
  const spokenKind = draft.kind === "credit" ? "उधार दिया" : "भुगतान मिला";
  show(`Confirm ${kind} · ${draft.customer} · ${money(draft.paise)}. Sahi hai?`, transcript, "draft",
    readAloud ? `${draft.customer}। ${spokenAmount.format(draft.paise / 100)} रुपये ${spokenKind}। सही है?` : "");
}

function render() {
  const recording = phase === "recording";
  const busy = phase !== "idle";
  $("mode").textContent = mode === "live" ? "Live voice" : "Sample mode";
  $("mode").disabled = !liveAvailable || busy || Boolean(recording);
  $("mode").title = liveAvailable ? "Switch between live voice and sample mode" : "Groq API key not set";
  $("mic").disabled = (busy && !recording) || mode === "sample";
  $("mic").classList.toggle("recording", recording);
  $("mic").setAttribute("aria-label", recording ? "Stop recording" : "Start recording");
  $("instruction").textContent = phaseMessages[phase] ?? (
    mode === "sample" ? (liveAvailable ? "Choose a sample command below." : "Groq API key not set. Try a sample below.") :
      draft ? "Tap to speak your reply" : "Tap the microphone and speak your command"
  );
  $("examples-label").textContent = mode === "sample" ? "Sample commands" : draft ? "Reply by voice" : "Try saying";
  const options = draft ? (draft.correcting ? ["correct", "customer", "cancel"] : ["yes", "no", "correct", "cancel"]) :
    ["credit", "payment", "balance"];
  $("examples").replaceChildren(...options.map((value) => {
    const item = document.createElement(mode === "sample" ? "button" : "p");
    item.className = "example";
    item.textContent = `“${examples[value]}”`;
    if (mode === "sample") {
      item.type = "button";
      item.disabled = busy;
      item.onclick = () => submit({ sample: value });
    }
    return item;
  }));
  $("balances-wrap").hidden = balances.length === 0;
  $("balances").replaceChildren(...balances.map((customer) => {
    const row = document.createElement("li");
    const name = document.createElement("strong");
    name.textContent = customer.customer;
    const amount = document.createElement("strong");
    amount.className = "balance-amount";
    amount.dataset.state = customer.paise > 0 ? "due" : customer.paise < 0 ? "advance" : "settled";
    amount.textContent = balanceText(customer.paise);
    row.append(name, amount);
    return row;
  }));
  $("empty").hidden = entries.length > 0;
  $("entries").hidden = entries.length === 0;
  $("entries").replaceChildren(...entries.map((entry) => {
    const row = document.createElement("li");
    const details = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = entry.customer;
    const description = document.createElement("small");
    const kind = entry.kind === "credit" ? "Credit sale" : "Payment received";
    description.textContent = `${kind} · ${time.format(new Date(entry.created_at))} · Balance: ${balanceText(entry.balance)}`;
    const amount = document.createElement("strong");
    amount.className = "entry-amount";
    amount.textContent = (entry.kind === "credit" ? "+" : "−") + money(entry.paise);
    details.append(name, description);
    row.append(details, amount);
    return row;
  }));
}

async function call(path, payload) {
  const headers = { "X-Ledger-Id": id, "X-Ledger-Mode": mode };
  const options = { headers, signal: AbortSignal.timeout(payload ? 60_000 : 8_000) };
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
  if (!response.ok) throw Object.assign(new Error(data.error), { transcript: data.transcript });
  return data;
}

async function loadLedger() {
  const data = await call("/api/ledger");
  draft = data.draft;
  entries = data.entries;
  balances = data.balances;
}

async function submit(payload) {
  phase = payload.audio ? "processing" : "sample";
  $("command-error").hidden = true;
  if (!draft) $("response").hidden = true;
  render();
  try {
    const data = await call("/api/command", { ...payload, draftId: draft?.id ?? null });
    draft = data.draft;
    entries = data.entries;
    balances = data.balances;
    const { kind, customer, paise, known } = data.result;
    if (draft) {
      showDraft(data.transcript, true);
    } else if (kind === "saved") {
      const entry = entries[0];
      show(`Saved · ${entry.customer} · ${money(entry.paise)} · ${balanceText(entry.balance)}`, data.transcript, kind,
        entry.balance === 0 ? `एंट्री सेव हो गई। ${entry.customer} का हिसाब बराबर है।` : "एंट्री सेव हो गई।");
    } else if (kind === "cancelled") {
      show("Pending entry cancelled.", data.transcript, kind, "एंट्री रद्द कर दी।");
    } else if (kind === "balance") {
      if (!known) {
        show(`No confirmed entries for ${customer}.`, data.transcript, kind, `${customer} की कोई पक्की एंट्री नहीं मिली।`);
      } else if (paise === 0) {
        show(`${customer} · Paid up, nothing due`, data.transcript, kind, `${customer} का हिसाब बराबर है।`);
      } else {
        const amount = spokenAmount.format(Math.abs(paise) / 100);
        const label = paise < 0 ? "advance" : "outstanding";
        const spoken = paise < 0 ? "अग्रिम है" : "बाकी है";
        show(`${customer} · ${money(Math.abs(paise))} ${label}`, data.transcript, kind,
          `${customer} के ${amount} रुपये ${spoken}।`);
      }
    }
  } catch (error) {
    showError(error);
    const previousDraftId = draft?.id;
    try {
      await loadLedger();
      if (draft?.id !== previousDraftId) {
        if (draft) showDraft();
        else $("response").hidden = true;
      }
    } catch { /* Keep the last available ledger. */ }
  } finally {
    phase = "idle";
    render();
  }
}

async function encodeWav(blob) {
  const decoder = new AudioContext();
  let source;
  try {
    source = await decoder.decodeAudioData(await blob.arrayBuffer());
  } finally {
    await decoder.close();
  }
  const rate = 16000;
  const frameCount = Math.min(rate * 30, Math.ceil(source.duration * rate));
  const context = new OfflineAudioContext(1, frameCount, rate);
  const node = context.createBufferSource();
  node.buffer = source;
  node.connect(context.destination);
  node.start();
  const samples = (await context.startRendering()).getChannelData(0);
  const bytes = new Uint8Array(44 + samples.length * 2);
  const header = new DataView(bytes.buffer);
  for (const [offset, name] of [[0, "RIFF"], [8, "WAVE"], [12, "fmt "], [36, "data"]]) {
    bytes.set(new TextEncoder().encode(name), offset);
  }
  header.setUint32(4, bytes.length - 8, true);
  header.setUint32(16, 16, true);
  header.setUint16(20, 1, true);
  header.setUint16(22, 1, true);
  header.setUint32(24, rate, true);
  header.setUint32(28, rate * 2, true);
  header.setUint16(32, 2, true);
  header.setUint16(34, 16, true);
  header.setUint32(40, bytes.length - 44, true);
  for (let i = 0; i < samples.length; i++) {
    const value = Math.max(-1, Math.min(1, samples[i]));
    header.setInt16(44 + i * 2, value * (value < 0 ? 32768 : 32767), true);
  }
  let binary = "";
  for (let i = 0; i < bytes.length; i += 8192) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  }
  return btoa(binary);
}

function finishRecording() {
  if (recorder?.state === "recording") {
    phase = "preparing";
    recorder.stop();
    render();
  }
}

$("mic").onclick = async () => {
  if (phase === "recording") return finishRecording();
  if (phase !== "idle" || mode !== "live") return;
  phase = "opening";
  $("command-error").hidden = true;
  if (!draft) $("response").hidden = true;
  render();
  let stream;
  try {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      throw new Error("Open this app over HTTPS or localhost in a browser with microphone support.");
    }
    window.speechSynthesis?.cancel();
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true } });
    recorder = new MediaRecorder(stream);
    const chunks = [];
    let recordingError = false;
    recorder.ondataavailable = ({ data }) => { if (data.size) chunks.push(data); };
    recorder.onerror = () => { recordingError = true; };
    recorder.onstop = async () => {
      clearTimeout(recordingTimer);
      stream.getTracks().forEach((track) => track.stop());
      const mimeType = recorder.mimeType;
      recorder = null;
      phase = "preparing";
      render();
      try {
        if (recordingError || !chunks.length) throw new Error("Empty recording.");
        const audio = await encodeWav(new Blob(chunks, { type: mimeType }));
        await submit({ audio });
      } catch {
        showError(new Error("I couldn't read the recording. Please try again."));
      } finally {
        phase = "idle";
        render();
      }
    };
    recorder.start();
    phase = "recording";
    recordingTimer = setTimeout(finishRecording, 30_000);
  } catch (error) {
    stream?.getTracks().forEach((track) => track.stop());
    recorder = null;
    phase = "idle";
    showError(error.name === "NotAllowedError" ? new Error("Allow microphone access in your browser and try again.") : error);
  } finally {
    render();
  }
};

$("mode").onclick = async () => {
  phase = "loading";
  window.speechSynthesis?.cancel();
  const previous = mode;
  mode = mode === "sample" ? "live" : "sample";
  $("response").hidden = true;
  $("command-error").hidden = true;
  render();
  try {
    await loadLedger();
    if (draft) showDraft();
  } catch (error) {
    mode = previous;
    if (draft) showDraft();
    showError(error);
  } finally {
    phase = "idle";
    render();
  }
};

(async () => {
  try {
    const config = await call("/api/config");
    liveAvailable = config.live;
    mode = liveAvailable ? "live" : "sample";
    await loadLedger();
    if (draft) showDraft();
  } catch {
    showError(new Error("Couldn't connect to the ledger. Reload and try again."));
  } finally {
    phase = "idle";
    render();
  }
})();

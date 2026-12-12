import { playAudio } from "../voice/playback.js";
import { encodeWav, recordTurn } from "../voice/recording.js";
import { balanceText, money } from "./format.js";
import { requestLedger, requestSpeech } from "./ledgerApi.js";

const spokenAmount = new Intl.NumberFormat("hi-IN-u-nu-latn");

let draft = null;
let entries = [];
let balances = [];
let ledgerReady = false;
let phase = "loading";
let conversation = null;
let speakerWarning = "";

let response = null;
let commandError = null;
let snapshot;
const listeners = new Set();

export function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getSnapshot() {
  return snapshot;
}

function publish() {
  snapshot = {
    phase, ledgerReady, draft, entries, balances, response, commandError,
    conversationActive: Boolean(conversation), speakerWarning,
  };
  for (const listener of listeners) listener();
}

publish();

async function playReply(reply, session) {
  const { context, stop: { signal } } = session;
  const language = session.language ?? "hi";
  const text = language === "hi" ? reply.hindi : reply.english;
  try {
    const bytes = await requestSpeech(text, language, AbortSignal.any([signal, AbortSignal.timeout(95_000)]));
    return await playAudio(context, bytes, signal);
  } catch {
    return false;
  }
}

function show(message, transcript = "", kind = "", hindi = "", english = message) {
  response = { message, transcript, kind };
  return hindi ? { hindi, english } : null;
}

function showError(error) {
  commandError = { message: error.message, transcript: error.transcript, kind: "error" };
}

function showDraft(transcript = "", readAloud = false) {
  if (draft.correcting) {
    return show("Say the corrected amount or customer name.", transcript, "draft",
      readAloud ? "सही रकम या ग्राहक का नाम बताइए।" : "");
  }
  const kind = draft.kind === "credit" ? "credit sale" : "payment received";
  const spokenKind = draft.kind === "credit" ? "उधार दिया" : "भुगतान मिला";
  const amount = spokenAmount.format(draft.paise / 100);
  return show(`Confirm ${kind} · ${draft.customer} · ${money(draft.paise)}. Sahi hai?`, transcript, "draft",
    readAloud ? `${draft.customer}। ${amount} रुपये ${spokenKind}। क्या यह सही है?` : "",
    `${draft.customer}, ${kind} for ${amount} rupees. Is that correct?`);
}

function setReplyLanguage(session, language) {
  if (session && !session.language && language) session.language = language === "en" ? "en" : "hi";
}

async function loadLedger() {
  const data = await requestLedger("/api/ledger");
  draft = data.draft;
  entries = data.entries;
  balances = data.balances;
}

async function submit(audio, session) {
  phase = "processing";
  commandError = null;
  if (!draft) response = null;
  publish();
  let reply;
  try {
    const data = await requestLedger("/api/command", {
      payload: { audio, draftId: draft?.id ?? null },
      timeout: 180_000,
    });
    setReplyLanguage(session, data.language);
    draft = data.draft;
    entries = data.entries;
    balances = data.balances;
    const { kind, customer, paise, known } = data.result;
    if (draft) {
      reply = showDraft(data.transcript, true);
    } else if (kind === "saved") {
      const entry = entries[0];
      const amount = spokenAmount.format(Math.abs(entry.balance) / 100);
      const balance = entry.balance > 0 ? `के ${amount} रुपये बाकी हैं।` :
        entry.balance < 0 ? `के ${amount} रुपये अग्रिम हैं।` : "का हिसाब बराबर है।";
      const englishBalance = entry.balance > 0 ? `${amount} rupees are outstanding.` :
        entry.balance < 0 ? `${amount} rupees were paid in advance.` : "The balance is settled.";
      reply = show(`Saved · ${entry.customer} · ${money(entry.paise)} · ${balanceText(entry.balance)}`,
        data.transcript, kind, `बही में दर्ज हो गया। ${entry.customer} ${balance}`,
        `Saved ${spokenAmount.format(entry.paise / 100)} rupees for ${entry.customer}. ${englishBalance}`);
    } else if (kind === "cancelled") {
      reply = show("Pending entry cancelled.", data.transcript, kind, "लेन-देन रद्द कर दिया गया।");
    } else if (kind === "balance") {
      if (!known) {
        reply = show(`No confirmed entries for ${customer}.`, data.transcript, kind,
          `${customer} का कोई लेन-देन बही में दर्ज नहीं है।`);
      } else if (paise === 0) {
        reply = show(`${customer} · Paid up, nothing due`, data.transcript, kind, `${customer} का हिसाब बराबर है।`,
          `${customer}'s balance is settled.`);
      } else {
        const amount = spokenAmount.format(Math.abs(paise) / 100);
        const label = paise < 0 ? "advance" : "outstanding";
        const spoken = paise < 0 ? "अग्रिम है" : "बाकी है";
        reply = show(`${customer} · ${money(Math.abs(paise))} ${label}`, data.transcript, kind,
          `${customer} के ${amount} रुपये ${spoken}।`, `${customer} has ${amount} rupees ${label}.`);
      }
    }
  } catch (error) {
    showError(error);
    setReplyLanguage(session, error.language);
    reply = { hindi: "कृपया अपनी बात फिर से कहिए।", english: error.message };
    const previousDraftId = draft?.id;
    try {
      await loadLedger();
      if (draft?.id !== previousDraftId) {
        if (draft) showDraft();
        else response = null;
      }
    } catch { /* Keep the last available ledger. */ }
  }
  if (session && conversation === session && reply) {
    phase = "speaking";
    publish();
    if (!await playReply(reply, session) && conversation === session) {
      speakerWarning = "Couldn’t play the spoken reply. Tap the microphone to try again.";
      stopConversation();
    }
  }
  if (!conversation) {
    phase = "idle";
    publish();
  }
}

function stopConversation() {
  const session = conversation;
  if (!session) return;
  conversation = null;
  session.stop.abort();
  session.stream?.getTracks().forEach((track) => track.stop());
  void session.context.close().catch(() => {});
  if (phase !== "processing") phase = "idle";
  publish();
}

function listen(session) {
  recordTurn(session, {
    onRecording() {
      phase = "recording";
      publish();
    },
    onSilence() {
      showError(new Error("No speech detected. Tap the microphone and try again."));
      stopConversation();
    },
    async onComplete(blob) {
      if (!blob) {
        showError(new Error("I couldn't read the recording. Please try again."));
        stopConversation();
        return;
      }
      phase = "preparing";
      publish();
      try {
        const audio = await encodeWav(blob);
        if (conversation !== session) return;
        await submit(audio, session);
        // Let the speaker audio fade before turning the microphone back on.
        await new Promise((resolve) => setTimeout(resolve, 250));
        if (conversation === session) listen(session);
      } catch {
        if (conversation !== session) return;
        showError(new Error("I couldn't continue the conversation. Please try again."));
        stopConversation();
      }
    },
  });
}

export async function toggleConversation() {
  if (conversation) return stopConversation();
  if (phase !== "idle" || !ledgerReady) return;
  let session;
  try {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder || !window.AudioContext) {
      throw new Error("Open this app over HTTPS or localhost in a browser with microphone support.");
    }
    const context = new AudioContext();
    session = { context, stop: new AbortController() };
    conversation = session;
    phase = "opening";
    speakerWarning = "";
    commandError = null;
    publish();
    const ready = context.resume().then(() => true, () => false);
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true } });
    if (conversation !== session) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    session.stream = stream;
    if (!await ready) throw new Error("Audio playback could not start. Tap to try again.");
    if (conversation !== session) return;
    session.analyser = context.createAnalyser();
    session.input = context.createMediaStreamSource(stream);
    session.input.connect(session.analyser);
    stream.getAudioTracks()[0].addEventListener("ended", () => {
      if (conversation === session) stopConversation();
    });
    listen(session);
  } catch (error) {
    if (session && conversation !== session) return;
    stopConversation();
    showError(error.name === "NotAllowedError" ? new Error("Allow microphone access in your browser and try again.") : error);
    publish();
  }
}

window.addEventListener("pagehide", stopConversation);

export async function connectLedger() {
  phase = "loading";
  commandError = null;
  publish();
  try {
    await loadLedger();
    ledgerReady = true;
    phase = "idle";
    if (draft) showDraft();
  } catch {
    phase = "offline";
    showError(new Error("Couldn't connect to the ledger. Check your connection and try again."));
  }
  publish();
}

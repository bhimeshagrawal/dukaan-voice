import { playAudio } from "../voice/playback.js";
import { clipPayload, encodeWav, recordTurn } from "../voice/recording.js";
import { balanceText, money, unitLabel } from "./format.js";
import { requestLedger, requestRecording, requestSpeech } from "./ledgerApi.js";

const spokenAmount = new Intl.NumberFormat("hi-IN-u-nu-latn");

let draft = null;
let entries = [];
let balances = [];
let prices = [];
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
    phase, ledgerReady, draft, entries, balances, prices, response, commandError, playingId: playing?.id ?? null,
    conversationActive: Boolean(conversation), speakerWarning,
  };
  for (const listener of listeners) listener();
}

publish();

// Speak with the browser's own voice when the server has no local TTS (LOCAL_TTS=off).
function browserSpeak(text, language, signal) {
  return new Promise((resolve) => {
    if (!window.speechSynthesis || signal.aborted) return resolve(false);
    const voices = speechSynthesis.getVoices();
    const prefix = language === "hi" ? "hi" : "en";
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.voice = voices.find((voice) => voice.lang === `${prefix}-IN`) ??
      voices.find((voice) => voice.lang.startsWith(prefix)) ?? null;
    utterance.lang = utterance.voice?.lang ?? (language === "hi" ? "hi-IN" : "en-IN");
    utterance.onend = () => resolve(true);
    utterance.onerror = () => resolve(false);
    signal.addEventListener("abort", () => { speechSynthesis.cancel(); resolve(false); }, { once: true });
    speechSynthesis.cancel();
    speechSynthesis.speak(utterance);
  });
}

let serverSpeech = true;

async function playReply(reply, session) {
  const { context, stop: { signal } } = session;
  const language = session.language ?? "hi";
  const text = language === "hi" ? reply.hindi : reply.english;
  if (serverSpeech) {
    try {
      const bytes = await requestSpeech(text, language, AbortSignal.any([signal, AbortSignal.timeout(95_000)]));
      return await playAudio(context, bytes, signal);
    } catch (error) {
      if (signal.aborted) return false;
      serverSpeech = false;  // Fall back to the browser voice for the rest of the session.
    }
  }
  return browserSpeak(text, language, signal);
}

function show(message, transcript = "", kind = "", hindi = "", english = message, recordingId = null) {
  response = { message, transcript, kind, recordingId };
  return hindi ? { hindi, english } : null;
}

function showError(error) {
  commandError = { message: error.message, transcript: error.transcript, kind: "error" };
}

const spokenUnits = { kg: ["किलो", "kilo"], g: ["ग्राम", "gram"], l: ["लीटर", "litre"], ml: ["एमएल", "ml"],
  pc: ["", ""], dozen: ["दर्जन", "dozen"] };

// Spoken bill read-back: full lines up to 3, otherwise the item count and total (BILL-15).
function spokenBill() {
  const lines = draft.items.filter((line) => line.name !== "Round-off");
  const total = spokenAmount.format(draft.paise / 100);
  const cash = draft.kind === "cash_sale";
  const hindiKind = cash ? "कैश" : "उधार";
  const englishKind = cash ? "cash sale" : "on credit";
  if (lines.length > 3) {
    return [`${draft.customer}, ${lines.length} चीज़ें, कुल ${total} रुपये ${hindiKind}। क्या यह सही है?`,
      `${draft.customer}, ${lines.length} items, total ${total} rupees ${englishKind}. Is that correct?`];
  }
  const part = (line, index) => [line.quantity == null ? "" : `${Number(line.quantity.toFixed(3))} ${spokenUnits[line.unit][index]}`,
    line.name, spokenAmount.format(line.paise / 100)].filter(Boolean).join(" ");
  return [`${draft.customer}। ${lines.map((line) => part(line, 0)).join(", ")}। कुल ${total} रुपये ${hindiKind}। क्या यह सही है?`,
    `${draft.customer}: ${lines.map((line) => part(line, 1)).join(", ")}. Total ${total} rupees ${englishKind}. Is that correct?`];
}

function showDraft(transcript = "", readAloud = false) {
  if (draft.kind === "rate") {
    const rate = `${money(draft.paise)}/${unitLabel(draft.unit)}`;
    const amount = spokenAmount.format(draft.paise / 100);
    return show(`Set rate · ${draft.customer} · ${rate}. Sahi hai?`, transcript, "draft",
      readAloud ? `${draft.customer} का रेट ${amount} रुपये ${spokenUnits[draft.unit]?.[0] || "एक"}। क्या यह सही है?` : "",
      `Set the rate of ${draft.customer} to ${amount} rupees per ${unitLabel(draft.unit)}. Is that correct?`);
  }
  if (draft.items) {
    if (draft.pricingItem) {
      return show(`${draft.pricingItem}: what is the rate?`, transcript, "draft",
        readAloud ? `${draft.pricingItem} का रेट क्या है?` : "", `What is the rate of ${draft.pricingItem}?`);
    }
    if (draft.correcting) {
      return show("Say what to change: an item, a rate, the name, or a round-off.", transcript, "draft",
        readAloud ? "क्या बदलना है, बताइए।" : "", "What should I change?");
    }
    const label = draft.kind === "cash_sale" ? "cash sale" : "credit sale";
    const [hindi, english] = spokenBill();
    return show(`Confirm ${label} · ${draft.customer} · ${money(draft.paise)}. Sahi hai?`, transcript, "draft",
      readAloud ? hindi : "", english);
  }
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
  prices = data.prices ?? [];
}

let playing = null;  // { id, audio, url } for the recording being replayed

// Replay a saved voice command (spec 05). Tapping the same one again stops it.
export async function playRecording(id) {
  const same = playing?.id === id;
  if (playing) {
    playing.audio.pause();
    URL.revokeObjectURL(playing.url);
    playing = null;
    publish();
  }
  if (same) return;
  try {
    const url = URL.createObjectURL(await requestRecording(id));
    const audio = new Audio(url);
    playing = { id, audio, url };
    audio.onended = () => {
      if (playing?.id !== id) return;
      URL.revokeObjectURL(url);
      playing = null;
      publish();
    };
    publish();
    await audio.play();
  } catch (error) {
    playing = null;
    showError(error);
    publish();
  }
}

// Tap "Remove" on an entry: it is struck through and stops counting in balances (spec 02).
export async function removeEntry(entry) {
  if (!window.confirm(`Remove ${kindLabelFor(entry)} · ${entry.customer} · ${money(entry.paise)}?`)) return;
  try {
    const data = await requestLedger(`/api/entries/${entry.id}/remove`, { payload: {} });
    draft = data.draft;
    entries = data.entries;
    balances = data.balances;
    prices = data.prices ?? [];
    show(`Removed · ${entry.customer} · ${money(entry.paise)}`, "", "removed");
    commandError = null;
  } catch (error) {
    showError(error);
  }
  publish();
}

function kindLabelFor(entry) {
  return { credit: "credit sale", payment: "payment", cash_sale: "cash sale" }[entry.kind] ?? "entry";
}

async function submit(audio, session, clip = null) {
  phase = "processing";
  commandError = null;
  if (!draft) response = null;
  publish();
  let reply;
  try {
    const data = await requestLedger("/api/command", {
      payload: { audio, clip, draftId: draft?.id ?? null },
      timeout: 180_000,
    });
    setReplyLanguage(session, data.language);
    draft = data.draft;
    entries = data.entries;
    balances = data.balances;
    prices = data.prices ?? [];
    const { kind, customer, paise, known } = data.result;
    if (draft) {
      reply = showDraft(data.transcript, true);
    } else if (kind === "rate_saved") {
      const { item, unit } = data.result;
      reply = show(`Rate saved · ${item} · ${money(paise)}/${unitLabel(unit)}`, data.transcript, kind, "रेट सेव हो गया।",
        `Saved the rate for ${item}.`);
    } else if (kind === "saved" && entries[0]?.kind === "cash_sale") {
      const entry = entries[0];
      reply = show(`Saved cash sale · ${entry.customer} · ${money(entry.paise)}`, data.transcript, kind,
        "कैश बिल सेव हो गया।", `Saved a cash sale of ${spokenAmount.format(entry.paise / 100)} rupees.`,
        entry.recordings?.[0]?.id ?? null);
    } else if (kind === "saved") {
      const entry = entries[0];
      const amount = spokenAmount.format(Math.abs(entry.balance) / 100);
      const balance = entry.balance > 0 ? `के ${amount} रुपये बाकी हैं।` :
        entry.balance < 0 ? `के ${amount} रुपये अग्रिम हैं।` : "का हिसाब बराबर है।";
      const englishBalance = entry.balance > 0 ? `${amount} rupees are outstanding.` :
        entry.balance < 0 ? `${amount} rupees were paid in advance.` : "The balance is settled.";
      reply = show(`Saved · ${entry.customer} · ${money(entry.paise)} · ${balanceText(entry.balance)}`,
        data.transcript, kind, `बही में दर्ज हो गया। ${entry.customer} ${balance}`,
        `Saved ${spokenAmount.format(entry.paise / 100)} rupees for ${entry.customer}. ${englishBalance}`,
        entry.recordings?.[0]?.id ?? null);
    } else if (kind === "removed") {
      const removed = data.result.entry;
      reply = show(`Removed · ${removed.customer} · ${money(removed.paise)}. Say it again if needed.`, data.transcript, kind,
        "पिछली एंट्री हटा दी।", `Removed the last entry for ${removed.customer}.`);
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
  session.turn = recordTurn(session, {
    onRecording() {
      phase = "recording";
      publish();
    },
    onSilence() {
      showError(new Error("I didn't hear anything. Tap the microphone and speak, then tap again."));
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
        const [audio, clip] = await Promise.all([encodeWav(blob), clipPayload(blob).catch(() => null)]);
        if (conversation !== session) return;
        await submit(audio, session, clip);
        // One turn per tap, as before: the mic stays off until the shopkeeper taps again.
        if (conversation === session) stopConversation();
      } catch {
        if (conversation !== session) return;
        showError(new Error("I couldn't continue the conversation. Please try again."));
        stopConversation();
      }
    },
  });
}

export async function toggleConversation() {
  if (conversation && phase === "recording") return conversation.turn?.finish();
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

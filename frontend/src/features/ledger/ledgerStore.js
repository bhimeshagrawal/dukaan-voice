import { playAudio, playBrowserSpeech } from "../voice/playback.js";
import { clipPayload, encodeWav, recordTurn } from "../voice/recording.js";
import { getPreferredLanguage, translate, uiError } from "../../i18n/messages.js";
import { billMessage, commandMessage } from "./format.js";
import { requestLedger, requestRecording, requestSpeech } from "./ledgerApi.js";

const spokenAmount = new Intl.NumberFormat("hi-IN-u-nu-latn");

let draft = null;
let entries = [];
let balances = [];
let prices = [];
let ledgerReady = false;
let phase = "loading";
let conversation = null;
let speakerWarning = false;
let playing = null;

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

async function playReply(reply, session) {
  const { context, stop: { signal } } = session;
  const language = session.language ?? "hi";
  const text = language === "hi" ? reply.hindi : reply.english;
  function onStart() {
    if (conversation !== session) return;
    phase = "speaking";
    publish();
  }
  if (await playBrowserSpeech(text, language, signal, onStart)) return true;
  if (signal.aborted) return false;
  if (phase !== "generatingReply") {
    phase = "generatingReply";
    publish();
  }
  try {
    const bytes = await requestSpeech(text, language, AbortSignal.any([signal, AbortSignal.timeout(95_000)]));
    return await playAudio(context, bytes, signal, onStart);
  } catch {
    return false;
  }
}

function show(messageKey, values, transcript = "", kind = "", hindi = "", english, recordingId = null) {
  response = { messageKey, values, transcript, kind, recordingId };
  return hindi ? { hindi, english: english ?? translate("en", messageKey, values) } : null;
}

function showError(messageKey, error) {
  commandError = {
    messageKey: error?.messageKey ?? messageKey,
    detail: error?.messageKey ? "" : error?.message,
    transcript: error?.transcript,
    kind: "error",
  };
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

// Digits one at a time, in two groups, so the shopkeeper can check every digit by ear.
function spokenDigits(phone) {
  const digits = String(phone).replace(/\D/g, "").replace(/^91(?=\d{10}$)/, "");
  return [digits.slice(0, 5), digits.slice(5)].filter(Boolean).map((group) => group.split("").join(" ")).join(", ");
}

// Voice WhatsApp sharing: open the customer's bill in the shopkeeper's WhatsApp, ready to send.
function openWhatsApp(result) {
  const entry = entries.find((candidate) => candidate.id === result.entry_id);
  if (!entry) return false;
  const language = getPreferredLanguage();
  const t = (key, values) => translate(language, key, values);
  const url = new URL("https://wa.me");
  url.pathname = result.phone;
  url.searchParams.set("text", billMessage(t, language, entry, result.remember));
  // Give the read-out a moment, then hand over to WhatsApp in this tab (no pop-up blocker).
  setTimeout(() => window.location.assign(url.href), 900);
  return true;
}

function showDraft(transcript = "", readAloud = false) {
  if (draft.kind === "phone") {
    if (!draft.phone) {
      return show("askWhatsAppNumber", { customer: draft.customer }, transcript, "draft",
        readAloud ? `${draft.customer} का WhatsApp नंबर बताइए।` : "", `What is ${draft.customer}'s WhatsApp number?`);
    }
    const digits = spokenDigits(draft.phone);
    return show("confirmWhatsAppNumber", { customer: draft.customer, phone: draft.phone }, transcript, "draft",
      readAloud ? `${draft.customer} का नंबर ${digits}। क्या यह सही है?` : "",
      `${draft.customer}'s number is ${digits}. Is that correct?`);
  }
  if (draft.kind === "rate") {
    const amount = spokenAmount.format(draft.paise / 100);
    return show("confirmRate", { item: draft.customer, paise: draft.paise, unit: draft.unit }, transcript, "draft",
      readAloud ? `${draft.customer} का रेट ${amount} रुपये ${spokenUnits[draft.unit]?.[0] || "एक"}। क्या यह सही है?` : "",
      `Set the rate of ${draft.customer} to ${amount} rupees per ${translate("en", draft.unit)}. Is that correct?`);
  }
  if (draft.items) {
    if (draft.pricingItem) {
      return show("askRate", { item: draft.pricingItem }, transcript, "draft",
        readAloud ? `${draft.pricingItem} का रेट क्या है?` : "", `What is the rate of ${draft.pricingItem}?`);
    }
    if (draft.correcting) {
      return show("correctBill", {}, transcript, "draft",
        readAloud ? "क्या बदलना है, बताइए।" : "", "What should I change?");
    }
    const [hindi, english] = spokenBill();
    return show("confirmEntry", { ...draft, entryKind: draft.kind === "cash_sale" ? "cash_sale" : "credit" }, transcript, "draft",
      readAloud ? hindi : "", english);
  }
  if (draft.correcting) {
    return show("correctEntry", {}, transcript, "draft",
      readAloud ? "सही रकम या ग्राहक का नाम बताइए।" : "");
  }
  const kind = draft.kind === "credit" ? "credit sale" : "payment received";
  const spokenKind = draft.kind === "credit" ? "उधार दिया" : "भुगतान मिला";
  const amount = spokenAmount.format(draft.paise / 100);
  return show("confirmEntry", { ...draft, entryKind: draft.kind }, transcript, "draft",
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
    showError("playbackFailed", error);
    publish();
  }
}

// Tap "Remove" on an entry: it is struck through and stops counting in balances (spec 02).
export async function removeEntry(entry, t) {
  const message = commandMessage(t, { messageKey: "confirmRemoval", values: { ...entry, entryKind: entry.kind } });
  if (!window.confirm(message)) return;
  try {
    const data = await requestLedger(`/api/entries/${entry.id}/remove`, { payload: {} });
    draft = data.draft;
    entries = data.entries;
    balances = data.balances;
    prices = data.prices ?? [];
    show("entryRemoved", entry, "", "removed");
    commandError = null;
  } catch (error) {
    showError("removeFailed", error);
  }
  publish();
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
    const savedEntry = entries.find((entry) => entry.id === data.result.entry_id);
    if (draft) {
      reply = showDraft(data.transcript, true);
      if (reply && data.result.saved) {
        // "… aur bill bhej do": the bill is saved, now the number is needed.
        reply = { hindi: `बिल सेव हो गया। ${reply.hindi}`, english: `Bill saved. ${reply.english}` };
      }
    } else if (kind === "share") {
      const entry = entries.find((candidate) => candidate.id === data.result.entry_id);
      reply = show("openingWhatsApp", { customer: entry?.customer }, data.transcript, "saved",
        "WhatsApp खोल रहे हैं।", "Opening WhatsApp.");
      openWhatsApp(data.result);
    } else if (kind === "phone_saved") {
      reply = show("whatsAppNumberUpdated", { customer: data.result.customer, phone: data.result.phone }, data.transcript,
        "saved", "नंबर सेव हो गया।", "Number saved.");
    } else if (kind === "rate_saved") {
      const { item, unit } = data.result;
      reply = show("rateSaved", { item, paise, unit }, data.transcript, kind, "रेट सेव हो गया।",
        `Saved the rate for ${item}.`);
    } else if (kind === "saved" && savedEntry?.kind === "cash_sale") {
      const entry = savedEntry;
      reply = show("cashSaved", entry, data.transcript, kind,
        "कैश बिल सेव हो गया।", `Saved a cash sale of ${spokenAmount.format(entry.paise / 100)} rupees.`,
        entry.recordings?.[0]?.id ?? null);
    } else if (kind === "saved" && savedEntry) {
      const entry = savedEntry;
      const amount = spokenAmount.format(Math.abs(entry.balance) / 100);
      const balance = entry.balance > 0 ? `के ${amount} रुपये बाकी हैं।` :
        entry.balance < 0 ? `के ${amount} रुपये अग्रिम हैं।` : "का हिसाब बराबर है।";
      const englishBalance = entry.balance > 0 ? `${amount} rupees are outstanding.` :
        entry.balance < 0 ? `${amount} rupees were paid in advance.` : "The balance is settled.";
      reply = show("entrySaved", entry,
        data.transcript, kind, `बही में दर्ज हो गया। ${entry.customer} ${balance}`,
        `Saved ${spokenAmount.format(entry.paise / 100)} rupees for ${entry.customer}. ${englishBalance}`,
        entry.recordings?.[0]?.id ?? null);
    } else if (kind === "removed") {
      const removed = data.result.entry;
      reply = show("entryRemovedVoice", removed, data.transcript, kind,
        "पिछली एंट्री हटा दी।", `Removed the last entry for ${removed.customer}.`);
    } else if (kind === "cancelled") {
      reply = show("cancelled", {}, data.transcript, kind, "लेन-देन रद्द कर दिया गया।");
    } else if (kind === "balance") {
      if (!known) {
        reply = show("noConfirmedEntries", { customer }, data.transcript, kind,
          `${customer} का कोई लेन-देन बही में दर्ज नहीं है।`);
      } else if (paise === 0) {
        reply = show("customerBalance", { customer, balance: paise }, data.transcript, kind, `${customer} का हिसाब बराबर है।`,
          `${customer}'s balance is settled.`);
      } else {
        const amount = spokenAmount.format(Math.abs(paise) / 100);
        const label = paise < 0 ? "advance" : "outstanding";
        const spoken = paise < 0 ? "अग्रिम है" : "बाकी है";
        reply = show("customerBalance", { customer, balance: paise }, data.transcript, kind,
          `${customer} के ${amount} रुपये ${spoken}।`, `${customer} has ${amount} rupees ${label}.`);
      }
    }
  } catch (error) {
    showError("commandFailed", error);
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
    phase = "generatingReply";
    publish();
    if (!await playReply(reply, session) && conversation === session) {
      speakerWarning = true;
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
      showError("noSpeech");
      stopConversation();
    },
    async onComplete(blob) {
      if (!blob) {
        showError("unreadableRecording");
        stopConversation();
        return;
      }
      session.stream.getTracks().forEach((track) => track.stop());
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
        showError("conversationFailed");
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
      throw uiError("unsupportedMicrophone");
    }
    const context = new AudioContext();
    session = { context, stop: new AbortController() };
    conversation = session;
    phase = "opening";
    speakerWarning = false;
    commandError = null;
    publish();
    // Some browsers populate their voice list asynchronously after the first request.
    window.speechSynthesis?.getVoices();
    const ready = context.resume().then(() => true, () => false);
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true } });
    if (conversation !== session) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    session.stream = stream;
    if (!await ready) throw uiError("audioFailed");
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
    showError(error.name === "NotAllowedError" ? "micPermission" : "micFailed", error);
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
    showError("connectionFailed");
  }
  publish();
}

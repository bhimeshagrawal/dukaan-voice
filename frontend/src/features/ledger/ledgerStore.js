import { playAudio, playBrowserSpeech } from "../voice/playback.js";
import { clipPayload, encodeWav, recordTurn } from "../voice/recording.js";
import { languages, translate, uiError } from "../../i18n/messages.js";
import { billMessage, commandMessage, customerName, itemCount, lineDetail, lineName } from "./format.js";
import { requestLedger, requestRecording, requestSpeech, requestVoiceCommand } from "./ledgerApi.js";

const spokenAmount = new Intl.NumberFormat("hi-IN-u-nu-latn");
const hindi = (key) => translate("hi", key);

let draft = null;
let entries = [];
let balances = [];
let prices = [];
let stock = [];
let ledgerReady = false;
let phase = "loading";
let conversation = null;
let speakerWarning = false;
let playing = null;

let response = null;
let savedEntry = null;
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
    phase, ledgerReady, draft, entries, balances, prices, stock, response, savedEntry, commandError, playingId: playing?.id ?? null,
    conversationActive: Boolean(conversation), speakerWarning,
  };
  for (const listener of listeners) listener();
}

publish();

async function playReply(reply, session) {
  const { context, stop: { signal } } = session;
  const language = session.language ?? session.preferredLanguage;
  const t = (key, values) => translate(language, key, values);
  let text = reply[language] ?? commandMessage(t, language, reply);
  if (!reply[language] && reply.messageKey === "confirmWhatsAppNumber") {
    text = t(reply.messageKey, {
      customer: customerName(t, language, reply.values.customer),
      phone: spokenDigits(reply.values.phone),
    });
  }
  if (!reply[language] && reply.items?.length) {
    const items = reply.items.length > 3 ? itemCount(t, language, reply.items.length) : reply.items.map(
      (line) => [lineName(t, language, line.name), lineDetail(t, language, line)].filter(Boolean).join(" "),
    ).join(", ");
    text = `${items}. ${text}`;
  }
  if (reply.billWasSaved) text = `${t("entryAdded")}. ${text}`;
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
  if (kind === "saved") savedEntry = values;
  return hindi ? { hi: hindi, en: english ?? commandMessage((key, params) => translate("en", key, params), "en", response),
    messageKey, values, items: kind === "draft" ? values.items?.filter((line) => line.name !== "Round-off") : undefined } : null;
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
  const hindiKind = cash ? "नकद" : "उधार";
  const englishKind = cash ? "cash sale" : "on credit";
  const hindiCustomer = customerName(hindi, "hi", draft.customer);
  if (lines.length > 3) {
    return [`${hindiCustomer}, ${lines.length} चीज़ें, कुल ${total} रुपये ${hindiKind}। क्या यह सही है?`,
      `${draft.customer}, ${lines.length} items, total ${total} rupees ${englishKind}. Is that correct?`];
  }
  const part = (line, index) => [line.quantity == null ? "" : `${Number(line.quantity.toFixed(3))} ${spokenUnits[line.unit][index]}`,
    index === 0 ? lineName(hindi, "hi", line.name) : line.name,
    spokenAmount.format(line.paise / 100)].filter(Boolean).join(" ");
  return [`${hindiCustomer}। ${lines.map((line) => part(line, 0)).join(", ")}। कुल ${total} रुपये ${hindiKind}। क्या यह सही है?`,
    `${draft.customer}: ${lines.map((line) => part(line, 1)).join(", ")}. Total ${total} rupees ${englishKind}. Is that correct?`];
}

// Digits one at a time, in two groups, so the shopkeeper can check every digit by ear.
function spokenDigits(phone) {
  const digits = String(phone).replace(/\D/g, "").replace(/^91(?=\d{10}$)/, "");
  return [digits.slice(0, 5), digits.slice(5)].filter(Boolean).map((group) => group.split("").join(" ")).join(", ");
}

// Voice WhatsApp sharing: open the customer's bill in the shopkeeper's WhatsApp, ready to send.
function openWhatsApp(result, language, transcript = "", readAloud = false) {
  const entry = entries.find(({ id, removed_at }) => id === result.entry_id && !removed_at);
  if (!entry || !/^[1-9][0-9]{6,14}$/.test(result.phone)) {
    return show("billShareUnavailable", {}, transcript, "error",
      readAloud ? hindi("billShareUnavailable") : "");
  }
  const t = (key, values) => translate(language, key, values);
  const url = new URL("https://wa.me");
  url.pathname = result.phone;
  url.searchParams.set("text", billMessage(t, language, entry, result.remember));
  // Give the read-out a moment, then hand over to WhatsApp in this tab (no pop-up blocker).
  setTimeout(() => {
    if (entries.some(({ id, removed_at }) => id === entry.id && !removed_at)) window.location.assign(url.href);
  }, 900);
  return show("openingWhatsApp", { customer: entry.customer }, transcript, "share",
    readAloud ? "WhatsApp खोल रहे हैं।" : "", "Opening WhatsApp.");
}

function showDraft(transcript = "", readAloud = false) {
  if (draft.kind === "inventory") {
    const key = draft.correcting ? "repeatInventory" : "confirmInventory";
    return show(key, { items: draft.items }, transcript, "draft",
      readAloud ? hindi(key) : "", translate("en", key));
  }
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
      readAloud ? `${lineName(hindi, "hi", draft.customer)} का दाम ${amount} रुपये ${spokenUnits[draft.unit]?.[0] || "एक"}। क्या यह सही है?` : "",
      `Set the rate of ${draft.customer} to ${amount} rupees per ${translate("en", draft.unit)}. Is that correct?`);
  }
  if (draft.items) {
    if (draft.pricingItem) {
      return show("askRate", { item: draft.pricingItem }, transcript, "draft",
        readAloud ? `${lineName(hindi, "hi", draft.pricingItem)} का दाम क्या है?` : "", `What is the rate of ${draft.pricingItem}?`);
    }
    if (draft.correcting) {
      return show("correctBill", {}, transcript, "draft",
        readAloud ? "क्या बदलना है, बताइए।" : "", "What should I change?");
    }
    const [hindiReply, english] = spokenBill();
    return show("confirmEntry", { ...draft, entryKind: draft.kind === "cash_sale" ? "cash_sale" : "credit" }, transcript, "draft",
      readAloud ? hindiReply : "", english);
  }
  if (draft.correcting) {
    return show("correctEntry", {}, transcript, "draft",
      readAloud ? "सही रकम या ग्राहक का नाम बताइए।" : "");
  }
  const kind = draft.kind === "credit" ? "credit sale" : "payment received";
  const spokenKind = draft.kind === "credit" ? "उधार दिया" : "भुगतान मिला";
  const amount = spokenAmount.format(draft.paise / 100);
  return show("confirmEntry", { ...draft, entryKind: draft.kind }, transcript, "draft",
    readAloud ? `${customerName(hindi, "hi", draft.customer)}। ${amount} रुपये ${spokenKind}। क्या यह सही है?` : "",
    `${draft.customer}, ${kind} for ${amount} rupees. Is that correct?`);
}

function setReplyLanguage(session, language) {
  if (session && !session.language && Object.hasOwn(languages, language)) session.language = language;
}

async function loadLedger() {
  adoptLedger(await requestLedger("/api/ledger"));
}

function adoptLedger(data) {
  draft = data.draft;
  entries = data.entries;
  balances = data.balances;
  prices = data.prices ?? [];
  stock = data.stock ?? [];
  if (savedEntry && entries.some((entry) => entry.id === savedEntry.id && entry.removed_at)) savedEntry = null;
  const sharedEntryId = data.result?.saved?.entry_id;
  if (sharedEntryId) savedEntry = entries.find(({ id, removed_at }) => id === sharedEntryId && !removed_at) ?? null;
}

function stopRecordingPlayback() {
  if (!playing) return;
  const { stop, context } = playing;
  playing = null;
  stop.abort();
  if (context) void context.close().catch(() => {});
  publish();
}

export async function playRecording(id) {
  const same = playing?.id === id;
  stopRecordingPlayback();
  if (same) return;

  const playback = { id, stop: new AbortController(), context: null };
  const { signal } = playback.stop;
  playing = playback;
  if (["playbackFailed", "recordingUnavailable"].includes(commandError?.messageKey)) commandError = null;
  try {
    // Resume during the tap, before waiting for the authenticated download.
    const context = playback.context = new AudioContext();
    const ready = context.resume();
    publish();
    const [, bytes] = await Promise.all([ready, requestRecording(id, signal)]);
    if (signal.aborted) return;
    if (!await playAudio(context, bytes, signal) && !signal.aborted) showError("playbackFailed");
  } catch (error) {
    if (!signal.aborted) showError("playbackFailed", error);
  } finally {
    if (playing === playback) stopRecordingPlayback();
  }
}

// Tap "Remove" on an entry: it is struck through and stops counting in balances (spec 02).
export async function removeEntry(entry, t, language, confirm = true) {
  if (phase === "generatingReply" || phase === "speaking") stopConversation();
  if (phase !== "idle") return;
  const message = commandMessage(t, language, { messageKey: "confirmRemoval", values: { ...entry, entryKind: entry.kind } });
  if (confirm && !window.confirm(message)) return;
  phase = "savingEntry";
  publish();
  try {
    const data = await requestLedger(`/api/entries/${entry.id}/remove`, { payload: {} });
    adoptLedger(data);
    show("entryRemoved", data.result.entry, "", "removed");
    commandError = null;
  } catch (error) {
    showError("removeFailed", error);
  }
  phase = "idle";
  publish();
}

export async function submitTypedAction(path, payload, language = "en") {
  if (phase === "generatingReply" || phase === "speaking") stopConversation();
  if (phase !== "idle") return false;
  phase = "savingEntry";
  commandError = null;
  publish();
  try {
    const data = await requestLedger(path, { payload });
    adoptLedger(data);
    const { kind, entry_id: entryId } = data.result;
    if (draft) {
      showDraft();
    } else if (kind === "share") {
      openWhatsApp(data.result, language);
    } else if (kind === "phone_saved") {
      show("whatsAppNumberUpdated", { customer: data.result.customer, phone: data.result.phone }, "", kind);
    } else if (kind === "saved") {
      const entry = entries.find(({ id }) => id === entryId);
      if (entry && !entry.removed_at) {
        show(entry.kind === "cash_sale" ? "cashSaved" : "entrySaved", entry, "", kind, "", undefined,
          entry.recordings?.at(-1)?.id ?? null);
      } else {
        show("previouslySaved", {}, "", "ok");
      }
    } else if (kind === "rate_saved") {
      show("rateSaved", data.result, "", kind);
    } else if (kind === "inventory_saved") {
      show("inventorySaved", data.result, "", kind);
    } else {
      show("cancelled", {}, "", kind);
    }
    return true;
  } catch (error) {
    showError("typedEntryFailed", error);
    if (["draftChanged", "resolveDraftFirst"].includes(error.messageKey)) {
      try {
        await loadLedger();
        if (draft) showDraft();
        else response = null;
      } catch { /* Keep the last available ledger. */ }
    }
    return false;
  } finally {
    phase = "idle";
    publish();
  }
}

async function submit(audio, session, clip = null) {
  phase = "processing";
  commandError = null;
  if (!draft) response = null;
  publish();
  let reply;
  try {
    const data = await requestVoiceCommand({ audio, clip, draftId: draft?.id ?? null });
    setReplyLanguage(session, data.language);
    adoptLedger(data);
    const { kind, customer, paise, known, entry_id: entryId } = data.result;
    const entry = kind === "saved" ? entries.find(({ id }) => id === entryId) : null;
    if (draft) {
      reply = showDraft(data.transcript, true);
      if (reply && data.result.saved) reply.billWasSaved = true;
    } else if (kind === "share") {
      reply = openWhatsApp(data.result, session.preferredLanguage, data.transcript, true);
    } else if (kind === "phone_saved") {
      reply = show("whatsAppNumberUpdated", { customer: data.result.customer, phone: data.result.phone }, data.transcript,
        kind, "नंबर सेव हो गया।", "Number saved.");
    } else if (kind === "inventory_saved") {
      reply = show("inventorySaved", data.result, data.transcript, kind, hindi("inventorySaved"));
    } else if (kind === "rate_saved") {
      const { item, unit } = data.result;
      reply = show("rateSaved", { item, paise, unit }, data.transcript, kind,
        `${lineName(hindi, "hi", item)} का दाम दर्ज हो गया।`,
        `Saved the rate for ${item}.`);
    } else if (entry?.kind === "cash_sale" && !entry.removed_at) {
      reply = show("cashSaved", entry, data.transcript, kind,
        "नकद बिक्री दर्ज हो गई।", `Saved a cash sale of ${spokenAmount.format(entry.paise / 100)} rupees.`,
        entry.recordings?.[0]?.id ?? null);
    } else if (entry && !entry.removed_at) {
      // "… le gaya, par 200 hi diye": the bill and the part payment were both saved; say what is still due.
      const partPayment = data.result.payment;
      const paidEntry = partPayment ? entries.find(({ id }) => id === partPayment.entry_id) : null;
      const due = paidEntry ? paidEntry.balance : entry.balance;
      const amount = spokenAmount.format(Math.abs(due) / 100);
      const balance = due > 0 ? `के ${amount} रुपये बाकी हैं।` :
        due < 0 ? `के ${amount} रुपये अग्रिम हैं।` : "का हिसाब बराबर है।";
      const englishBalance = due > 0 ? `${amount} rupees are outstanding.` :
        due < 0 ? `${amount} rupees were paid in advance.` : "The balance is settled.";
      const paid = partPayment ? spokenAmount.format(partPayment.paise / 100) : "";
      reply = show("entrySaved", { ...entry, balance: due },
        data.transcript, kind,
        `बही में दर्ज हो गया। ${paid ? `${paid} रुपये जमा हुए। ` : ""}${customerName(hindi, "hi", entry.customer)} ${balance}`,
        `Saved ${spokenAmount.format(entry.paise / 100)} rupees for ${entry.customer}. ${paid ? `${paid} rupees paid now. ` : ""}${englishBalance}`,
        entry.recordings?.[0]?.id ?? null);
    } else if (kind === "saved") {
      reply = show("previouslySaved", {}, data.transcript, "ok");
    } else if (kind === "removed") {
      const removed = data.result.entry;
      reply = show("entryRemovedVoice", removed, data.transcript, kind,
        "पिछली एंट्री हटा दी।", `Removed the last entry for ${removed.customer}.`);
    } else if (kind === "cancelled") {
      reply = show("cancelled", {}, data.transcript, kind, "लेन-देन रद्द कर दिया गया।");
    } else if (kind === "balance") {
      const hindiCustomer = customerName(hindi, "hi", customer);
      if (!known) {
        reply = show("noConfirmedEntries", { customer }, data.transcript, kind,
          `${hindiCustomer} का कोई लेन-देन बही में दर्ज नहीं है।`);
      } else if (paise === 0) {
        reply = show("customerBalance", { customer, balance: paise }, data.transcript, kind, `${hindiCustomer} का हिसाब बराबर है।`,
          `${customer}'s balance is settled.`);
      } else {
        const amount = spokenAmount.format(Math.abs(paise) / 100);
        const label = paise < 0 ? "advance" : "outstanding";
        const spoken = paise < 0 ? "अग्रिम है" : "बाकी है";
        reply = show("customerBalance", { customer, balance: paise }, data.transcript, kind,
          `${hindiCustomer} के ${amount} रुपये ${spoken}।`, `${customer} has ${amount} rupees ${label}.`);
      }
    }
  } catch (error) {
    showError("commandFailed", error);
    setReplyLanguage(session, error.language);
    reply = { hi: "कृपया अपनी बात फिर से कहिए।", en: error.message, messageKey: "commandFailed" };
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

export function stopListening() {
  if (phase === "opening" || phase === "recording") stopConversation();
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

export async function toggleConversation(preferredLanguage = "hi") {
  if (conversation && phase === "recording") return conversation.turn?.finish();
  if (conversation) return stopConversation();
  if (phase !== "idle" || !ledgerReady) return;
  let session;
  try {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder || !window.AudioContext) {
      throw uiError("unsupportedMicrophone");
    }
    const context = new AudioContext();
    session = { context, preferredLanguage, stop: new AbortController() };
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

window.addEventListener("pagehide", () => {
  stopConversation();
  stopRecordingPlayback();
});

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

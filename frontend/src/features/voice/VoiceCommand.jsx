import { useLayoutEffect, useRef } from "react";
import { useLanguage, VoiceExample } from "../../i18n/LanguageProvider.jsx";
import BillShare from "../ledger/BillShare.jsx";
import { commandMessage, lineDetail, lineName, money } from "../ledger/format.js";
import { connectLedger, playRecording, toggleConversation } from "../ledger/ledgerStore.js";
import Microphone from "./Microphone.jsx";

const activePhases = new Set(["loading", "opening", "recording", "preparing", "processing", "generatingReply", "speaking"]);

// Itemized read-back (BILL-14). The line asking for a rate is highlighted.
function BillTable({ draft }) {
  const { t } = useLanguage();
  return (
    <table className="bill">
      <tbody>
        {draft.items.map((line, index) => (
          <tr key={`${line.name}-${index}`} className={draft.pricing === index ? "asking" : undefined}>
            <th scope="row">{lineName(t, line.name)}</th>
            <td>{lineDetail(t, line)}</td>
            <td>{line.paise == null ? t("rateQuestion") : money(line.paise)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot><tr><th scope="row" colSpan="2">{t("total")}</th><td>{money(draft.paise)}</td></tr></tfoot>
    </table>
  );
}

export function PlayButton({ id, playingId, label = "hearRecording" }) {
  const { t } = useLanguage();
  const playing = playingId === id;
  return (
    <button type="button" className="play" aria-pressed={playing} onClick={() => void playRecording(id)}>
      <span aria-hidden="true">{playing ? "■" : "▶"}</span> {t(playing ? "stop" : label)}
    </button>
  );
}

function CommandResponse({ result, error = false, draft = null, playingId = null, savedEntry }) {
  const { language, t } = useLanguage();
  // On the read-back, replay the latest thing said for this entry before confirming (REC-7).
  const latest = error ? null : result?.kind === "draft" ? draft?.recordings?.at(-1) : result?.recordingId;
  const showEnglishError = language === "en" && ["commandFailed", "removeFailed"].includes(result?.messageKey);
  const message = result && ((showEnglishError && result.detail) || commandMessage(t, result));
  return (
    <div className="response" data-kind={result?.kind} hidden={!result}>
      <strong role={error ? "alert" : "status"}>{message}</strong>
      {!error && result?.kind === "draft" && draft?.items ? <BillTable draft={draft} /> : null}
      {result?.transcript ? <span>{t("heard", { transcript: result.transcript })}</span> : null}
      <div className="entry-actions" hidden={!latest && !savedEntry}>
        {latest ? <PlayButton id={latest} playingId={playingId} /> : null}
        <BillShare entry={savedEntry} />
      </div>
      {savedEntry && savedEntry.kind !== "payment" && !savedEntry.removed_at ? (
        <small className="share-hint">{t("voiceShareHint", { customer: savedEntry.customer })}</small>
      ) : null}
    </div>
  );
}

export default function VoiceCommand({ state, visible, busy }) {
  const { language, t } = useLanguage();
  const { phase, draft, conversationActive, speakerWarning, response, commandError } = state;
  const savedEntry = response?.kind === "saved" ? state.entries.find((entry) => entry.id === response.values.id) : null;
  const offline = phase === "offline";
  const panel = useRef(null);
  const restoreFocus = useRef(false);
  const instruction = activePhases.has(phase) ? t(phase) : speakerWarning ? t("speakerWarning") :
    draft?.pricingItem ? t("sayRate", { item: draft.pricingItem }) :
      t(draft ? "replyToDraft" : "sayCommand");
  const showExample = (language === "hi" || language === "en") && phase === "idle" && !draft && !speakerWarning && !response && !commandError;

  useLayoutEffect(() => {
    if (!restoreFocus.current || (busy && !offline)) return;
    if (document.activeElement === document.body) panel.current.querySelector(offline ? "#retry" : "#mic")?.focus();
    restoreFocus.current = false;
  }, [busy, offline]);

  function retry(event) {
    restoreFocus.current = document.activeElement === event.currentTarget;
    void connectLedger();
  }

  return (
    <section className="panel command" aria-labelledby="voice-heading" ref={panel}>
      <h2 id="voice-heading">{t("voiceCommand")}</h2>
      <div className="command-controls">
        {visible ? <Microphone active={conversationActive} recording={phase === "recording"} busy={busy} hasDraft={Boolean(draft)} onToggle={toggleConversation} /> : null}
        <p id="instruction" className="instruction" role="status"
          hidden={offline}>
          {instruction}
        </p>
        {showExample ? <p className="command-example"><VoiceExample /></p> : null}
        <CommandResponse result={response} draft={draft} playingId={state.playingId} savedEntry={savedEntry} />
        <CommandResponse result={commandError} error />
        {offline ? <button id="retry" className="action primary" type="button" onClick={retry}>{t("retry")}</button> : null}
      </div>
    </section>
  );
}

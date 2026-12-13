import { useLayoutEffect, useRef } from "react";
import { useLanguage, VoiceExample } from "../../i18n/LanguageProvider.jsx";
import BillShare from "../ledger/BillShare.jsx";
import { balanceText, commandMessage, customerName, lineDetail, lineName, money } from "../ledger/format.js";
import { connectLedger, playRecording, submitTypedAction, toggleConversation } from "../ledger/ledgerStore.js";
import Microphone from "./Microphone.jsx";

const activePhases = new Set(["loading", "opening", "recording", "preparing", "processing", "generatingReply", "speaking", "savingEntry"]);

// Itemized read-back (BILL-14). The line asking for a rate is highlighted.
function BillTable({ draft }) {
  const { language, t } = useLanguage();
  return (
    <table className="bill">
      <tbody>
        {draft.items.map((line, index) => (
          <tr key={`${line.name}-${index}`} className={draft.pricing === index ? "asking" : undefined}>
            <th scope="row">{lineName(t, language, line.name)}</th>
            <td>{lineDetail(t, language, line)}</td>
            {draft.kind !== "inventory" && <td>{line.paise == null ? t("rateQuestion") : money(language, line.paise)}</td>}
          </tr>
        ))}
      </tbody>
      {draft.kind !== "inventory" && <tfoot><tr><th scope="row" colSpan="2">{t("total")}</th><td>{money(language, draft.paise)}</td></tr></tfoot>}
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

function CommandResponse({ result, error = false, draft = null, playingId = null }) {
  const { language, t } = useLanguage();
  // On the read-back, replay the latest thing said for this entry before confirming (REC-7).
  const latest = error ? null : result?.kind === "draft" ? draft?.recordings?.at(-1) : result?.recordingId;
  const showEnglishError = language === "en" && ["commandFailed", "removeFailed"].includes(result?.messageKey);
  const message = result && ((showEnglishError && result.detail) || commandMessage(t, language, result));
  const removedBalance = result?.kind === "removed" ? result.values.balance : null;
  return (
    <div className="response" data-kind={result?.kind ?? (error ? "error" : undefined)} hidden={!result}>
      <div className="response-text" role={error ? "alert" : "status"}>
        <strong>{message}</strong>
        {removedBalance != null && <span>{t("entryBalance", { balance: balanceText(t, language, removedBalance) })}</span>}
        {!error && result?.kind === "draft" && draft?.items && <BillTable draft={draft} />}
        {result?.kind === "inventory_saved" && <BillTable draft={{ kind: "inventory", items: result.values.items }} />}
        {result?.transcript ? <span>{t("heard", { transcript: result.transcript })}</span> : null}
      </div>
      {latest && <div className="entry-actions">
        <PlayButton id={latest} playingId={playingId} />
      </div>}
    </div>
  );
}

function ManualEntry({ busy, balances }) {
  const { language, t } = useLanguage();
  const previous = useRef(null);
  async function save(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    const key = JSON.stringify(fields);
    if (previous.current?.key !== key) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      const id = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
      previous.current = { key, id };
    }
    if (await submitTypedAction("/api/entries/manual", { ...fields, id: previous.current.id })) {
      previous.current = null;
      form.reset();
      const disclosure = form.closest("details");
      disclosure.querySelector("summary").focus();
      disclosure.open = false;
    }
  }
  return (
    <details className="manual-entry">
      <summary>{t("enterManually")}</summary>
      <form onSubmit={save}>
        <fieldset disabled={busy}>
          <label className="field-stack">{t("entryType")}
            <select name="kind" defaultValue="credit">
              <option value="credit">{t("credit")}</option>
              <option value="payment">{t("payment")}</option>
            </select>
          </label>
          <label className="field-stack">{t("customerName")}
            <input name="customer" list="ledger-customers" required maxLength={64} />
            <datalist id="ledger-customers">
              {balances.map(({ customer, latest }) => (
                <option key={latest} value={customer} label={customerName(t, language, customer)} />
              ))}
            </datalist>
          </label>
          <label className="field-stack">{t("amountRupees")}
            <input name="amount" type="number" inputMode="decimal" min="0.01" max="100000000" step="0.01" required />
          </label>
          <button type="submit" className="action">{t("saveEntry")}</button>
        </fieldset>
      </form>
    </details>
  );
}

export default function VoiceCommand({ heading, state, visible, busy }) {
  const { language, t } = useLanguage();
  const { phase, draft, conversationActive, speakerWarning, response, commandError } = state;
  const inlineResponse = response?.kind === "saved" ? null : response;
  const savedBill = response?.kind === "saved" ? state.entries.find(({ id, kind, removed_at }) =>
    id === response.values.id && !removed_at && ["credit", "cash_sale"].includes(kind)) : null;
  const offline = phase === "offline";
  const panel = useRef(null);
  const restoreFocus = useRef(false);
  const showSpeakerWarning = speakerWarning && response?.kind !== "saved";
  const instruction = activePhases.has(phase) ? t(phase) : showSpeakerWarning ? t("speakerWarning") :
    draft?.pricingItem ? t("sayRate", { item: lineName(t, language, draft.pricingItem) }) :
      t(draft ? "replyToDraft" : "sayCommand");
  const showExample = phase === "idle" && !draft && !showSpeakerWarning && !inlineResponse && !commandError && !savedBill;
  const actionAvailable = phase === "idle" || phase === "generatingReply" || phase === "speaking";
  const micUnavailable = ["micPermission", "unsupportedMicrophone", "micFailed"].includes(commandError?.messageKey);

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
    <section className="command" aria-labelledby="workspace-heading" ref={panel}>
      {heading}
      {visible ? <Microphone active={conversationActive} phase={phase} busy={busy}
        hasDraft={Boolean(draft)} onToggle={() => void toggleConversation(language)} /> : null}
      <div className="command-details">
        <p id="instruction" className="instruction" role="status"
          hidden={offline}>
          {instruction}
        </p>
        {showExample ? <p className="command-example"><VoiceExample /></p> : null}
        <CommandResponse result={inlineResponse} draft={draft} playingId={state.playingId} />
        {savedBill && <div>
          <div className="entry-actions">
            {response.recordingId && <PlayButton id={response.recordingId} playingId={state.playingId} />}
            <BillShare entry={savedBill} />
          </div>
          <small className="share-hint">{t("voiceShareHint", { customer: customerName(t, language, savedBill.customer) })}</small>
        </div>}
        {visible && draft && <div className="draft-actions">
          {draft.kind !== "phone" && !draft.pricingItem && !draft.correcting && <button className="action" type="button" disabled={!actionAvailable}
            onClick={() => void submitTypedAction("/api/draft/decision", { draftId: draft.id, decision: "yes" }, language)}>{t("saveEntry")}</button>}
          <button className="action action--quiet" type="button" disabled={!actionAvailable}
            onClick={() => void submitTypedAction("/api/draft/decision", { draftId: draft.id, decision: "cancel" })}>{t("discardDraft")}</button>
        </div>}
        <CommandResponse result={commandError} error />
        {micUnavailable && commandError.messageKey === "micPermission" && <p className="instruction">{t("micPermissionHelp")}</p>}
        {visible && !draft && <ManualEntry busy={busy} balances={state.balances} />}
        {offline ? <button id="retry" className="action primary" type="button" onClick={retry}>{t("retry")}</button> : null}
      </div>
    </section>
  );
}

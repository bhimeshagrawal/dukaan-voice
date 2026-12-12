import { useLayoutEffect, useRef } from "react";
import { lineDetail, money } from "../ledger/format.js";
import { connectLedger, playRecording, toggleConversation } from "../ledger/ledgerStore.js";
import Microphone from "./Microphone.jsx";

const phaseMessages = {
  loading: "Connecting to your ledger…",
  opening: "Opening the microphone…",
  recording: "Listening… tap again when you're done",
  preparing: "Preparing your recording…",
  processing: "Processing your voice command…",
  generatingReply: "Preparing the spoken reply…",
  speaking: "Speaking… wait for your turn",
};

// Itemized read-back (BILL-14). The line asking for a rate is highlighted.
function BillTable({ draft }) {
  return (
    <table className="bill">
      <tbody>
        {draft.items.map((line, index) => (
          <tr key={`${line.name}-${index}`} className={draft.pricing === index ? "asking" : undefined}>
            <th scope="row">{line.name}</th>
            <td>{lineDetail(line)}</td>
            <td>{line.paise == null ? "Rate?" : money(line.paise)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot><tr><th scope="row" colSpan="2">Total</th><td>{money(draft.paise)}</td></tr></tfoot>
    </table>
  );
}

export function PlayButton({ id, playingId, label = "Hear what you said" }) {
  const playing = playingId === id;
  return (
    <button type="button" className="play" aria-pressed={playing} onClick={() => void playRecording(id)}>
      <span aria-hidden="true">{playing ? "■" : "▶"}</span> {playing ? "Stop" : label}
    </button>
  );
}

function CommandResponse({ result, error = false, draft = null, playingId = null }) {
  // On the read-back, replay the latest thing said for this entry before confirming (REC-7).
  const latest = error ? null : result?.kind === "draft" ? draft?.recordings?.at(-1) : result?.recordingId;
  return (
    <div className="response" role={error ? "alert" : "status"} data-kind={result?.kind} hidden={!result}>
      <strong>{result?.message}</strong>
      {!error && result?.kind === "draft" && draft?.items ? <BillTable draft={draft} /> : null}
      {result?.transcript ? <span>Heard “{result.transcript}”</span> : null}
      {latest ? <PlayButton id={latest} playingId={playingId} /> : null}
    </div>
  );
}

export default function VoiceCommand({ state, visible, busy }) {
  const { phase, draft, conversationActive, speakerWarning, response, commandError } = state;
  const offline = phase === "offline";
  const panel = useRef(null);
  const restoreFocus = useRef(false);
  const instruction = phaseMessages[phase] ?? (speakerWarning ||
    (draft?.pricingItem ? `Tap and say the rate of ${draft.pricingItem}.` :
      draft ? "Tap and reply to the pending entry." :
        "Say a sale, payment, or balance question."));
  const showExample = phase === "idle" && !draft && !speakerWarning && !response && !commandError;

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
      <h2 id="voice-heading">Voice command</h2>
      <div className="command-controls">
        {visible ? <Microphone active={conversationActive} recording={phase === "recording"} busy={busy} hasDraft={Boolean(draft)} onToggle={toggleConversation} /> : null}
        <p id="instruction" className="instruction" role="status"
          hidden={offline}>
          {instruction}
        </p>
        {showExample ? <p className="command-example" lang="hi-Latn">“Ramesh ne ₹250 ka udhaar liya.”</p> : null}
        <CommandResponse result={response} draft={draft} playingId={state.playingId} />
        <CommandResponse result={commandError} error />
        {offline ? <button id="retry" className="action primary" type="button" onClick={retry}>Retry connection</button> : null}
      </div>
    </section>
  );
}

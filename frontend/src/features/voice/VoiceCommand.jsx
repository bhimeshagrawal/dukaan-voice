import { useLayoutEffect, useRef } from "react";
import { connectLedger, toggleConversation } from "../ledger/ledgerStore.js";
import Microphone from "./Microphone.jsx";

const phaseMessages = {
  loading: "Connecting to your ledger…",
  opening: "Opening the microphone…",
  recording: "Listening… speak, then pause",
  preparing: "Preparing your recording…",
  processing: "Processing your voice command…",
  speaking: "Speaking… wait for your turn",
};

function CommandResponse({ result, error = false }) {
  return (
    <div className="response" role={error ? "alert" : "status"} data-kind={result?.kind} hidden={!result}>
      <strong>{result?.message}</strong>
      {result?.transcript ? <span>Heard “{result.transcript}”</span> : null}
    </div>
  );
}

export default function VoiceCommand({ state, visible, busy }) {
  const { phase, draft, conversationActive, speakerWarning, response, commandError } = state;
  const offline = phase === "offline";
  const panel = useRef(null);
  const restoreFocus = useRef(false);
  const instruction = phaseMessages[phase] ?? (speakerWarning ||
    (draft ? "Reply to the pending entry, then pause." : "Speak in Hindi, Hinglish, or English, then pause."));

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
        {visible ? <Microphone active={conversationActive} busy={busy} hasDraft={Boolean(draft)} onToggle={toggleConversation} /> : null}
        <p id="instruction" className="instruction" role="status"
          hidden={offline}>
          {instruction}
        </p>
        <CommandResponse result={response} />
        <CommandResponse result={commandError} error />
        {offline ? <button id="retry" className="action primary" type="button" onClick={retry}>Retry connection</button> : null}
      </div>
    </section>
  );
}

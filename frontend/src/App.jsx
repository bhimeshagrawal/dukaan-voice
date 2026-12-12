import { useSyncExternalStore } from "react";
import AppHeader from "./components/AppHeader.jsx";
import LedgerActivity from "./features/ledger/LedgerActivity.jsx";
import { getSnapshot, subscribe } from "./features/ledger/ledgerStore.js";
import VoiceCommand from "./features/voice/VoiceCommand.jsx";

export default function App() {
  const state = useSyncExternalStore(subscribe, getSnapshot);
  const { ledgerReady, phase, balances, entries, prices } = state;
  const busy = phase !== "idle";
  const visible = ledgerReady && phase !== "loading";
  const connection = ledgerReady ? "ready" : phase === "loading" ? "connecting" : "offline";

  return (
    <>
      <AppHeader connection={connection} />
      <main className="workspace">
        <h1>Credit ledger</h1>
        <div className="columns">
          <VoiceCommand state={state} visible={visible} busy={busy} />
          <LedgerActivity balances={balances} entries={entries} prices={prices} visible={visible} offline={phase === "offline"}
            playingId={state.playingId} />
        </div>
      </main>
    </>
  );
}

import { useEffect, useSyncExternalStore } from "react";
import AppHeader from "./components/AppHeader.jsx";
import LedgerActivity from "./features/ledger/LedgerActivity.jsx";
import { setLedgerAccount } from "./features/ledger/ledgerApi.js";
import { connectLedger, getSnapshot, subscribe } from "./features/ledger/ledgerStore.js";
import VoiceCommand from "./features/voice/VoiceCommand.jsx";
import { useLanguage } from "./i18n/LanguageProvider.jsx";

export default function App({ account }) {
  const { id } = account;
  useEffect(() => {
    setLedgerAccount(id);
    void connectLedger();
  }, [id]);
  const { t } = useLanguage();
  const state = useSyncExternalStore(subscribe, getSnapshot);
  const { ledgerReady, phase, balances, entries, prices } = state;
  const busy = phase !== "idle";
  const visible = ledgerReady && phase !== "loading";
  const connection = ledgerReady ? "ready" : phase === "loading" ? "connecting" : "offline";

  return (
    <>
      <AppHeader connection={connection} accountId={id} />
      <main className="workspace">
        <h1>{t("ledgerTitle")}</h1>
        <div className="columns">
          <VoiceCommand state={state} visible={visible} busy={busy} />
          <LedgerActivity balances={balances} entries={entries} prices={prices} visible={visible} offline={phase === "offline"}
            playingId={state.playingId} />
        </div>
      </main>
    </>
  );
}

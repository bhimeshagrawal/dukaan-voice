import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import AppHeader from "./components/AppHeader.jsx";
import LedgerActivity from "./features/ledger/LedgerActivity.jsx";
import { setLedgerAccount } from "./features/ledger/ledgerApi.js";
import { connectLedger, getSnapshot, stopListening, subscribe } from "./features/ledger/ledgerStore.js";
import EntryToast from "./features/ledger/EntryToast.jsx";
import ItemRates from "./features/rates/ItemRates.jsx";
import VoiceCommand from "./features/voice/VoiceCommand.jsx";
import { useLanguage } from "./i18n/LanguageProvider.jsx";

const screens = [
  { path: "/voice", label: "voiceInput", title: "voiceInput", icon: "M9 10V5a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0ZM5 10a7 7 0 0 0 14 0m-7 7v4m-3 0h6" },
  { path: "/ledger", label: "ledger", title: "ledgerTitle", icon: "M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm3 5h6m-6 4h6m-6 4h4" },
  { path: "/rates", label: "rates", title: "itemRates", icon: "M3 3h8l10 10-8 8L3 11V3Zm4.5 4.5h.01" },
];

function currentScreen() {
  const path = window.location.pathname.replace(/\/$/, "");
  return screens.find((screen) => screen.path === path) ?? screens[1];
}

export default function App({ account }) {
  const { id } = account;
  const [screen, setScreen] = useState(currentScreen);
  const heading = useRef(null);
  const previousScreen = useRef(screen);

  useEffect(() => {
    setLedgerAccount(id);
    void connectLedger();
  }, [id]);

  useEffect(() => {
    function onPopState() {
      const next = currentScreen();
      if (next.path !== "/voice") stopListening();
      setScreen(next);
    }
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  function navigate(event, next) {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (next === screen) return;
    if (next.path !== "/voice") stopListening();
    window.history.pushState(null, "", next.path);
    setScreen(next);
  }

  useLayoutEffect(() => {
    if (previousScreen.current === screen) return;
    previousScreen.current = screen;
    window.scrollTo(0, 0);
    heading.current.focus({ preventScroll: true });
  }, [screen]);

  const { t } = useLanguage();
  const state = useSyncExternalStore(subscribe, getSnapshot);
  const { ledgerReady, phase, balances, entries, prices } = state;
  const busy = phase !== "idle";
  const visible = ledgerReady && phase !== "loading";
  const connection = ledgerReady ? "ready" : phase === "loading" ? "connecting" : "offline";
  const voice = screen.path === "/voice";
  const title = t(screen.title);
  useEffect(() => { document.title = `${title} | DukaanVoice`; }, [title]);
  const pageHeading = <h1 ref={heading} id="workspace-heading" tabIndex={-1}>{title}</h1>;

  return (
    <div className="workspace-shell">
      <AppHeader connection={connection} accountId={id} navigation={(
        <nav className="workspace-nav" aria-label={t("mainNav")}>
          {screens.map((tab) => (
            <a key={tab.path} href={tab.path} aria-current={screen === tab ? "page" : undefined}
              onClick={(event) => navigate(event, tab)}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
                strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={tab.icon} /></svg>
              {t(tab.label)}
            </a>
          ))}
        </nav>
      )} />
      <main className={voice ? "workspace workspace--voice" : "workspace"}>
        {!voice && pageHeading}
        <div className="voice-screen" hidden={!voice}>
          <VoiceCommand heading={voice ? pageHeading : null} state={state} visible={visible} busy={busy} />
        </div>
        <div hidden={screen.path !== "/ledger"}>
          <LedgerActivity balances={balances} entries={entries} visible={visible} offline={phase === "offline"}
            phase={phase} playingId={state.playingId} commandError={state.commandError} response={state.response} />
        </div>
        {screen.path === "/rates" && <ItemRates prices={prices} visible={visible} offline={phase === "offline"} />}
      </main>
      <div className="toast-region" aria-live="polite" aria-atomic="true">
        {state.savedEntry && <EntryToast key={state.savedEntry.id} entry={state.savedEntry} phase={phase} />}
      </div>
    </div>
  );
}

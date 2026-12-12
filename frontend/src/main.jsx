import { createRoot } from "react-dom/client";
import LandingPage from "./landing/LandingPage.jsx";
import { LanguageProvider } from "./i18n/LanguageProvider.jsx";
import "./styles.css";

const root = createRoot(document.getElementById("root"));

async function openLedger() {
  const [{ default: App }, { connectLedger }] = await Promise.all([
    import("./App.jsx"),
    import("./features/ledger/ledgerStore.js"),
  ]);
  root.render(<LanguageProvider ledger><App /></LanguageProvider>);
  void connectLedger();
}

if (window.location.pathname === "/ledger" || window.location.pathname === "/ledger/") {
  void openLedger();
} else {
  root.render(<LanguageProvider><LandingPage /></LanguageProvider>);
}

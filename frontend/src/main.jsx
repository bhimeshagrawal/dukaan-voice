import { createRoot } from "react-dom/client";
import LandingPage from "./landing/LandingPage.jsx";
import "./styles.css";

const root = createRoot(document.getElementById("root"));

async function openLedger() {
  document.title = "Credit ledger | DukaanVoice";
  const [{ default: App }, { connectLedger }] = await Promise.all([
    import("./App.jsx"),
    import("./features/ledger/ledgerStore.js"),
  ]);
  root.render(<App />);
  void connectLedger();
}

if (window.location.pathname === "/ledger" || window.location.pathname === "/ledger/") {
  void openLedger();
} else {
  root.render(<LandingPage />);
}

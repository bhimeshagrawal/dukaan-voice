import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import { connectLedger } from "./features/ledger/ledgerStore.js";
import "./styles.css";

createRoot(document.getElementById("root")).render(<App />);
void connectLedger();

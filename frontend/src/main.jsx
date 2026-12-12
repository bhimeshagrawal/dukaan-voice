import { useState } from "react";
import { createRoot } from "react-dom/client";
import AppHeader from "./components/AppHeader.jsx";
import { requestAccount } from "./features/auth/accountApi.js";
import LandingPage from "./landing/LandingPage.jsx";
import { LanguageProvider, useLanguage } from "./i18n/LanguageProvider.jsx";
import "./styles.css";

const root = createRoot(document.getElementById("root"));
const ledger = ["/ledger", "/ledger/"].includes(window.location.pathname);

function SessionError() {
  const { t } = useLanguage();
  return (
    <>
      <AppHeader />
      <main className="account-layout">
        <div className="account-card">
          <p role="alert">{t("accountConnectionFailed")}</p>
          <button className="action" type="button" onClick={() => window.location.reload()}>{t("retry")}</button>
        </div>
      </main>
    </>
  );
}

function Site({ initialAccount, authUnavailable, Workspace, AuthForm }) {
  const [account, setAccount] = useState(initialAccount);
  let page = <LandingPage />;
  if (ledger) {
    if (authUnavailable) page = <SessionError />;
    else if (account) page = <Workspace account={account} />;
    else page = <AuthForm onAuthenticated={setAccount} />;
  }
  return (
    <LanguageProvider ledger={ledger} account={account} onAccountChange={setAccount}>
      {page}
    </LanguageProvider>
  );
}

async function openSite() {
  const [session, app, auth] = await Promise.all([
    requestAccount("session").then((account) => ({ account }), () => null),
    ledger ? import("./App.jsx") : null,
    ledger ? import("./features/auth/AuthForm.jsx") : null,
  ]);
  root.render(<Site initialAccount={session?.account ?? null} authUnavailable={!session}
    Workspace={app?.default} AuthForm={auth?.default} />);
}

window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload();
});

void openSite();

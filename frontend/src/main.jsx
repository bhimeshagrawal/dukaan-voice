import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import AppHeader from "./components/AppHeader.jsx";
import { requestAccount } from "./features/auth/accountApi.js";
import LandingPage from "./landing/LandingPage.jsx";
import { LanguageProvider, useLanguage } from "./i18n/LanguageProvider.jsx";
import "./styles.css";
import "./glass.css";

const root = createRoot(document.getElementById("root"));
const workspace = /^\/(ledger|voice|rates)\/?$/.test(window.location.pathname);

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
  const guestChoseLanguage = useRef(false);
  useEffect(() => {
    if (workspace) return;
    let ignore = false;
    void requestAccount("session").then((current) => {
      if (!ignore && !guestChoseLanguage.current) setAccount(current);
    }, () => {});
    return () => { ignore = true; };
  }, []);
  let page = <LandingPage />;
  if (workspace) {
    if (authUnavailable) page = <SessionError />;
    else if (account) page = <Workspace account={account} />;
    else page = <AuthForm onAuthenticated={setAccount} />;
  }
  return (
    <LanguageProvider ledger={workspace} account={account} onAccountChange={setAccount}
      onGuestLanguageChange={() => { guestChoseLanguage.current = true; }}>
      {page}
    </LanguageProvider>
  );
}

async function openSite() {
  if (!workspace) {
    root.render(<Site initialAccount={null} />);
    return;
  }
  const [session, app, auth] = await Promise.all([
    requestAccount("session").then((account) => ({ account }), () => null),
    import("./App.jsx"),
    import("./features/auth/AuthForm.jsx"),
  ]);
  root.render(<Site initialAccount={session?.account ?? null} authUnavailable={!session}
    Workspace={app?.default} AuthForm={auth?.default} />);
}

window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload();
});

void openSite();

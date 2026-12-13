import { useId, useRef, useState } from "react";
import { useLanguage } from "../../i18n/LanguageProvider.jsx";
import { billMessage, customerName } from "./format.js";
import { requestLedger } from "./ledgerApi.js";

function WhatsAppIcon() {
  return (
    <svg className="whatsapp-icon" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
      <path fill="#25D366" d="M12 2a10 10 0 0 0-8.66 15l-1.3 4.76 4.88-1.28A10 10 0 1 0 12 2Z" />
      <path fill="#fff" d="M8.9 7.3c-.2-.45-.42-.46-.6-.47h-.52a1 1 0 0 0-.72.34 3 3 0 0 0-.95 2.24 5.2 5.2 0 0 0 1.1 2.77 11.6 11.6 0 0 0 4.85 4.27c2.4.94 2.9.75 3.41.7a2.87 2.87 0 0 0 1.93-1.36 2.4 2.4 0 0 0 .17-1.36c-.07-.12-.26-.19-.55-.33s-1.7-.84-1.97-.94-.45-.14-.65.14-.75.94-.92 1.13-.34.22-.63.07a7.9 7.9 0 0 1-2.32-1.43 8.7 8.7 0 0 1-1.6-2c-.17-.29 0-.44.12-.59.13-.13.29-.34.44-.5a2 2 0 0 0 .29-.49.53.53 0 0 0-.02-.5c-.07-.15-.64-1.57-.88-2.14Z" />
    </svg>
  );
}

export default function BillShare({ entry }) {
  if (!entry || entry.removed_at || !["credit", "cash_sale"].includes(entry.kind)) return null;
  return <WhatsAppAction key={entry.id} entry={entry} />;
}

function WhatsAppAction({ entry }) {
  const { language, t } = useLanguage();
  const dialog = useRef(null);
  const id = useId();
  const [remember, setRemember] = useState(true);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(null);

  async function share(payload) {
    setPending(true);
    setError(null);
    try {
      const { phone, remember } = await requestLedger(`/api/entries/${entry.id}/whatsapp`, { payload });
      if (!phone) {
        setRemember(remember);
        dialog.current?.showModal();
        return;
      }
      const url = new URL("https://wa.me");
      url.pathname = phone;
      url.searchParams.set("text", billMessage(t, language, entry, remember));
      // Navigate in this tab so the async number lookup doesn't trigger a pop-up blocker.
      window.location.assign(url.href);
      dialog.current?.close();
    } catch (error) {
      setError({ key: error.messageKey ?? "billShareFailed", inDialog: Object.hasOwn(payload, "phone") });
    } finally {
      setPending(false);
    }
  }

  function submit(event) {
    event.preventDefault();
    const phone = new FormData(event.currentTarget).get("phone").trim();
    if (!phone) {
      setError({ key: "whatsAppNumberRequired", inDialog: true });
      return;
    }
    void share({ phone });
  }

  function reset() {
    dialog.current?.querySelector("form").reset();
    setError(null);
  }

  return (
    <div className="bill-share">
      <button type="button" className="share" disabled={pending} onClick={() => void share({})}>
        <WhatsAppIcon />{t("shareOnWhatsApp")}
      </button>
      {error && !error.inDialog ? <small role="alert">{t(error.key)}</small> : null}
      <dialog className="share-dialog" ref={dialog} aria-labelledby={`${id}-title`}
        onCancel={(event) => { if (pending) event.preventDefault(); }} onClose={reset}>
        <form noValidate onSubmit={submit}>
          <h3 id={`${id}-title`}>{t("shareOnWhatsApp")}</h3>
          <label htmlFor={`${id}-phone`}>
            {remember ? t("whatsAppCustomerNumber", { customer: customerName(t, language, entry.customer) }) : t("whatsAppNumber")}
          </label>
          <input id={`${id}-phone`} name="phone" type="tel" autoComplete="off" maxLength={40}
            aria-describedby={`${id}-hint ${id}-storage`}
            aria-invalid={["whatsAppNumberRequired", "invalidWhatsAppNumber"].includes(error?.key)}
            required />
          <small id={`${id}-hint`}>{t("whatsAppNumberHint")}</small>
          <small id={`${id}-storage`}>{t(remember ? "whatsAppNumberSaved" : "whatsAppNumberNotSaved")}</small>
          {error?.inDialog ? <small role="alert">{t(error.key)}</small> : null}
          <div className="entry-actions">
            <button type="submit" className="action" disabled={pending}><WhatsAppIcon />{t("openWhatsApp")}</button>
            <button type="button" className="play" disabled={pending} onClick={() => dialog.current.close()}>{t("cancel")}</button>
          </div>
        </form>
      </dialog>
    </div>
  );
}

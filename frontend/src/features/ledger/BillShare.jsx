import { useId, useRef, useState } from "react";
import { useLanguage } from "../../i18n/LanguageProvider.jsx";
import { billMessage, customerName } from "./format.js";
import { requestLedger } from "./ledgerApi.js";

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
        {t("shareOnWhatsApp")}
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
            <button type="submit" className="action" disabled={pending}>{t("openWhatsApp")}</button>
            <button type="button" className="play" disabled={pending} onClick={() => dialog.current.close()}>{t("cancel")}</button>
          </div>
        </form>
      </dialog>
    </div>
  );
}

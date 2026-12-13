import { useLanguage } from "../../i18n/LanguageProvider.jsx";
import { formatNumber, lineName, rateText } from "../ledger/format.js";
import { connectLedger } from "../ledger/ledgerStore.js";

export default function ItemRates({ prices, stock, visible, offline }) {
  const { language, t } = useLanguage();

  return (
    <section className="item-rates" aria-labelledby="workspace-heading">
      {!visible && <p className="ledger-status" role="status">{t(offline ? "ledgerUnavailable" : "loadingLedger")}</p>}
      {offline && <button className="action ledger-retry" type="button" onClick={() => void connectLedger()}>{t("retry")}</button>}
      {visible && (prices.length ? (
        <ul className="rate-list" aria-label={t("itemRates")}>
          {prices.map(({ name, paise, unit }) => (
            <li key={name}>
              <strong><bdi>{lineName(t, language, name)}</bdi></strong>
              <span>{rateText(t, language, paise, unit)}</span>
            </li>
          ))}
        </ul>
      ) : <p className="ledger-status">{t("noItemRates")}</p>)}
      {visible && stock.length > 0 && (
        <>
          <h2>{t("stockReceived")}</h2>
          <ul className="rate-list" aria-label={t("stockReceived")}>
            {stock.map(({ name, unit, quantity }) => (
              <li key={`${name}-${unit}`}>
                <strong><bdi>{lineName(t, language, name)}</bdi></strong>
                <span>{formatNumber(language, quantity)} {t(unit)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

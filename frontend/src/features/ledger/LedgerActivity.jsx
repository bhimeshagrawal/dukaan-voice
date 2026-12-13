import { useLanguage } from "../../i18n/LanguageProvider.jsx";
import { balanceText, customerName, formatEntryTime, itemCount, kindLabel, lineDetail, lineName, money, rateText } from "./format.js";
import { PlayButton } from "../voice/VoiceCommand.jsx";
import BillShare from "./BillShare.jsx";
import { removeEntry } from "./ledgerStore.js";

function EmptyLedger() {
  const { t } = useLanguage();
  return (
    <div className="empty">
      <span className="empty-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none">
          <path d="M9 6h11M9 12h11M9 18h11" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          <path d="M4 6h.01M4 12h.01M4 18h.01" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
        </svg>
      </span>
      <strong>{t("noEntries")}</strong>
      <p>{t("emptyDescription")}</p>
    </div>
  );
}

function EntryItems({ items }) {
  const { t } = useLanguage();
  if (!items?.length) return null;
  return (
    <details>
      <summary>{t("showItems")}</summary>
      <ul className="entry-lines">
        {items.map((line, index) => <li key={index}>{lineName(t, line.name)} {lineDetail(t, line)} · {money(line.paise)}</li>)}
      </ul>
    </details>
  );
}

export default function LedgerActivity({ balances, entries, prices = [], visible, offline, playingId = null }) {
  const { language, t } = useLanguage();
  return (
    <section className="panel ledger" aria-labelledby="ledger-heading">
      <h2 id="ledger-heading">{t("ledgerActivity")}</h2>
      {!visible ? <p className="ledger-status" role="status">{t(offline ? "ledgerUnavailable" : "loadingLedger")}</p> : null}
      {visible && !entries.length ? <EmptyLedger /> : null}
      {visible && balances.length > 0 ? (
        <div className="ledger-group">
          <h3>{t("customerBalances")}</h3>
          <ul id="balances" aria-label={t("customerBalances")}>
            {balances.map(({ customer, paise, latest }) => (
              <li key={latest}>
                <strong>{customer}</strong>
                <strong className="balance-amount" data-state={paise > 0 ? "due" : paise < 0 ? "advance" : "settled"}>
                  {balanceText(t, paise)}
                </strong>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {visible && entries.length > 0 ? (
        <div className="ledger-group">
          <h3>{t("recentEntries")}</h3>
          <ul id="entries" aria-label={t("confirmedEntries")}>
            {entries.map((entry) => {
              const items = entry.items ?? [];
              const count = items.filter((line) => line.name !== "Round-off").length;
              const cash = entry.kind === "cash_sale";
              const removed = Boolean(entry.removed_at);
              return (
                <li key={entry.id} className={removed ? "removed" : undefined}>
                  <div>
                    <strong>{customerName(t, entry.customer)}</strong>
                    <small>{[
                      kindLabel(t, entry.kind),
                      count && itemCount(t, language, count),
                      formatEntryTime(language, entry.created_at),
                      removed ? t("removed") : !cash && t("entryBalance", { balance: balanceText(t, entry.balance) }),
                    ].filter(Boolean).join(" · ")}</small>
                    <EntryItems items={items} />
                  </div>
                  <strong className="entry-amount" data-kind={entry.kind}>{{ credit: "+", payment: "−" }[entry.kind] ?? ""}{money(entry.paise)}</strong>
                  {/* Actions get their own full-width line, in the same order on every entry. */}
                  <div className="entry-actions entry-row-actions">
                    {entry.recordings?.length ? (
                      <PlayButton id={entry.recordings[0].id} playingId={playingId} label="playRecording" />
                    ) : null}
                    <BillShare entry={entry} />
                    {removed ? null : (
                      <button type="button" className="remove" onClick={() => void removeEntry(entry, t)}>{t("remove")}</button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
      {visible && prices.length > 0 ? (
        <details className="ledger-group rates">
          <summary>{t("rates", { count: prices.length })}</summary>
          <ul aria-label={t("itemRates")}>
            {prices.map((price) => <li key={price.name}><span>{price.name}</span><span>{rateText(t, price.paise, price.unit)}</span></li>)}
          </ul>
        </details>
      ) : null}
    </section>
  );
}

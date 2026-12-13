import { useState } from "react";
import { useLanguage } from "../../i18n/LanguageProvider.jsx";
import { balanceText, commandMessage, customerName, formatEntryTime, itemCount, kindLabel, lineDetail, lineName, money } from "./format.js";
import { PlayButton } from "../voice/VoiceCommand.jsx";
import BillShare from "./BillShare.jsx";
import { connectLedger, removeEntry } from "./ledgerStore.js";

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
  const { language, t } = useLanguage();
  if (!items?.length) return null;
  return (
    <details className="entry-items">
      <summary>{t("showItems")}</summary>
      <ul className="entry-lines">
        {items.map((line, index) => (
          <li key={index}>
            <span className="entry-line-name">{lineName(t, language, line.name)}</span>
            <span className="entry-line-detail">{lineDetail(t, language, line)}</span>
            <span className="entry-line-amount">{money(language, line.paise)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}

export default function LedgerActivity({ balances, entries, visible, offline, phase, playingId = null, commandError, response }) {
  const { language, t } = useLanguage();
  const [showCustomers, setShowCustomers] = useState(false);
  const [query, setQuery] = useState("");
  const term = query.trim().normalize("NFKC").toLowerCase();
  const matchingBalances = showCustomers ? balances.filter(({ customer }) => [
    customer, customerName(t, language, customer),
  ].some((name) => name.normalize("NFKC").toLowerCase().includes(term))) : [];
  const canRemove = ["idle", "generatingReply", "speaking"].includes(phase);
  const actionError = ["removeFailed", "playbackFailed", "recordingUnavailable"].includes(commandError?.messageKey) ? commandError : null;
  return (
    <section className="ledger" aria-labelledby="workspace-heading">
      {!visible ? <p className="ledger-status" role="status">{t(offline ? "ledgerUnavailable" : "loadingLedger")}</p> : null}
      {offline && <button className="action ledger-retry" type="button" onClick={() => void connectLedger()}>{t("retry")}</button>}
      {actionError && <p className="response" data-kind="error" role="alert">{t(actionError.messageKey)}</p>}
      {response?.kind === "removed" && <p className="response" data-kind="removed" role="status">{commandMessage(t, language, response)}</p>}
      {visible ? (
        <div className="ledger-views" role="group" aria-label={t("ledgerActivity")}>
          <button type="button" aria-pressed={!showCustomers} onClick={() => setShowCustomers(false)}>{t("recentEntries")}</button>
          <button type="button" aria-pressed={showCustomers} onClick={() => setShowCustomers(true)}>{t("customerBalances")}</button>
        </div>
      ) : null}
      {visible && !showCustomers && !entries.length ? <EmptyLedger /> : null}
      {visible && showCustomers ? (
        <div className="ledger-group">
          <label className="field-stack">{t("searchCustomers")}
            <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} />
          </label>
          {matchingBalances.length === 0 ? <p className="ledger-status" role="status">
            {t(term ? "noMatchingCustomers" : "noCustomerBalances")}
          </p> : null}
          <ul id="balances" aria-label={t("customerBalances")}>
            {matchingBalances.map(({ customer, paise, latest }) => (
              <li key={latest}>
                <strong><bdi>{customerName(t, language, customer)}</bdi></strong>
                <strong className="balance-amount" data-state={paise > 0 ? "due" : paise < 0 ? "advance" : "settled"}>
                  {balanceText(t, language, paise)}
                </strong>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {visible && !showCustomers && entries.length > 0 ? (
        <div className="ledger-group">
          <ul id="entries" aria-label={t("confirmedEntries")}>
            {entries.map((entry) => {
              const items = entry.items ?? [];
              const count = items.filter((line) => line.name !== "Round-off").length;
              const cash = entry.kind === "cash_sale";
              const removed = Boolean(entry.removed_at);
              return (
                <li key={entry.id} className={removed ? "ledger-entry removed" : "ledger-entry"}>
                  <div className="ledger-entry-name">
                    <strong><bdi>{customerName(t, language, entry.customer)}</bdi></strong>
                    <small>{[
                      count && itemCount(t, language, count),
                      removed ? t("removed") : !cash && t("entryBalance", { balance: balanceText(t, language, entry.balance) }),
                    ].filter(Boolean).join(" · ")}</small>
                  </div>
                  <strong className="entry-amount" data-kind={entry.kind}>{{ credit: "+", payment: "−" }[entry.kind] ?? ""}{money(language, entry.paise)}</strong>
                  <span className="entry-kind" data-kind={entry.kind}>{kindLabel(t, entry.kind)}</span>
                  <time className="entry-time" dateTime={entry.created_at}>{formatEntryTime(language, entry.created_at)}</time>
                  <div className="entry-actions entry-row-actions">
                    {entry.recordings?.length ? (
                      <PlayButton id={entry.recordings[0].id} playingId={playingId} label="playRecording" />
                    ) : null}
                    <BillShare entry={entry} />
                    {removed ? null : (
                      <button type="button" className="remove" disabled={!canRemove}
                        onClick={() => void removeEntry(entry, t, language)}>{t("remove")}</button>
                    )}
                  </div>
                  <EntryItems items={items} />
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

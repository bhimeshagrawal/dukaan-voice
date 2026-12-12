import { balanceText, formatEntryTime, kindLabels, lineDetail, money, unitLabel } from "./format.js";
import { PlayButton } from "../voice/VoiceCommand.jsx";
import { removeEntry } from "./ledgerStore.js";

function EmptyLedger() {
  return (
    <div className="empty">
      <span className="empty-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none">
          <path d="M9 6h11M9 12h11M9 18h11" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          <path d="M4 6h.01M4 12h.01M4 18h.01" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
        </svg>
      </span>
      <strong>No entries yet</strong>
      <p>Saved sales and payments will appear here.</p>
    </div>
  );
}

function EntryItems({ items }) {
  if (!items?.length) return null;
  return (
    <details>
      <summary>Show items</summary>
      <ul className="entry-lines">
        {items.map((line, index) => <li key={index}>{line.name} {lineDetail(line)} · {money(line.paise)}</li>)}
      </ul>
    </details>
  );
}

export default function LedgerActivity({ balances, entries, prices = [], visible, offline, playingId = null }) {
  return (
    <section className="panel ledger" aria-labelledby="ledger-heading">
      <h2 id="ledger-heading">Ledger activity</h2>
      {!visible ? <p className="ledger-status" role="status">{offline ? "Ledger unavailable" : "Loading ledger…"}</p> : null}
      {visible && !entries.length ? <EmptyLedger /> : null}
      {visible && balances.length > 0 ? (
        <div className="ledger-group">
          <h3>Customer balances</h3>
          <ul id="balances" aria-label="Customer balances">
            {balances.map(({ customer, paise, latest }) => (
              <li key={latest}>
                <strong>{customer}</strong>
                <strong className="balance-amount" data-state={paise > 0 ? "due" : paise < 0 ? "advance" : "settled"}>
                  {balanceText(paise)}
                </strong>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {visible && entries.length > 0 ? (
        <div className="ledger-group">
          <h3>Recent entries</h3>
          <ul id="entries" aria-label="Confirmed ledger entries">
            {entries.map((entry) => {
              const items = entry.items ?? [];
              const count = items.filter((line) => line.name !== "Round-off").length;
              const cash = entry.kind === "cash_sale";
              const removed = Boolean(entry.removed_at);
              return (
                <li key={entry.id} className={removed ? "removed" : undefined}>
                  <div>
                    <strong>{entry.customer}</strong>
                    <small>{kindLabels[entry.kind] ?? entry.kind}{count ? ` · ${count} item${count === 1 ? "" : "s"}` : ""} · {formatEntryTime(entry.created_at)}
                      {removed ? " · Removed" : cash ? "" : ` · Balance: ${balanceText(entry.balance)}`}</small>
                    <EntryItems items={items} />
                    <div className="entry-actions">
                      {entry.recordings?.length ? (
                        <PlayButton id={entry.recordings[0].id} playingId={playingId} label="Play recording" />
                      ) : null}
                      {removed ? null : (
                        <button type="button" className="remove" onClick={() => void removeEntry(entry)}>Remove</button>
                      )}
                    </div>
                  </div>
                  <strong className="entry-amount" data-kind={entry.kind}>{{ credit: "+", payment: "−" }[entry.kind] ?? ""}{money(entry.paise)}</strong>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
      {visible && prices.length > 0 ? (
        <details className="ledger-group rates">
          <summary>Rates ({prices.length})</summary>
          <ul aria-label="Item rates">
            {prices.map((price) => <li key={price.name}><span>{price.name}</span><span>{money(price.paise)}/{unitLabel(price.unit)}</span></li>)}
          </ul>
        </details>
      ) : null}
    </section>
  );
}

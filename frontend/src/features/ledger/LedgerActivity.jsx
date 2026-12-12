import { balanceText, formatEntryTime, money } from "./format.js";

function EmptyLedger() {
  return (
    <div className="empty">
      <span className="empty-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none">
          <path d="M9 6h11M9 12h11M9 18h11" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          <path d="M4 6h.01M4 12h.01M4 18h.01" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
        </svg>
      </span>
      <strong>No confirmed entries</strong>
      <p>Confirmed credit and payments will appear here.</p>
    </div>
  );
}

export default function LedgerActivity({ balances, entries, visible, offline }) {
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
              const credit = entry.kind === "credit";
              return (
                <li key={entry.id}>
                  <div>
                    <strong>{entry.customer}</strong>
                    <small>{credit ? "Credit sale" : "Payment received"} · {formatEntryTime(entry.created_at)}
                      {" · Balance: "}{balanceText(entry.balance)}</small>
                  </div>
                  <strong className="entry-amount">{credit ? "+" : "−"}{money(entry.paise)}</strong>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

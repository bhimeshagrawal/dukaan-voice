import { useEffect, useState } from "react";
import { useLanguage } from "../../i18n/LanguageProvider.jsx";
import { customerName, kindLabel, money } from "./format.js";
import { removeEntry } from "./ledgerStore.js";

export default function EntryToast({ entry, phase }) {
  const { language, t } = useLanguage();
  const [expired, setExpired] = useState(false);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const paused = hovered || focused;
  const canDelete = ["idle", "generatingReply", "speaking"].includes(phase);

  useEffect(() => {
    if (paused || expired) return;
    const timeout = window.setTimeout(() => setExpired(true), 6_000);
    return () => window.clearTimeout(timeout);
  }, [paused, expired]);

  if (expired) return null;

  return (
    <div className="entry-toast" onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)} onBlur={() => setFocused(false)}>
      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="11" fill="currentColor" />
        <path d="m7.5 12 3 3 6-6" stroke="white" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <div className="entry-toast-copy">
        <strong>{t("entryAdded")}</strong>
        <span><bdi>{money(language, entry.paise)}</bdi> · <bdi>{customerName(t, language, entry.customer)}</bdi> · {kindLabel(t, entry.kind)}</span>
      </div>
      <button type="button" aria-disabled={!canDelete}
        onClick={() => { if (canDelete) void removeEntry(entry, t, language, false); }}>
        {t("deleteEntry")}
      </button>
    </div>
  );
}

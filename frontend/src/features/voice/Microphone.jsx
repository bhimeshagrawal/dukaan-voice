import { useLanguage } from "../../i18n/LanguageProvider.jsx";

export default function Microphone({ active, recording = false, busy, hasDraft, onToggle }) {
  const { t } = useLanguage();
  return (
    <div className="live-controls">
      <button
        id="mic"
        className={active ? "mic recording" : "mic"}
        type="button"
        aria-describedby="instruction"
        disabled={busy && !active}
        onClick={onToggle}
      >
        <span className="mic-circle" aria-hidden="true">
          <svg className="mic-icon" viewBox="0 0 24 24" fill="none">
            <rect x="9" y="2" width="6" height="12" rx="3" fill="currentColor" />
            <path d="M5 10.5v.5a7 7 0 0 0 14 0v-.5M12 18v4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
          <svg className="stop-icon" viewBox="0 0 24 24" fill="currentColor">
            <rect x="5" y="5" width="14" height="14" rx="2" />
          </svg>
        </span>
        <span>{t(recording ? "tapToFinish" : active ? "stop" : hasDraft ? "tapToReply" : "tapToSpeak")}</span>
      </button>
    </div>
  );
}

import { useLanguage } from "../../i18n/LanguageProvider.jsx";
import VoiceOrb from "./VoiceOrb.jsx";

export default function Microphone({ active, phase, busy, hasDraft, onToggle }) {
  const { t } = useLanguage();
  const listening = phase === "recording";
  const label = listening ? "tapToFinish" : active ? "stop" : hasDraft ? "tapToReply" : "tapToSpeak";
  return (
    <div className="live-controls">
      <button
        id="mic"
        className="mic"
        data-phase={phase}
        type="button"
        aria-describedby="instruction"
        disabled={busy && !active}
        onClick={onToggle}
      >
        <VoiceOrb animating={busy} />
        {active ? (
          <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <rect x="6" y="6" width="12" height="12" rx="2" />
          </svg>
        ) : (
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
            strokeLinecap="round" aria-hidden="true">
            <rect x="9" y="2" width="6" height="12" rx="3" />
            <path d="M5 10a7 7 0 0 0 14 0m-7 7v5m-3 0h6" />
          </svg>
        )}
        <span className="mic-label">{t(label)}</span>
      </button>
    </div>
  );
}

const connectionLabels = { connecting: "Connecting…", offline: "Offline" };

export default function AppHeader({ connection }) {
  return (
    <header className="app-bar">
      <div className="app-bar-content">
        <a className="brand" href="/">
          <img className="brand-icon" src="/dukaan-voice-icon.png" alt="" width="40" height="40" />
          DukaanVoice
        </a>
        {connection !== "ready" && (
          <span className="connection-status" data-state={connection} role="status">{connectionLabels[connection]}</span>
        )}
      </div>
    </header>
  );
}

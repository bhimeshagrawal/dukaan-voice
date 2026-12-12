export default function AppHeader({ status }) {
  return (
    <header className="app-bar">
      <div className="app-bar-content">
        <div className="brand">
          <img className="brand-icon" src="/dukaan-voice-icon.png" alt="" width="40" height="40" />
          DukaanVoice
        </div>
        <span className="connection-status" role="status">{status}</span>
      </div>
    </header>
  );
}

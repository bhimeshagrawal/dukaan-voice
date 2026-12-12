import LandingIcon from "./LandingIcon.jsx";

const waveform = [5, 11, 19, 13, 26, 34, 22, 12, 20, 10, 5];

export default function ProductPreview() {
  return (
    <figure className="landing-preview">
      <figcaption className="landing-preview-heading">
        <span><LandingIcon name="mic" /> Voice command</span>
        <span>Sample entry</span>
      </figcaption>
      <div className="landing-preview-wave" aria-hidden="true">
        <div className="landing-waveform">
          {waveform.map((height, index) => <span key={index} style={{ height }} />)}
        </div>
      </div>
      <blockquote lang="hi-Latn">“Ramesh ne ₹250 ka udhaar liya.”</blockquote>
      <div className="landing-preview-result">
        <span className="landing-preview-check"><LandingIcon name="check" /></span>
        <div><strong>Credit entry saved</strong><span className="landing-preview-customer">Ramesh</span></div>
        <strong className="landing-preview-amount">+₹250</strong>
      </div>
    </figure>
  );
}

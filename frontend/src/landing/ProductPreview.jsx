import { useState } from "react";
import { useLanguage, VoiceExample } from "../i18n/LanguageProvider.jsx";
import { money } from "../features/ledger/format.js";
import LandingIcon from "./LandingIcon.jsx";

const waveform = [5, 11, 19, 13, 26, 34, 22, 12, 20, 10, 5];

export default function ProductPreview() {
  const { language, t } = useLanguage();
  const [sample, setSample] = useState("ready");
  const saved = sample === "saved";
  return (
    <figure className="landing-preview" id="sample-preview" tabIndex={-1}>
      <figcaption className="landing-preview-heading">
        <span><LandingIcon name="mic" /> {t("voiceCommand")}</span>
        <span>{t("sampleEntry")}</span>
      </figcaption>
      <div className="landing-preview-wave" aria-hidden="true">
        <div className="landing-waveform">
          {waveform.map((height, index) => <span key={index} style={{ height }} />)}
        </div>
      </div>
      <blockquote><VoiceExample /></blockquote>
      <div className="landing-preview-result" role="status">
        {saved ? <>
          <span className="landing-preview-check"><LandingIcon name="check" /></span>
          <div><strong>{t("sampleSaved")}</strong><span className="landing-preview-customer">{t("sampleCustomer")}</span></div>
          <strong className="landing-preview-amount">+{money(language, 25000)}</strong>
        </> : <strong>{sample === "undone" ? t("sampleUndone") : ""}</strong>}
      </div>
      <button className="landing-button landing-button--light" type="button"
        onClick={() => setSample(saved ? "undone" : "saved")}>
        {t(saved ? "undo" : "useSamplePhrase")}
      </button>
    </figure>
  );
}

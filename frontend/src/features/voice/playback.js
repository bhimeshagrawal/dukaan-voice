import languages from "../../i18n/languages.json";

export async function playBrowserSpeech(text, language, signal, onStart) {
  const { speechSynthesis, SpeechSynthesisUtterance } = window;
  if (!speechSynthesis || !SpeechSynthesisUtterance || signal.aborted) return false;
  const voices = speechSynthesis.getVoices().filter((voice) =>
    voice.localService && voice.lang.toLowerCase().split("-")[0] === language);
  const voice = voices.find((voice) => voice.lang.toLowerCase() === languages[language].locale.toLowerCase()) ?? voices[0];
  if (!voice) return false;

  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    let timer = setTimeout(cancel, 2_000);

    function finish(played) {
      clearTimeout(timer);
      signal.removeEventListener("abort", cancel);
      utterance.onstart = utterance.onend = utterance.onerror = null;
      resolve(played);
    }

    function cancel() {
      finish(false);
      speechSynthesis.cancel();
    }

    utterance.onstart = () => {
      clearTimeout(timer);
      timer = setTimeout(cancel, Math.max(15_000, text.length * 180));
      onStart();
    };
    utterance.onend = () => finish(true);
    utterance.onerror = () => finish(false);
    signal.addEventListener("abort", cancel, { once: true });
    try {
      speechSynthesis.speak(utterance);
    } catch {
      finish(false);
    }
  });
}

export async function playAudio(context, bytes, signal, onStart) {
  const buffer = await context.decodeAudioData(bytes);
  if (signal.aborted) return false;
  return new Promise((resolve, reject) => {
    const source = context.createBufferSource();
    let started = false;
    function cleanUp() {
      clearTimeout(timer);
      signal.removeEventListener("abort", cancel);
      source.onended = null;
      source.disconnect();
    }
    function cancel() {
      cleanUp();
      if (started) source.stop();
      resolve(false);
    }
    const timer = setTimeout(cancel, buffer.duration * 1_000 + 3_000);
    signal.addEventListener("abort", cancel, { once: true });
    source.onended = () => {
      cleanUp();
      resolve(true);
    };
    void (async () => {
      try {
        if (context.state !== "running") await context.resume();
        if (signal.aborted || !source.onended) return;
        source.buffer = buffer;
        source.connect(context.destination);
        source.start();
        started = true;
        onStart?.();
      } catch (error) {
        cleanUp();
        reject(error);
      }
    })();
  });
}

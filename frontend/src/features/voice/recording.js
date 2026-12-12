export async function encodeWav(blob) {
  const decoder = new AudioContext();
  let source;
  try {
    source = await decoder.decodeAudioData(await blob.arrayBuffer());
  } finally {
    await decoder.close();
  }
  const rate = 16000;
  const frameCount = Math.min(rate * 30, Math.ceil(source.duration * rate));
  const context = new OfflineAudioContext(1, frameCount, rate);
  const node = context.createBufferSource();
  node.buffer = source;
  node.connect(context.destination);
  node.start();
  const samples = (await context.startRendering()).getChannelData(0);
  const bytes = new Uint8Array(44 + samples.length * 2);
  const header = new DataView(bytes.buffer);
  for (const [offset, name] of [[0, "RIFF"], [8, "WAVE"], [12, "fmt "], [36, "data"]]) {
    bytes.set(new TextEncoder().encode(name), offset);
  }
  header.setUint32(4, bytes.length - 8, true);
  header.setUint32(16, 16, true);
  header.setUint16(20, 1, true);
  header.setUint16(22, 1, true);
  header.setUint32(24, rate, true);
  header.setUint32(28, rate * 2, true);
  header.setUint16(32, 2, true);
  header.setUint16(34, 16, true);
  header.setUint32(40, bytes.length - 44, true);
  for (let i = 0; i < samples.length; i++) {
    const value = Math.max(-1, Math.min(1, samples[i]));
    header.setInt16(44 + i * 2, value * (value < 0 ? 32768 : 32767), true);
  }
  let binary = "";
  for (let i = 0; i < bytes.length; i += 8192) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  }
  return btoa(binary);
}

export function recordTurn({ stream, analyser, stop: { signal } }, { onRecording, onComplete, onSilence }) {
  const track = stream.getAudioTracks()[0];
  track.enabled = true;
  const recorder = new MediaRecorder(stream);
  const samples = new Float32Array(analyser.fftSize);
  const chunks = [];
  let recordingError = false;
  const startedAt = performance.now();
  let lastSpeech = startedAt;
  let speechFrames = 0;

  const finishTurn = () => { if (recorder.state === "recording") recorder.stop(); };
  const clearTimers = () => {
    clearInterval(timer);
    clearTimeout(limit);
  };

  recorder.ondataavailable = ({ data }) => { if (data.size) chunks.push(data); };
  recorder.onerror = () => { recordingError = true; };
  recorder.onstop = () => {
    clearTimers();
    signal.removeEventListener("abort", clearTimers);
    if (signal.aborted) return;
    track.enabled = false;
    const blob = recordingError || !chunks.length ? null : new Blob(chunks, { type: recorder.mimeType });
    void onComplete(blob);
  };

  recorder.start();
  const timer = setInterval(() => {
    analyser.getFloatTimeDomainData(samples);
    const rms = Math.sqrt(samples.reduce((sum, sample) => sum + sample * sample, 0) / samples.length);
    const now = performance.now();
    if (rms >= 0.015) {
      speechFrames += 1;
      lastSpeech = now;
    }
    if (speechFrames >= 3 && now - lastSpeech >= 850) finishTurn();
    else if (speechFrames < 3 && now - startedAt >= 12_000) onSilence();
  }, 50);
  const limit = setTimeout(() => {
    if (speechFrames >= 3) finishTurn();
    else onSilence();
  }, 30_000);
  signal.addEventListener("abort", clearTimers, { once: true });
  onRecording();
}

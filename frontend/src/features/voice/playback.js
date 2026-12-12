export async function playAudio(context, bytes, signal) {
  const buffer = await context.decodeAudioData(bytes);
  if (signal.aborted) return false;
  await new Promise((resolve) => {
    const source = context.createBufferSource();
    const finish = () => {
      signal.removeEventListener("abort", cancel);
      source.disconnect();
      resolve();
    };
    const cancel = () => {
      source.onended = null;
      source.stop();
      finish();
    };
    source.buffer = buffer;
    source.connect(context.destination);
    source.onended = finish;
    source.start();
    signal.addEventListener("abort", cancel, { once: true });
  });
  return !signal.aborted;
}

/** 16 kHz mono 16-bit WAV, which Azure AI Speech reads reliably. */
export const SAMPLE_RATE = 16000;

export function encodeWav(samples: Float32Array, rate = SAMPLE_RATE): ArrayBuffer {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (at: number, value: string) => [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true));
  return buffer;
}

/** Keep each multipart request comfortably below the hosted proxy's 4.5 MB limit. */
export const SEGMENT_SECONDS = 90;
export const MAX_AUDIO_BYTES = 3_000_000;

export type AudioSegment = {
  audio: File;
  offsetSeconds: number;
  index: number;
  total: number;
};

/** Decode once, then render and upload one independently playable WAV at a time. */
export async function* audioSegments(audio: Blob, name: string): AsyncGenerator<AudioSegment> {
  let decoded: AudioBuffer;
  try {
    const context = new AudioContext();
    try {
      decoded = await context.decodeAudioData(await audio.arrayBuffer());
    } finally {
      await context.close().catch(() => {});
    }
  } catch {
    // Preserve the existing small-file fallback for browser-unsupported formats.
    if (!audio.size || audio.size > MAX_AUDIO_BYTES) {
      throw new Error("This audio format could not be decoded or safely split. Keep the original and try a supported format such as WAV or MP3.");
    }
    yield { audio: new File([audio], name, { type: audio.type }), offsetSeconds: 0, index: 1, total: 1 };
    return;
  }

  const frames = Math.ceil(decoded.duration * SAMPLE_RATE);
  if (!Number.isSafeInteger(frames) || frames <= 0) throw new Error("The recording has no audio.");
  const segmentFrames = SEGMENT_SECONDS * SAMPLE_RATE;
  const total = Math.ceil(frames / segmentFrames);
  for (let index = 0; index < total; index++) {
    const start = index * segmentFrames;
    const length = Math.min(segmentFrames, frames - start);
    const offline = new OfflineAudioContext(1, length, SAMPLE_RATE);
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start(0, start / SAMPLE_RATE);
    const rendered = await offline.startRendering();
    const file = new File([encodeWav(rendered.getChannelData(0))], "meeting.wav", { type: "audio/wav" });
    if (file.size > MAX_AUDIO_BYTES) throw new Error("An audio segment exceeds the safe upload size.");
    yield { audio: file, offsetSeconds: start / SAMPLE_RATE, index: index + 1, total };
  }
}

/**
 * Process segments sequentially and return a transcript only when all have succeeded.
 * A failed attempt never exposes a partial transcript for accidental submission.
 * Speaker identities are local to each Speech request, not matched between segments.
 */
export async function transcribeSegments(
  segments: AsyncIterable<AudioSegment>,
  request: (audio: File) => Promise<{ transcript: string }>,
  progress: (index: number, total: number) => void,
): Promise<string> {
  const parts: string[] = [];
  let nextSpeaker = 1;
  for await (const segment of segments) {
    progress(segment.index, segment.total);
    let reply: { transcript: string };
    try {
      reply = await request(segment.audio);
    } catch (error) {
      // Azure explicitly reports a silent segment as an error. Other errors must stop the attempt.
      if (error instanceof Error && error.message === "No speech was recognised in the audio") continue;
      const detail = error instanceof Error ? error.message : "Request failed.";
      throw new Error("Segment " + segment.index + " of " + segment.total + ": " + detail);
    }
    if (typeof reply.transcript !== "string" || !reply.transcript.trim()) {
      throw new Error("Segment " + segment.index + " returned an unreadable transcript.");
    }
    const speakers = new Map<string, number>();
    const adjusted = reply.transcript.trim().replace(
      /^\[(\d+):(\d{2})\] Speaker (\d+):/gm,
      (_line, minutes: string, seconds: string, speaker: string) => {
        const timestamp = Number(minutes) * 60 + Number(seconds) + segment.offsetSeconds;
        if (segment.total > 1 && !speakers.has(speaker)) speakers.set(speaker, nextSpeaker++);
        const label = segment.total > 1 ? speakers.get(speaker) : speaker;
        return "[" + String(Math.floor(timestamp / 60)).padStart(2, "0") + ":" +
          String(timestamp % 60).padStart(2, "0") + "] Speaker " + label + ":";
      },
    );
    parts.push(adjusted);
  }
  if (!parts.length) throw new Error("No speech was recognised in the recording.");
  return parts.join("\n");
}

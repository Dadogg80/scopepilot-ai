import { describe, expect, it, vi } from "vitest";
import { audioSegments, encodeWav, MAX_AUDIO_BYTES, SAMPLE_RATE, SEGMENT_SECONDS, transcribeSegments, type AudioSegment } from "./wav";

async function* segments(count: number): AsyncGenerator<AudioSegment> {
  for (let i = 0; i < count; i++) {
    yield { audio: new File(["sample"], "meeting.wav"), index: i + 1, total: count, offsetSeconds: i * SEGMENT_SECONDS };
  }
}

describe("segmented transcription", () => {
  it("fits a full WAV segment below the safe multipart budget", () => {
    const wav = encodeWav(new Float32Array(SAMPLE_RATE * SEGMENT_SECONDS));
    expect(wav.byteLength).toBe(2_880_044);
    expect(wav.byteLength).toBeLessThan(MAX_AUDIO_BYTES);
    const header = new DataView(wav);
    expect(header.getUint32(4, true)).toBe(wav.byteLength - 8);
    expect(header.getUint32(40, true)).toBe(wav.byteLength - 44);
  });

  it("splits a 219-second recording into 90, 90 and 39 seconds", async () => {
    const starts: number[] = [];
    const sizes: number[] = [];
    vi.stubGlobal("AudioContext", class {
      async decodeAudioData() { return { duration: 219 }; }
      async close() {}
    });
    vi.stubGlobal("OfflineAudioContext", class {
      constructor(_channels: number, private length: number, _rate: number) { sizes.push(length); }
      destination = {};
      createBufferSource() { return { buffer: null, connect() {}, start(_when: number, offset: number) { starts.push(offset); } }; }
      async startRendering() { return { getChannelData: () => new Float32Array(this.length) }; }
    });
    // jsdom Blob may not implement arrayBuffer.
    const audio = new Blob(["sample"], { type: "audio/wav" });
    Object.defineProperty(audio, "arrayBuffer", { value: async () => new ArrayBuffer(1) });
    try {
      const actual: AudioSegment[] = [];
      for await (const segment of audioSegments(audio, "meeting.wav")) actual.push(segment);
      expect(starts).toEqual([0, 90, 180]);
      expect(sizes).toEqual([90, 90, 39].map(seconds => seconds * SAMPLE_RATE));
      expect(actual.map(s => [s.index, s.total, s.offsetSeconds, s.audio.size])).toEqual([
        [1, 3, 0, 2_880_044], [2, 3, 90, 2_880_044], [3, 3, 180, 1_248_044],
      ]);
      expect(actual.every(s => s.audio.type === "audio/wav" && s.audio.size < MAX_AUDIO_BYTES)).toBe(true);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("joins ordered responses, offsets timestamps and does not equate speakers across requests", async () => {
    const request = vi.fn()
      .mockResolvedValueOnce({ transcript: "[00:03] Speaker 1: First\n[00:05] Speaker 1: Again" })
      .mockResolvedValueOnce({ transcript: "[00:02] Speaker 1: Second" })
      .mockResolvedValueOnce({ transcript: "[00:01] Speaker 1: Third" });
    const progress = vi.fn();
    expect(await transcribeSegments(segments(3), request, progress)).toBe(
      "[00:03] Speaker 1: First\n[00:05] Speaker 1: Again\n[01:32] Speaker 2: Second\n[03:01] Speaker 3: Third",
    );
    expect(progress.mock.calls).toEqual([[1, 3], [2, 3], [3, 3]]);
  });

  it("stops on a failed segment and never returns partial text", async () => {
    const request = vi.fn()
      .mockResolvedValueOnce({ transcript: "[00:00] Speaker 1: First" })
      .mockRejectedValueOnce(new Error("Request failed (HTTP 503)"));
    await expect(transcribeSegments(segments(3), request, vi.fn())).rejects.toThrow("Segment 2 of 3: Request failed (HTTP 503)");
    expect(request).toHaveBeenCalledTimes(2);
  });

  it("skips explicitly silent segments but rejects an entirely silent recording", async () => {
    const request = vi.fn()
      .mockRejectedValueOnce(new Error("No speech was recognised in the audio"))
      .mockResolvedValueOnce({ transcript: "[00:01] Speaker 1: Speech" });
    expect(await transcribeSegments(segments(2), request, vi.fn())).toBe("[01:31] Speaker 1: Speech");
    await expect(transcribeSegments(segments(2), async () => {
      throw new Error("No speech was recognised in the audio");
    }, vi.fn())).rejects.toThrow("No speech was recognised in the recording");
  });

  it("preserves existing single-file speaker numbering", async () => {
    expect(await transcribeSegments(segments(1), async () => ({ transcript: "[00:01] Speaker 3: Speech" }), vi.fn()))
      .toBe("[00:01] Speaker 3: Speech");
  });
});

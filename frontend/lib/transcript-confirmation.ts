/** Multipart form serialization can normalize LF and CR to CRLF.
 *  Compare only newline equivalents; every other character must remain identical.
 */
function normalizeNewlines(text: string): string {
  return text.replace(/\r\n|\r/g, "\n");
}

export function confirmsTranscript(
  reply: unknown, expectedRunId: string, expectedTranscript: string,
): boolean {
  if (!reply || typeof reply !== "object") return false;
  const { id, transcript } = reply as { id?: unknown; transcript?: unknown };
  return id === expectedRunId && typeof transcript === "string" &&
    normalizeNewlines(transcript) === normalizeNewlines(expectedTranscript);
}

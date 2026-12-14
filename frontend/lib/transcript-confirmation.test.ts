import { expect, test } from "vitest";
import { confirmsTranscript } from "./transcript-confirmation";

test("line-ending equivalents match without changing the original text", () => {
  expect(confirmsTranscript({ id: "run", transcript: "A\r\nB\rC" }, "run", "A\nB\nC")).toBe(true);
});

test.each([
  { id: "other", transcript: "A\nB" },
  { id: "run", transcript: "A\nB " },
  { id: "run", transcript: "A\nC" },
  { id: "run", transcript: "A\n\nB" },
  { id: "run" },
  null,
])("rejects a different or invalid readback: %j", (reply) => {
  expect(confirmsTranscript(reply, "run", "A\nB")).toBe(false);
});

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import NewRun from "@/app/new/page";
import { encodeWav } from "@/lib/wav";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
afterEach(cleanup);

test("recording needs consent first", () => {
  render(<NewRun />);
  const start = screen.getByRole("button", { name: "Start recording" }) as HTMLButtonElement;

  expect(start.disabled).toBe(true);
  fireEvent.click(screen.getByRole("checkbox"));
  expect(start.disabled).toBe(false);
});

test("a run is not started without a transcript", () => {
  render(<NewRun />);
  fireEvent.submit(screen.getByRole("button", { name: "Start the run" }).closest("form")!);

  expect(screen.getByRole("alert").textContent).toContain("Add the meeting first");
});

test("writes a 16 kHz mono WAV header", () => {
  const view = new DataView(encodeWav(new Float32Array([0, 1, -1])));

  expect([view.getUint32(24, true), view.getUint16(22, true), view.byteLength]).toEqual([16000, 1, 50]);
});

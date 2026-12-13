import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import NewRun from "@/app/new/page";
import { SettingsProvider, useSettings } from "@/components/settings-context";
import { encodeWav } from "@/lib/wav";
import { PREFERENCES_KEY } from "@/lib/settings";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

// The page needs the settings provider. Health polling is held open so no state changes after a test ends.
beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

function renderPage(extra?: React.ReactNode) {
  return render(<SettingsProvider><NewRun />{extra}</SettingsProvider>);
}

function prepare() {
  renderPage();
  fireEvent.change(screen.getByLabelText(/Customer name/), { target: { value: "Fjordvik" } });
  fireEvent.change(screen.getByLabelText(/Project name/), { target: { value: "Portal" } });
}

const startMeeting = () => fireEvent.submit(screen.getByRole("button", { name: "Start the meeting" }).closest("form")!);

test("the meeting is not started without a customer and a project", () => {
  renderPage();

  expect((screen.getByLabelText(/Customer name/) as HTMLInputElement).required).toBe(true);
  expect((screen.getByLabelText(/Project name/) as HTMLInputElement).required).toBe(true);
  expect(screen.queryByRole("button", { name: "Start recording" })).toBeNull();
});

test("the questions switch language and keep what was ticked", () => {
  prepare();
  fireEvent.click(screen.getAllByRole("checkbox")[0]);

  fireEvent.click(screen.getAllByLabelText("Norsk")[0]);

  expect(screen.getAllByText("Hvilket problem skal prosjektet løse, og for hvem?").length).toBeGreaterThan(0);
  expect((screen.getAllByRole("checkbox")[0] as HTMLInputElement).checked).toBe(true);
});

test("recording needs consent first", () => {
  prepare();
  startMeeting();
  const start = screen.getByRole("button", { name: "Start recording" }) as HTMLButtonElement;

  expect(start.disabled).toBe(true);
  fireEvent.click(screen.getByLabelText(/agreed to be recorded/));
  expect(start.disabled).toBe(false);
});

test("the run cannot be checked without a transcript", () => {
  prepare();
  startMeeting();

  expect((screen.getByRole("button", { name: "Continue to check" }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(screen.getByRole("tab", { name: /Paste transcript/ }));
  fireEvent.change(screen.getByLabelText(/^Transcript/), { target: { value: "We need a portal." } });
  fireEvent.click(screen.getByRole("button", { name: "Continue to check" }));

  expect(screen.getByRole("button", { name: "Start the run" })).toBeTruthy();
  expect(screen.getByText("Fjordvik")).toBeTruthy();
});

test("writes a 16 kHz mono WAV header", () => {
  const view = new DataView(encodeWav(new Float32Array([0, 1, -1])));

  expect([view.getUint32(24, true), view.getUint16(22, true), view.byteLength]).toEqual([16000, 1, 50]);
});

test("the meeting starts with the saved market and language", async () => {
  localStorage.setItem(PREFERENCES_KEY, JSON.stringify({ market: "NO-UK", language: "no" }));
  renderPage();

  await waitFor(() => expect((screen.getByLabelText(/Market/) as HTMLSelectElement).value).toBe("NO-UK"));
  expect((screen.getAllByLabelText("Norsk")[0] as HTMLInputElement).checked).toBe(true);
});

test("a manual choice is kept when the saved defaults change", async () => {
  function ChangeDefaults() {
    const { updatePreferences } = useSettings();
    return <button type="button" onClick={() => updatePreferences({ market: "ES-IT", language: "no" })}>Change defaults</button>;
  }
  renderPage(<ChangeDefaults />);
  fireEvent.change(screen.getByLabelText(/Market/), { target: { value: "NO-UK" } });
  fireEvent.click(screen.getAllByLabelText("English")[0]);
  fireEvent.click(screen.getAllByLabelText("Norsk")[0]);

  fireEvent.click(screen.getByRole("button", { name: "Change defaults" }));

  // The market was picked by hand, so it stays. The language was picked by hand too, so it stays.
  expect((screen.getByLabelText(/Market/) as HTMLSelectElement).value).toBe("NO-UK");
  expect((screen.getAllByLabelText("Norsk")[0] as HTMLInputElement).checked).toBe(true);
});

test("an untouched market follows a changed default", async () => {
  function ChangeDefaults() {
    const { updatePreferences } = useSettings();
    return <button type="button" onClick={() => updatePreferences({ market: "NO-UK" })}>Change market default</button>;
  }
  renderPage(<ChangeDefaults />);
  fireEvent.click(screen.getByRole("button", { name: "Change market default" }));

  expect((screen.getByLabelText(/Market/) as HTMLSelectElement).value).toBe("NO-UK");
});

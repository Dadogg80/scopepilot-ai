import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import NewRun from "@/app/new/page";
import { SettingsProvider, useSettings } from "@/components/settings-context";
import { encodeWav } from "@/lib/wav";
import { PREFERENCES_KEY } from "@/lib/settings";
import * as storage from "@/lib/meeting-drafts";
import type { MeetingDraft } from "@/lib/meeting-drafts";

const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/meeting-drafts", () => ({
  listDrafts: vi.fn(),
  saveDraft: vi.fn(),
  deleteDraft: vi.fn(),
  listRecordings: vi.fn(),
  createRecording: vi.fn(),
  appendRecordingChunk: vi.fn(),
  loadRecording: vi.fn(),
}));

// The page needs the settings provider. Health polling is held open so no state changes after a test ends.
beforeEach(() => {
  push.mockReset();
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
  vi.mocked(storage.listDrafts).mockReset().mockResolvedValue([]);
  vi.mocked(storage.saveDraft).mockReset().mockResolvedValue(undefined);
  vi.mocked(storage.deleteDraft).mockReset().mockResolvedValue(undefined);
  vi.mocked(storage.listRecordings).mockReset().mockResolvedValue([]);
  vi.mocked(storage.createRecording).mockReset().mockResolvedValue(undefined);
  vi.mocked(storage.appendRecordingChunk).mockReset().mockResolvedValue(undefined);
  vi.mocked(storage.loadRecording).mockReset();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

function renderPage(extra?: React.ReactNode) {
  return render(<SettingsProvider><NewRun />{extra}</SettingsProvider>);
}

async function prepare() {
  renderPage();
  await screen.findByLabelText(/Customer name/);
  fireEvent.change(screen.getByLabelText(/Customer name/), { target: { value: "Fjordvik" } });
  fireEvent.change(screen.getByLabelText(/Project name/), { target: { value: "Portal" } });
}

const startMeeting = () => fireEvent.submit(screen.getByRole("button", { name: "Start the meeting" }).closest("form")!);

const savedDraft: MeetingDraft = {
  id: "saved-draft", updatedAt: 1, customer: "Example customer", project: "Example project",
  market: "NO-UK", startDate: "2027-01-01", lang: "no", step: 1, asked: [],
  source: "paste", transcript: "Previously saved transcript.", transcribedRecordings: ["recording-1"],
};

function response(body: unknown, ok = true): Response {
  return { ok, status: ok ? 200 : 503, json: async () => body } as Response;
}

async function submitSavedDraft(draft = savedDraft) {
  vi.mocked(storage.listDrafts).mockResolvedValue([draft]);
  let resolveReadback!: (value: Response) => void;
  const readback = new Promise<Response>((resolve) => { resolveReadback = resolve; });
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    if (input === "/api/diagnostics") return new Promise(() => {});
    if (input === "/api/runs" && init?.method === "POST") return Promise.resolve(response({ run_id: "run-1" }));
    if (input === "/api/runs/run-1" && !init?.method) return readback;
    return Promise.reject(new Error("Unexpected request"));
  });
  vi.stubGlobal("fetch", fetchMock);
  renderPage();
  fireEvent.click(await screen.findByRole("button", { name: "Recover meeting" }));
  fireEvent.click(screen.getByRole("button", { name: "Continue to check" }));
  fireEvent.click(screen.getByRole("button", { name: "Start the run" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/runs/run-1", expect.any(Object)));
  const posts = () => fetchMock.mock.calls.filter(([url, init]) => url === "/api/runs" && init?.method === "POST");
  expect(posts()).toHaveLength(1);
  const request = posts()[0][1]!;
  expect(new Headers(request.headers).get("Idempotency-Key")).toBe(savedDraft.id);
  expect((request.body as FormData).get("transcript")).toBe(draft.transcript);
  expect(storage.deleteDraft).not.toHaveBeenCalled();
  return { fetchMock, posts, resolveReadback };
}

test("deletes the draft only after the started run's transcript is confirmed", async () => {
  const h = await submitSavedDraft();
  await act(async () => {
    h.resolveReadback(response({ id: "run-1", transcript: savedDraft.transcript }));
  });
  await waitFor(() => expect(storage.deleteDraft).toHaveBeenCalledExactlyOnceWith(savedDraft.id));
  expect(push).toHaveBeenCalledWith("/runs/run-1");
  expect(h.posts()).toHaveLength(1);
});

test("accepts only equivalent line endings during readback and then deletes local audio", async () => {
  const draft = { ...savedDraft, transcript: "First line.\nSecond line." };
  const h = await submitSavedDraft(draft);
  await act(async () => {
    h.resolveReadback(response({ id: "run-1", transcript: "First line.\r\nSecond line." }));
  });
  await waitFor(() => expect(storage.deleteDraft).toHaveBeenCalledExactlyOnceWith(draft.id));
  expect(push).toHaveBeenCalledWith("/runs/run-1");
  expect(h.posts()).toHaveLength(1);
});

test("retries readback without posting a second run", async () => {
  const h = await submitSavedDraft();
  await act(async () => { h.resolveReadback(response({ detail: "unavailable" }, false)); });
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(storage.deleteDraft).not.toHaveBeenCalled();
  h.fetchMock.mockImplementation((input) => input === "/api/runs/run-1"
    ? Promise.resolve(response({ id: "run-1", transcript: savedDraft.transcript }))
    : new Promise<Response>(() => {}));
  fireEvent.click(screen.getByRole("button", { name: "Retry confirmation" }));
  await waitFor(() => expect(storage.deleteDraft).toHaveBeenCalledExactlyOnceWith(savedDraft.id));
  expect(h.posts()).toHaveLength(1);
  expect(push).toHaveBeenCalledWith("/runs/run-1");
});

test.each([
  ["failed", response({ detail: "unavailable" }, false)],
  ["different transcript", response({ id: "run-1", transcript: "Different transcript" })],
  ["different run id", response({ id: "other-run", transcript: savedDraft.transcript })],
])("retains the draft and prevents resubmission when readback is %s", async (_scenario, readback) => {
  const h = await submitSavedDraft();
  await act(async () => { h.resolveReadback(readback); });
  expect((await screen.findByRole("alert")).textContent).toMatch(/saved transcript could not be confirmed.*kept/i);
  expect(storage.deleteDraft).not.toHaveBeenCalled();
  expect(push).not.toHaveBeenCalled();
  const start = screen.getByRole("button", { name: "Start the run" }) as HTMLButtonElement;
  expect(start.disabled).toBe(true);
  fireEvent.click(start);
  expect(h.posts()).toHaveLength(1);
  expect(screen.getByRole("link", { name: "Open started run" }).getAttribute("href")).toBe("/runs/run-1");
});

test("waits for draft detection before showing the meeting form", async () => {
  let resolve!: (drafts: MeetingDraft[]) => void;
  vi.mocked(storage.listDrafts).mockReturnValue(new Promise((done) => { resolve = done; }));
  renderPage();
  expect(screen.getByText("Checking for saved meetings…")).toBeTruthy();
  expect(screen.queryByLabelText(/Customer name/)).toBeNull();
  await act(async () => { resolve([]); });
  expect(screen.getByLabelText(/Customer name/)).toBeTruthy();
  expect(storage.saveDraft).not.toHaveBeenCalled();
});

test("recovers a draft and its saved audio without deleting it", async () => {
  vi.mocked(storage.listDrafts).mockResolvedValue([savedDraft]);
  vi.mocked(storage.listRecordings).mockResolvedValue([
    { id: "recording-1", draftId: savedDraft.id, mimeType: "audio/webm", createdAt: 1 },
  ]);
  renderPage();
  expect(await screen.findByText(/Example customer · Example project/)).toBeTruthy();
  expect(storage.saveDraft).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Recover meeting" }));
  expect((screen.getByLabelText(/^Transcript/) as HTMLTextAreaElement).value).toBe(savedDraft.transcript);
  expect(await screen.findByText(/Recording 1 · transcribed and saved/)).toBeTruthy();
  expect(storage.listRecordings).toHaveBeenCalledWith(savedDraft.id);
  expect(storage.deleteDraft).not.toHaveBeenCalled();
  await waitFor(() => expect(storage.saveDraft).toHaveBeenCalledWith(expect.objectContaining({
    id: savedDraft.id, customer: savedDraft.customer, project: savedDraft.project,
    transcript: savedDraft.transcript, transcribedRecordings: ["recording-1"],
  })));
});

test("only discards a draft after explicit confirmation", async () => {
  vi.mocked(storage.listDrafts).mockResolvedValue([savedDraft]);
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  renderPage();
  const discard = await screen.findByRole("button", { name: "Discard draft" });
  fireEvent.click(discard);
  expect(storage.deleteDraft).not.toHaveBeenCalled();
  fireEvent.click(discard);
  await waitFor(() => expect(storage.deleteDraft).toHaveBeenCalledWith(savedDraft.id));
  expect(await screen.findByLabelText(/Customer name/)).toBeTruthy();
  confirm.mockRestore();
});

test("autosaves meeting content and interview progress", async () => {
  await prepare();
  fireEvent.click(screen.getAllByRole("checkbox")[0]);
  startMeeting();
  fireEvent.click(screen.getByRole("button", { name: /Paste transcript/ }));
  fireEvent.change(screen.getByLabelText(/^Transcript/), { target: { value: "A synthetic transcript." } });
  await waitFor(() => expect(storage.saveDraft).toHaveBeenLastCalledWith(expect.objectContaining({
    customer: "Fjordvik", project: "Portal", step: 1, source: "paste",
    transcript: "A synthetic transcript.", asked: expect.arrayContaining([expect.any(String)]),
  })));
  expect(storage.deleteDraft).not.toHaveBeenCalled();
});

test("the interview view shares the checklist and can return to the transcript", async () => {
  await prepare();
  fireEvent.click(screen.getAllByRole("checkbox")[0]);
  startMeeting();
  const guideButton = screen.getByRole("button", { name: "Interview guide (1/21)" });
  fireEvent.click(guideButton);
  expect(guideButton.getAttribute("aria-pressed")).toBe("true");
  const guide = screen.getByLabelText("Interview guide");
  const question = guide.querySelector<HTMLInputElement>('input[type="checkbox"]')!;
  expect(question.checked).toBe(true);
  fireEvent.click(question);
  expect(screen.getByRole("button", { name: "Interview guide (0/21)" })).toBeTruthy();
  const transcriptButton = screen.getByRole("button", { name: "Transcript and recording" });
  fireEvent.click(transcriptButton);
  expect(transcriptButton.getAttribute("aria-pressed")).toBe("true");
  expect(within(screen.getByLabelText("Add the meeting")).getByRole("button", { name: /Paste transcript/ })).toBeTruthy();
});

test("source choices are focusable native buttons with pressed state", async () => {
  await prepare();
  startMeeting();
  const choices = within(screen.getByRole("group", { name: "How to add the meeting" }));
  const record = choices.getByRole("button", { name: /Record meeting/, pressed: true }) as HTMLButtonElement;
  const paste = choices.getByRole("button", { name: /Paste transcript/, pressed: false }) as HTMLButtonElement;
  expect(choices.queryByRole("tablist")).toBeNull();
  for (const button of choices.getAllByRole("button") as HTMLButtonElement[]) {
    expect(button.tagName).toBe("BUTTON");
    expect(button.type).toBe("button");
    expect(button.tabIndex).toBe(0);
    expect(button.disabled).toBe(false);
  }
  paste.focus();
  expect(document.activeElement).toBe(paste);
  fireEvent.click(paste);
  expect(paste.getAttribute("aria-pressed")).toBe("true");
  expect(record.getAttribute("aria-pressed")).toBe("false");
});

test("storage failure is visible and disables recording and submission", async () => {
  vi.mocked(storage.listDrafts).mockRejectedValue(new Error("storage failure"));
  vi.mocked(storage.saveDraft).mockRejectedValue(new Error("storage failure"));
  await prepare();
  expect((await screen.findByRole("alert")).textContent).toMatch(/Browser storage is unavailable or full/);
  startMeeting();
  fireEvent.click(screen.getByLabelText(/agreed to be recorded/));
  expect((screen.getByRole("button", { name: "Start recording" }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: /Paste transcript/ }));
  fireEvent.change(screen.getByLabelText(/^Transcript/), { target: { value: "A transcript." } });
  fireEvent.click(screen.getByRole("button", { name: "Continue to check" }));
  expect((screen.getByRole("button", { name: "Start the run" }) as HTMLButtonElement).disabled).toBe(true);
  expect(storage.deleteDraft).not.toHaveBeenCalled();
});

test("the meeting is not started without a customer and a project", async () => {
  renderPage();

  await screen.findByLabelText(/Customer name/);
  expect((screen.getByLabelText(/Customer name/) as HTMLInputElement).required).toBe(true);
  expect((screen.getByLabelText(/Project name/) as HTMLInputElement).required).toBe(true);
  expect(screen.queryByRole("button", { name: "Start recording" })).toBeNull();
});

test("the questions switch language and keep what was ticked", async () => {
  await prepare();
  fireEvent.click(screen.getAllByRole("checkbox")[0]);

  fireEvent.click(screen.getAllByLabelText("Norsk")[0]);

  expect(screen.getAllByText("Hvilket problem skal prosjektet løse, og for hvem?").length).toBeGreaterThan(0);
  expect((screen.getAllByRole("checkbox")[0] as HTMLInputElement).checked).toBe(true);
});

test("recording needs consent first", async () => {
  await prepare();
  startMeeting();
  const start = screen.getByRole("button", { name: "Start recording" }) as HTMLButtonElement;

  expect(start.disabled).toBe(true);
  fireEvent.click(screen.getByLabelText(/agreed to be recorded/));
  expect(start.disabled).toBe(false);
});

test("the run cannot be checked without a transcript", async () => {
  await prepare();
  startMeeting();

  expect((screen.getByRole("button", { name: "Continue to check" }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: /Paste transcript/ }));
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
  await screen.findByLabelText(/Market/);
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
  await screen.findByLabelText(/Market/);
  fireEvent.click(screen.getByRole("button", { name: "Change market default" }));

  expect((screen.getByLabelText(/Market/) as HTMLSelectElement).value).toBe("NO-UK");
});

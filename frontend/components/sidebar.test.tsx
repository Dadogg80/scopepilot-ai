import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Sidebar } from "./sidebar";
import { api, type RunSummary } from "@/lib/api";

const route = vi.hoisted(() => ({ path: "/workspace" }));
vi.mock("next/navigation", () => ({ usePathname: () => route.path }));
vi.mock("next/link", () => ({ default: ({ href, children, ...props }: React.ComponentProps<"a">) =>
  <a href={href} {...props}>{children}</a> }));
vi.mock("@/components/settings-context", () => ({ useSettings: () => ({
  health: { tone: "neutral", symbol: "?", label: "Unknown", detail: "Unknown" }, loading: false,
}) }));
vi.mock("@/components/theme", () => ({ ThemeToggle: () => null }));
vi.mock("@/lib/api", () => ({ api: vi.fn() }));

const run = (id: string, created_at: string, extra: Partial<RunSummary> = {}): RunSummary => ({
  id, created_at, customer_name: "Example customer", project_name: "Example project",
  status: "blocked", total_price: null, currency: null, ...extra,
});
const records = [
  run("old", "2026-12-13T10:00:00Z"),
  run("new", "2026-12-14T10:00:00Z", { status: "running" }),
  run("archived", "2026-12-14T11:00:00Z", { visibility: "archived" }),
  run("trash", "2026-12-14T12:00:00Z", { visibility: "trash" }),
  run("other", "2026-12-12T10:00:00Z", { project_name: "Other project" }),
];
afterEach(() => { cleanup(); vi.resetAllMocks(); route.path = "/workspace"; });

test("groups active runs by project and collapses older history", async () => {
  vi.mocked(api).mockResolvedValue(records);
  render(<Sidebar />);
  const latest = await screen.findByRole("link", { name: /Example project/ });
  expect(latest.getAttribute("href")).toBe("/runs/new");
  const disclosure = screen.getByText("Previous runs (1)").closest("details")!;
  expect(disclosure.open).toBe(false);
  fireEvent.click(screen.getByText("Previous runs (1)"));
  // jsdom does not consistently implement the native summary click default.
  disclosure.open = true;
  expect(disclosure.querySelector('a[href="/runs/old"]')).not.toBeNull();
  expect(document.querySelector('a[href="/runs/archived"]')).toBeNull();
  expect(document.querySelector('a[href="/runs/trash"]')).toBeNull();
  expect(screen.getByRole("link", { name: "Dashboard" }).getAttribute("href")).toBe("/workspace");
  expect(screen.getByRole("link", { name: "Archived runs" }).getAttribute("href")).toBe("/workspace#archive");
  expect(screen.getByRole("link", { name: "Trash" }).getAttribute("href")).toBe("/workspace#trash");
  expect(screen.getByRole("link", { name: /Other project/ })).toBeTruthy();
});

test("opens history when visiting an older run", async () => {
  route.path = "/runs/old";
  vi.mocked(api).mockResolvedValue(records);
  render(<Sidebar />);
  await screen.findByText("Previous runs (1)");
  const selected = document.querySelector('a[href="/runs/old"]')!;
  expect(selected.getAttribute("aria-current")).toBe("page");
  expect(selected.closest("details")?.open).toBe(true);
});

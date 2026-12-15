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
  status: "blocked", lineage_id: "example-lineage", total_price: null, currency: null, ...extra,
});
const records = [
  run("old", "2026-12-13T10:00:00Z"),
  run("new", "2026-12-14T10:00:00Z", { status: "running" }),
  run("archived", "2026-12-14T11:00:00Z", { visibility: "archived" }),
  run("trash", "2026-12-14T12:00:00Z", { visibility: "trash" }),
  run("other", "2026-12-12T10:00:00Z", { project_name: "Other project", lineage_id: "other-lineage" }),
];
afterEach(() => { cleanup(); vi.resetAllMocks(); route.path = "/workspace"; });

test("shows exactly one link per project and never nests past runs in navigation", async () => {
  vi.mocked(api).mockResolvedValue(records);
  render(<Sidebar />);
  const latest = await screen.findByRole("link", { name: /Example project/ });
  expect(latest.getAttribute("href")).toBe("/runs/new");
  expect(document.querySelector('a[href="/runs/old"]')).toBeNull();
  expect(document.querySelector('a[href="/runs/archived"]')).toBeNull();
  expect(document.querySelector('a[href="/runs/trash"]')).toBeNull();
  expect(screen.getByRole("link", { name: "Dashboard" }).getAttribute("href")).toBe("/workspace");
  expect(screen.getByRole("link", { name: "Archived runs" }).getAttribute("href")).toBe("/workspace#archive");
  expect(screen.getByRole("link", { name: "Trash" }).getAttribute("href")).toBe("/workspace#trash");
  expect(screen.getByRole("link", { name: /Other project/ })).toBeTruthy();
});

test("keeps the project highlighted when reading an older version", async () => {
  route.path = "/runs/old";
  vi.mocked(api).mockResolvedValue(records);
  render(<Sidebar />);
  const project = await screen.findByRole("link", { name: /Example project/ });
  expect(project.getAttribute("data-project-current")).toBe("true");
  expect(project.getAttribute("href")).toBe("/runs/new");
  expect(project.getAttribute("aria-current")).toBeNull();
});

test("matching project and customer labels are grouped for display only", async () => {
  vi.mocked(api).mockResolvedValue([...records, run("independent", "2026-12-15T10:00:00Z", { lineage_id: "independent" })]);
  render(<Sidebar />);
  await screen.findByRole("link", { name: /Other project/ });
  expect(screen.getAllByRole("link", { name: /Example project/ }).map((link) => link.getAttribute("href")))
    .toEqual(["/runs/independent"]);
});

test("mobile menu can be opened and closed with Escape", async () => {
  vi.mocked(api).mockResolvedValue([]);
  render(<Sidebar />);
  const menu = screen.getByRole("button", { name: "Menu" });
  fireEvent.click(menu);
  expect(menu.getAttribute("aria-expanded")).toBe("true");
  fireEvent.keyDown(screen.getByRole("navigation", { name: "Projects" }), { key: "Escape" });
  expect(menu.getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(menu);
});


test("keeps identical project names separate for different customers", async () => {
  vi.mocked(api).mockResolvedValue([...records, run("different-customer", "2026-12-15T10:00:00Z",
    { customer_name: "Different customer", lineage_id: "different-customer" })]);
  render(<Sidebar />);
  await screen.findByRole("link", { name: /Other project/ });
  expect(screen.getAllByRole("link", { name: /Example project/ })).toHaveLength(2);
});

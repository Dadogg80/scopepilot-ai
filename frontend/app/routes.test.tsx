import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import Home from "@/app/page";
import Dashboard from "@/app/workspace/page";
import { AppShell } from "@/components/app-shell";
import { api } from "@/lib/api";
import { listDrafts } from "@/lib/meeting-drafts";

const navigation = vi.hoisted(() => ({ path: "/", replace: vi.fn() }));
vi.mock("next/navigation", () => ({
  usePathname: () => navigation.path,
  useRouter: () => ({ replace: navigation.replace }),
}));
vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: React.ComponentProps<"a"> & { prefetch?: boolean }) =>
    <a href={href} {...props}>{children}</a>,
}));
vi.mock("@/lib/api", () => ({ api: vi.fn().mockResolvedValue([]), json: vi.fn() }));
vi.mock("@/lib/meeting-drafts", () => ({ listDrafts: vi.fn().mockResolvedValue([]) }));

beforeEach(() => {
  navigation.path = "/";
  window.history.replaceState(null, "", "/");
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

test("home presents the workflow without mounting workspace data access", () => {
  render(<AppShell><Home /></AppShell>);
  expect(screen.getByRole("heading", { name: /from meeting to proposal/i })).toBeTruthy();
  expect(screen.getAllByRole("link", { name: /open workspace/i })).toHaveLength(1);
  expect(screen.getByRole("link", { name: /open workspace/i }).getAttribute("href")).toBe("/workspace");
  expect(screen.queryByRole("navigation", { name: "Projects" })).toBeNull();
  expect(api).not.toHaveBeenCalled();
  expect(fetch).not.toHaveBeenCalled();
  expect(listDrafts).not.toHaveBeenCalled();
});

test("workspace loads the dashboard and existing direct routes retain the app shell", async () => {
  navigation.path = "/workspace";
  const { rerender } = render(<AppShell><Dashboard /></AppShell>);
  expect(await screen.findByText("No runs yet")).toBeTruthy();
  expect(api).toHaveBeenCalledWith("/runs");
  expect(screen.getByRole("link", { name: "Dashboard" }).getAttribute("aria-current")).toBe("page");
  navigation.path = "/runs/example/review";
  rerender(<AppShell><p>Direct review route</p></AppShell>);
  expect(screen.getByText("Direct review route")).toBeTruthy();
  expect(screen.getByRole("navigation", { name: "Projects" })).toBeTruthy();
});

test("returning home removes workspace data and does not request it again", async () => {
  vi.mocked(api).mockResolvedValue([{
    id: "example-run", customer_name: "Example customer", project_name: "Example project",
    created_at: "2026-01-01T00:00:00Z", status: "blocked", total_price: null, currency: null,
  }]);
  navigation.path = "/workspace";
  const { rerender } = render(<AppShell><Dashboard /></AppShell>);
  expect(await screen.findAllByText("Example customer")).not.toHaveLength(0);
  navigation.path = "/";
  rerender(<AppShell><Home /></AppShell>);
  const apiCalls = vi.mocked(api).mock.calls.length;
  const fetchCalls = vi.mocked(fetch).mock.calls.length;
  window.dispatchEvent(new Event("focus"));
  expect(screen.queryByText("Example customer")).toBeNull();
  expect(screen.queryByText("Example project")).toBeNull();
  expect(api).toHaveBeenCalledTimes(apiCalls);
  expect(fetch).toHaveBeenCalledTimes(fetchCalls);
});

test.each(["#all-runs", "#archive", "#trash"])("preserves old dashboard link %s", async (hash) => {
  window.history.replaceState(null, "", `/${hash}`);
  render(<AppShell><Home /></AppShell>);
  await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith(`/workspace${hash}`));
  expect(api).not.toHaveBeenCalled();
  expect(fetch).not.toHaveBeenCalled();
});

test("ordinary home fragments do not redirect to the dashboard", () => {
  window.history.replaceState(null, "", "/#content");
  render(<AppShell><Home /></AppShell>);
  expect(navigation.replace).not.toHaveBeenCalled();
});

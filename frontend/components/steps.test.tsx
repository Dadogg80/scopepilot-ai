import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { Steps } from "./steps";

test("shows all eight agents with their status", () => {
  const { container } = render(<Steps steps={[{ name: "meeting-intelligence-agent", status: "done" }]} />);
  const items = [...container.querySelectorAll("li")];

  expect(items).toHaveLength(8);
  expect(items[0].getAttribute("data-status")).toBe("done");
  expect(items[7].dataset.status).toBe("waiting");
});

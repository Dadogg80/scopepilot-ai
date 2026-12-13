import { expect, test } from "vitest";
import { groupReasons } from "@/lib/blocking";
import { DISCOVERY, guideText, QUESTION_COUNT } from "@/lib/discovery";
import { customerEmail, withAnswers } from "@/lib/questions";

test("the same wording is shown once, with how many times it came", () => {
  const groups = groupReasons([
    "Proposal: forbidden wording: 'cost'",
    "Proposal: forbidden wording: 'cost'",
    "Proposal: forbidden wording: 'margin'",
    "Risk & Quality: FR-4 has no task",
    "The scope has no must-have requirements",
  ]);

  expect(groups).toEqual([
    { source: "Proposal", text: "forbidden wording: 'cost'", count: 2 },
    { source: "Proposal", text: "forbidden wording: 'margin'", count: 1 },
    { source: "Risk & Quality", text: "FR-4 has no task", count: 1 },
    { source: "Scope", text: "The scope has no must-have requirements", count: 1 },
  ]);
});

test("every question has text in both languages and a unique id", () => {
  const questions = DISCOVERY.flatMap((theme) => theme.questions);

  expect(new Set(questions.map((q) => q.id)).size).toBe(QUESTION_COUNT);
  for (const item of [...questions.map((q) => q.text), ...DISCOVERY.map((t) => t.title)]) {
    expect(item.en.trim() && item.no.trim()).toBeTruthy();
  }
  expect(guideText("no", [questions[0].id])).toContain(`- [x] ${questions[0].text.no}`);
});

test("answers are added to the transcript, and empty ones are left out", () => {
  const text = withAnswers("[00:00] Hello\n", [
    { question: "Budget?", answer: " 50 000 EUR " },
    { question: "Deadline?", answer: "  " },
  ]);

  expect(text).toBe("[00:00] Hello\n\n[Clarifications from the customer, added after the meeting]\nQ: Budget?\nA: 50 000 EUR\n");
  expect(withAnswers("Same", [{ question: "Q", answer: "" }])).toBe("Same");
  expect(customerEmail("Portal", ["Budget?", "Deadline?"])).toContain("1. Budget?\n2. Deadline?");
});

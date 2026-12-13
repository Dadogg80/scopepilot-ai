export type Answered = { question: string; answer: string };

/** The transcript with the customer's answers added at the end, so that the agents read them with the meeting. */
export function withAnswers(transcript: string, answered: Answered[]): string {
  const lines = answered.filter((item) => item.answer.trim()).map((item) => `Q: ${item.question}\nA: ${item.answer.trim()}`);
  if (!lines.length) return transcript;
  return `${transcript.trimEnd()}\n\n[Clarifications from the customer, added after the meeting]\n${lines.join("\n")}\n`;
}

/** A plain draft to paste into an email client. */
export function customerEmail(project: string, questions: string[]): string {
  const list = questions.map((text, i) => `${i + 1}. ${text}`).join("\n");
  return `Subject: Questions about ${project || "the project"}\n\nHello,\n\nThank you for the meeting. To complete the proposal we need answers to the following:\n\n${list}\n\nBest regards`;
}

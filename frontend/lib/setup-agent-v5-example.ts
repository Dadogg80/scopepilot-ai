import type { SetupV5Response } from "./setup-agent-v5";

function field<T extends string | number>(value: T | null, rawValue: string | null = value === null ? null : String(value),
  sourceReference: string | null = null) {
  return { value, rawValue, sourceReference };
}

/** Synthetic reproduction of the v5 mixed-currency Playground test. */
export const setupV5Example: SetupV5Response = {
  runId: null, agentId: "setup-agent", taskId: null, projectId: null, scopeId: null, inputVersion: null,
  status: "needs_clarification",
  result: {
    summary: "Review two missing NOK rates and the suggested margin.",
    companyPricingProposal: {
      version: "company-pricing-proposal/v1",
      approval: "owner_required",
      company: { name: field("Example Consulting AS"), address: field<string>(null), registrationNumber: field<string>(null) },
      rateCard: {
        intendedStatus: "active",
        currency: field("NOK"),
        roles: [
          { id: "senior developer", role: field("Senior developer"), hourlySalesRate: field(1200, "1 200 NOK per hour", "TEST-1"), currency: field("NOK", "NOK", "TEST-1") },
          { id: "designer", role: field("Designer"), hourlySalesRate: field<number>(null, "90 EUR per hour", "TEST-2"), currency: field("EUR", "EUR", "TEST-2") },
          { id: "tester", role: field("Tester"), hourlySalesRate: field<number>(null), currency: field<string>(null) },
        ],
      },
      targetMarginPercent: { ...field(35, null), origin: "suggested_default" },
    },
  },
  sourceReferences: ["TEST-1", "TEST-2"], assumptions: [], risks: [],
  openQuestions: ["What new NOK hourly rate should replace the Designer EUR rate?", "What is the Tester NOK hourly rate?"],
  warnings: ["The Designer rate is not in NOK."],
  approvalRequired: true,
  nextActions: ["Review and complete the proposal. No configuration has been changed."],
};

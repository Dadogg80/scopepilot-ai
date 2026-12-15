import { expect, test } from "vitest";
import { mapSetupAgentV2, type ProposedRecord } from "./company-pricing-proposal";

const records: ProposedRecord[] = [
  { key: "company.name", value: "Example AS", sourceReference: "company-source" },
  { key: "rateCard.currency", value: "NOK", sourceReference: "card-source" },
  { key: "rateCard.roles.dev.role", value: "Developer", sourceReference: "role-source" },
  { key: "rateCard.roles.dev.hourlySalesRate", value: "1200.50", sourceReference: "rate-source" },
  { key: "rateCard.roles.dev.currency", value: "NOK", sourceReference: "currency-source" },
];

test("maps supported v2 records while preserving the envelope, source references and unknowns", () => {
  const envelope = {
    runId: "synthetic-run",
    agentId: "setup-agent",
    taskId: "synthetic-task",
    projectId: "synthetic-project",
    scopeId: "synthetic-scope",
    inputVersion: "v1",
    status: "needs_clarification",
    result: {
      proposedRecords: [
        ...records, { key: "other.field", value: "example", sourceReference: "other-source" },
      ],
      extraResult: "synthetic metadata",
    },
    sourceReferences: ["synthetic-document"],
    assumptions: ["synthetic assumption"],
    openQuestions: ["synthetic question"],
    risks: [],
    warnings: ["synthetic warning"],
    approvalRequired: false,
    nextActions: ["synthetic next action"],
  };
  const result = mapSetupAgentV2(envelope);
  expect(result.envelope).toBe(envelope);
  expect(result.envelope.status).toBe("needs_clarification");
  expect(result.envelope.sourceReferences).toEqual(["synthetic-document"]);
  expect(result.envelope.result.extraResult).toBe("synthetic metadata");
  expect(result.proposal.version).toBe("company-pricing-proposal/v1");
  expect(result.proposal.approval).toBe("owner_required");
  expect(result.proposal.company.address).toEqual({ value: null, rawValue: null, sourceReference: null });
  expect(result.proposal.company.registrationNumber.value).toBeNull();
  expect(result.proposal.rateCard.roles[0].hourlySalesRate).toEqual({
    value: 1200.5, rawValue: "1200.50", sourceReference: "rate-source",
  });
  expect(result.proposal.targetMarginPercent).toEqual({
    value: 35, rawValue: null, sourceReference: null, origin: "suggested_default",
  });
  expect(result.issues).toEqual([]);
  expect(result.unmappedRecords).toEqual([envelope.result.proposedRecords[5]]);
});

test.each(["", "0", "-10", "NaN", "1e3", "Infinity"])("blocks invalid rate %s without losing its source or raw value", (value) => {
  const changed = records.map((record) => record.key.endsWith("hourlySalesRate") ? { ...record, value } : record);
  const result = mapSetupAgentV2({ result: { proposedRecords: changed } });
  expect(result.issues.some((issue) => issue.key.endsWith("hourlySalesRate"))).toBe(true);
  expect(result.proposal.rateCard.roles[0].hourlySalesRate).toMatchObject({ rawValue: value, sourceReference: "rate-source" });
});

test("blocks mixed, missing, or non-NOK currencies without converting amounts", () => {
  for (const currency of ["EUR", ""]) {
    const changed = records.map((record) => record.key === "rateCard.roles.dev.currency" ? { ...record, value: currency } : record);
    const result = mapSetupAgentV2({ result: { proposedRecords: changed } });
    expect(result.issues.some((issue) => issue.key === "rateCard.roles.dev.currency")).toBe(true);
    expect(result.proposal.rateCard.roles[0].hourlySalesRate.value).toBe(1200.5);
  }
  const result = mapSetupAgentV2({ result: { proposedRecords: records.map((record) =>
    record.key === "rateCard.currency" ? { ...record, value: "EUR" } : record) } });
  expect(result.issues.some((issue) => issue.key === "rateCard.currency")).toBe(true);
});

test("validates every role independently and leaves a missing currency unknown", () => {
  const result = mapSetupAgentV2({ result: { proposedRecords: [
    ...records,
    { key: "rateCard.roles.design.role", value: "Designer", sourceReference: "role-source" },
    { key: "rateCard.roles.design.hourlySalesRate", value: "900", sourceReference: "rate-source" },
  ] } });
  expect(result.proposal.rateCard.roles).toHaveLength(2);
  expect(result.proposal.rateCard.roles[1].currency.value).toBeNull();
  expect(result.issues.map((issue) => issue.key)).toContain("rateCard.roles.design.currency");
});

test("preserves explicit unknown margin and rejects duplicate records instead of choosing one", () => {
  const result = mapSetupAgentV2({ result: { proposedRecords: [
    ...records,
    { key: "targetMarginPercent", value: "", sourceReference: "margin-source" },
    { key: "company.name", value: "Other AS", sourceReference: "other-source" },
  ] } });
  expect(result.proposal.company.name.value).toBeNull();
  expect(result.proposal.targetMarginPercent).toEqual({ value: null, rawValue: "", sourceReference: "margin-source", origin: "provided" });
  expect(result.issues.some((issue) => issue.message.includes("Duplicate"))).toBe(true);
  expect(result.issues.some((issue) => issue.key === "targetMarginPercent")).toBe(true);
});

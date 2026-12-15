import { expect, test } from "vitest";
import { mapSetupAgentV2 } from "./company-pricing-proposal";
import { prepareSetupV5Preview } from "./setup-agent-v5";
import { setupV5Example } from "./setup-agent-v5-example";

test("keeps exact v5 evidence and does not reuse a foreign amount in the preview", () => {
  const prepared = prepareSetupV5Preview(setupV5Example);
  const { proposal, issues } = mapSetupAgentV2({ result: { proposedRecords: prepared.records } });
  expect(prepared.response).toBe(setupV5Example);
  expect(prepared.evidence.status).toBe("needs_clarification");
  expect(prepared.evidence.suppliedRates).toEqual(["Designer: 90 EUR per hour"]);
  expect(proposal.approval).toBe("owner_required");
  expect(proposal.rateCard.roles.map((role) => [role.id, role.hourlySalesRate.value, role.currency.value])).toEqual([
    ["v5-1", 1200, "NOK"], ["v5-2", null, "EUR"], ["v5-3", null, null],
  ]);
  expect(proposal.rateCard.roles[0].hourlySalesRate.sourceReference).toBe("TEST-1");
  expect(proposal.targetMarginPercent).toMatchObject({ value: 35, origin: "suggested_default" });
  expect(issues.map((issue) => issue.key)).toContain("rateCard.roles.v5-2.currency");
});

test("uses the validated numeric value rather than reparsing raw evidence and keeps an explicit 32 percent margin", () => {
  const response = structuredClone(setupV5Example);
  response.status = "ready";
  const proposal = response.result.companyPricingProposal;
  proposal.rateCard.roles = proposal.rateCard.roles.slice(0, 1);
  proposal.targetMarginPercent = { value: 32, rawValue: "32%", origin: "provided", sourceReference: "TEST-3" };
  const output = prepareSetupV5Preview(response);
  const { proposal: preview, issues } = mapSetupAgentV2({ result: { proposedRecords: output.records } });
  expect(issues).toEqual([]);
  expect(preview.targetMarginPercent).toMatchObject({ value: 32, origin: "provided", sourceReference: "TEST-3" });
  expect(output.response.result.companyPricingProposal.targetMarginPercent.rawValue).toBe("32%");
  expect(preview.company.address.value).toBeNull();
  expect(preview.company.registrationNumber.value).toBeNull();
});

test("rejects drifted envelopes, invalid field types and model claims of approval", () => {
  expect(() => prepareSetupV5Preview({ ...setupV5Example, status: undefined })).toThrow(/v5 schema/);
  expect(() => prepareSetupV5Preview({ ...setupV5Example, approvalRequired: false })).toThrow(/v5 schema/);
  expect(() => prepareSetupV5Preview({ ...setupV5Example, agentId: "other-agent" })).toThrow(/Unexpected Setup agent/);
  const bad = structuredClone(setupV5Example);
  Object.assign(bad.result.companyPricingProposal, { currency: "NOK" });
  expect(() => prepareSetupV5Preview(bad)).toThrow(/v5 schema/);
  expect(() => prepareSetupV5Preview({
    ...setupV5Example, result: { ...setupV5Example.result, proposedRecords: [] },
  })).toThrow(/v5 schema/);
  const typeDrift = structuredClone(setupV5Example);
  Object.assign(typeDrift.result.companyPricingProposal.rateCard.roles[0].hourlySalesRate, { value: "1200" });
  expect(() => prepareSetupV5Preview(typeDrift)).toThrow(/v5 schema/);
});

test("rejects repeated proposal role identifiers instead of hiding collisions", () => {
  const response = structuredClone(setupV5Example);
  response.result.companyPricingProposal.rateCard.roles[1].id = response.result.companyPricingProposal.rateCard.roles[0].id;
  expect(() => prepareSetupV5Preview(response)).toThrow(/duplicate Setup proposal role IDs/);
});

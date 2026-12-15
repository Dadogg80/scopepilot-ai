import contract from "./setup-agent-v5-schema.json";
import type { CompanyPricingProposal, ProposalField, ProposedRecord } from "./company-pricing-proposal";

type ProposalStatus = "ready" | "needs_clarification" | "blocked";

export type SetupV5Response = {
  runId: string | null;
  agentId: string | null;
  taskId: string | null;
  projectId: string | null;
  scopeId: string | null;
  inputVersion: string | null;
  status: ProposalStatus;
  result: { summary: string; companyPricingProposal: CompanyPricingProposal };
  sourceReferences: string[];
  assumptions: string[];
  openQuestions: string[];
  risks: string[];
  warnings: string[];
  approvalRequired: true;
  nextActions: string[];
};

type SchemaNode = {
  type: string | string[];
  required?: string[];
  enum?: readonly unknown[];
  properties?: Record<string, SchemaNode>;
  items?: SchemaNode;
  additionalProperties?: boolean;
};

/** Validate the exact subset used in the checked-in Foundry schema. */
function matchesSchema(value: unknown, schema: SchemaNode): boolean {
  const kind = value === null ? "null" : Array.isArray(value) ? "array" : typeof value;
  if (![schema.type].flat().includes(kind)) return false;
  if (schema.enum && !schema.enum.includes(value)) return false;
  if (kind === "number" && !Number.isFinite(value)) return false;
  if (Array.isArray(value)) {
    return !!schema.items && value.every((entry) => matchesSchema(entry, schema.items!));
  }
  if (kind !== "object") return true;
  const row = value as Record<string, unknown>;
  const props = schema.properties ?? {};
  return (schema.required ?? []).every((key) => Object.hasOwn(row, key))
    && Object.entries(row).every(([key, entry]) => Object.hasOwn(props, key)
      ? matchesSchema(entry, props[key])
      : schema.additionalProperties !== false);
}

export type SetupV5PreviewEvidence = {
  status: ProposalStatus;
  questions: string[];
  suppliedRates: string[];
};

/** Validates the wire response; the editable preview is a separate, no-write projection. */
export function prepareSetupV5Preview(response: unknown): {
  response: SetupV5Response;
  records: ProposedRecord[];
  evidence: SetupV5PreviewEvidence;
} {
  if (!matchesSchema(response, contract.schema)) {
    throw new Error("Setup response does not match the v5 schema.");
  }
  const envelope = response as SetupV5Response;
  if (envelope.agentId !== "setup-agent") throw new Error("Unexpected Setup agent.");
  const { company, rateCard, targetMarginPercent } = envelope.result.companyPricingProposal;
  const ids = rateCard.roles.map(({ id }) => id.trim());
  if (ids.some((id) => !id) || new Set(ids).size !== ids.length) {
    throw new Error("Missing or duplicate Setup proposal role IDs.");
  }
  const records: ProposedRecord[] = [];
  function add(key: string, field: ProposalField<string | number>, value = field.value) {
    records.push({ key, value: value === null ? "" : String(value), sourceReference: field.sourceReference ?? "" });
  }
  add("company.name", company.name);
  add("company.address", company.address);
  add("company.registrationNumber", company.registrationNumber);
  add("rateCard.currency", rateCard.currency);
  if (targetMarginPercent.origin === "provided") {
    add("targetMarginPercent", targetMarginPercent);
  } else if (targetMarginPercent.value !== 35) {
    throw new Error("Unexpected suggested margin; only the 35% policy default is supported.");
  }
  const suppliedRates: string[] = [];
  rateCard.roles.forEach((row, index) => {
    // Foundry's proposal-local labels may contain spaces. Never trust them as DOM IDs or editable record keys.
    const prefix = `rateCard.roles.v5-${index + 1}`;
    if (row.hourlySalesRate.rawValue && row.currency.value !== "NOK") {
      suppliedRates.push(`${row.role.value ?? `Role ${index + 1}`}: ${row.hourlySalesRate.rawValue}`);
    }
    add(`${prefix}.role`, row.role);
    add(`${prefix}.currency`, row.currency);
    // Preserve the foreign amount as evidence, never in the editable NOK amount field.
    add(`${prefix}.hourlySalesRate`, row.hourlySalesRate,
      row.currency.value === "NOK" && rateCard.currency.value === "NOK" ? row.hourlySalesRate.value : null);
  });
  return {
    response: envelope,
    records,
    evidence: { status: envelope.status, questions: envelope.openQuestions, suppliedRates },
  };
}

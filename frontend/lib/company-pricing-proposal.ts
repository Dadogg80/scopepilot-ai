export type ProposedRecord = {
  key: string;
  value: string;
  sourceReference: string;
};

export type SetupAgentV2Envelope = { result: { proposedRecords: ProposedRecord[] } };

export type ProposalField<T> = {
  value: T | null;
  rawValue: string | null;
  sourceReference: string | null;
};

export type CompanyPricingProposal = {
  version: "company-pricing-proposal/v1";
  approval: "owner_required";
  company: {
    name: ProposalField<string>;
    address: ProposalField<string>;
    registrationNumber: ProposalField<string>;
  };
  rateCard: {
    intendedStatus: "active";
    currency: ProposalField<string>;
    roles: {
      id: string;
      role: ProposalField<string>;
      hourlySalesRate: ProposalField<number>;
      currency: ProposalField<string>;
    }[];
  };
  targetMarginPercent: ProposalField<number> & { origin: "suggested_default" | "provided" };
};

export type ProposalIssue = { key: string; message: string };

const roleKey = /^rateCard\.roles\.([a-zA-Z0-9_-]+)\.(role|hourlySalesRate|currency)$/;
const scalarKeys = new Set([
  "company.name", "company.address", "company.registrationNumber",
  "rateCard.currency", "targetMarginPercent",
]);

/** Converts only the documented keys; the original envelope is returned unchanged. */
export function mapSetupAgentV2<T extends SetupAgentV2Envelope>(envelope: T) {
  const records = new Map<string, ProposedRecord>();
  const duplicateKeys = new Set<string>();
  const roleIds = new Set<string>();
  const unmappedRecords: ProposedRecord[] = [];

  for (const record of envelope.result.proposedRecords) {
    const roleMatch = roleKey.exec(record.key);
    if (!scalarKeys.has(record.key) && !roleMatch) {
      unmappedRecords.push(record);
      continue;
    }
    if (roleMatch) roleIds.add(roleMatch[1]);
    if (records.has(record.key)) duplicateKeys.add(record.key);
    else records.set(record.key, record);
  }

  const issues: ProposalIssue[] = Array.from(duplicateKeys, (key) => ({
    key, message: "Duplicate proposal records must be resolved.",
  }));
  function field<TValue>(key: string, parse: (value: string) => TValue | null): ProposalField<TValue> {
    const record = records.get(key);
    return {
      value: !record || duplicateKeys.has(key) || !record.value.trim() ? null : parse(record.value.trim()),
      rawValue: record?.value ?? null,
      sourceReference: record?.sourceReference || null,
    };
  }
  const text = (value: string) => value;
  const number = (value: string) => {
    if (!/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(value)) return null;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  };
  const margin = field("targetMarginPercent", number);
  const proposal: CompanyPricingProposal = {
    version: "company-pricing-proposal/v1",
    approval: "owner_required",
    company: {
      name: field("company.name", text),
      address: field("company.address", text),
      registrationNumber: field("company.registrationNumber", text),
    },
    rateCard: {
      intendedStatus: "active",
      currency: field("rateCard.currency", text),
      roles: Array.from(roleIds, (id) => ({
        id,
        role: field(`rateCard.roles.${id}.role`, text),
        hourlySalesRate: field(`rateCard.roles.${id}.hourlySalesRate`, number),
        currency: field(`rateCard.roles.${id}.currency`, text),
      })),
    },
    targetMarginPercent: records.has("targetMarginPercent")
      ? { ...margin, origin: "provided" }
      : { value: 35, rawValue: null, sourceReference: null, origin: "suggested_default" },
  };

  if (!proposal.company.name.value) issues.push({ key: "company.name", message: "Enter a company name." });
  if (proposal.rateCard.currency.value !== "NOK") {
    issues.push({ key: "rateCard.currency", message: "The active rate card must be in NOK." });
  }
  const target = proposal.targetMarginPercent.value;
  if (target === null || target < 0 || target >= 100) {
    issues.push({ key: "targetMarginPercent", message: "Enter a target margin from 0 up to, but not including, 100%." });
  }
  if (!proposal.rateCard.roles.length) {
    issues.push({ key: "rateCard.roles", message: "Add at least one role and hourly sales rate." });
  }
  const names = new Set<string>();
  for (const role of proposal.rateCard.roles) {
    const prefix = `rateCard.roles.${role.id}`;
    const name = role.role.value?.toLocaleLowerCase();
    if (!name) issues.push({ key: `${prefix}.role`, message: "Enter a role." });
    else if (names.has(name)) issues.push({ key: `${prefix}.role`, message: "Each role must be unique." });
    if (name) names.add(name);
    if (role.hourlySalesRate.value === null || role.hourlySalesRate.value <= 0) {
      issues.push({ key: `${prefix}.hourlySalesRate`, message: "Enter an hourly sales rate greater than zero." });
    }
    if (role.currency.value !== "NOK") {
      issues.push({ key: `${prefix}.currency`, message: role.currency.value
        ? `This rate is in ${role.currency.value}; replace it with a new NOK rate.`
        : "Specify NOK for this hourly sales rate." });
    }
  }
  return { envelope, proposal, issues, unmappedRecords };
}

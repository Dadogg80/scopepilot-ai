import { CompanyPricingPreview } from "@/components/company-pricing-preview";
import { prepareSetupV5Preview } from "@/lib/setup-agent-v5";
import { setupV5Example } from "@/lib/setup-agent-v5-example";

export const metadata = { title: "Company & Pricing Setup · ScopePilot AI" };

export default function CompanyPricingPage() {
  const { records, evidence } = prepareSetupV5Preview(setupV5Example);
  return <CompanyPricingPreview initialRecords={records} evidence={evidence} />;
}

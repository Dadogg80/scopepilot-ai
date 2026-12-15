import { CompanyPricingPreview } from "@/components/company-pricing-preview";
import { prepareSetupV5Preview } from "@/lib/setup-agent-v5";
import { setupV5Example } from "@/lib/setup-agent-v5-example";

export const dynamic = "force-dynamic";

export const metadata = { title: "Company & Pricing Setup · ScopePilot AI" };

export default function CompanyPricingPage() {
  const { records, evidence } = prepareSetupV5Preview(setupV5Example);
  return (
    <CompanyPricingPreview
      initialRecords={records}
      evidence={evidence}
      liveTestEnabled={process.env.SETUP_FOUNDRY_SMOKE_TEST === "1"}
      resourceCostEnabled={process.env.SETUP_RESOURCE_COST_PREVIEW === "1"}
      setupCostChatEnabled={process.env.SETUP_COST_CHAT === "1"}
      setupCostSaveEnabled={process.env.SETUP_COST_SAVE === "1"}
    />
  );
}

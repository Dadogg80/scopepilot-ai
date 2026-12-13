import type { NextConfig } from "next";

const config: NextConfig = {
  // Keeps the dev badge off the sidebar footer.
  devIndicators: { position: "bottom-right" },
};

export default config;

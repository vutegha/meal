import base from "./playwright.config";
export default {
  ...base,
  projects: [{ name: "chromium", testIgnore: /hors-ligne/, use: { launchOptions: { executablePath: "/opt/pw-browsers/chromium" } } }],
  webServer: (base.webServer as unknown[]).slice(0, 2),
};

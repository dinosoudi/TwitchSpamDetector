export default {
  testMatch: "**/*.spec.js",
  use: { channel: "msedge", baseURL: "http://localhost:5173" },
  webServer: {
    command: "npm run dev",
    url: "http://localhost:5173",
    reuseExistingServer: true,
  },
};

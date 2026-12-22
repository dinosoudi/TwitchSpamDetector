import { test, expect } from "@playwright/test";
test("ocho pantallas, permisos y filtros", async ({ page }) => {
  let logged = false,
    filtered = false;
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/api/v1/**", async (route) => {
    const req = route.request(),
      url = new URL(req.url()),
      path = url.pathname.slice(7);
    if (path === "/auth/me" && !logged)
      return route.fulfill({ status: 401, json: {} });
    if (req.method() === "POST")
      expect(req.headers()["x-csrf-token"]).toBe("token");
    if (url.searchParams.get("status") === "PENDING_REVIEW") filtered = true;
    const data = {
      "/auth/me": {
        id: "1",
        display_name: "Cuenta",
        scopes: [],
        csrf_token: "token",
      },
      "/channels/resolve": { id: "2", login: "canal", display_name: "Canal" },
      "/channels/2/permissions": { can_activate: false, can_read_chat: true },
      "/channels/2/settings": {
        allowed_domains: [],
        allowed_urls: [],
        contextual_terms: [],
        moderation_context: "",
      },
      "/catalogs/rules": [{ id: 1, name: "Enlaces", timeout_seconds: 60 }],
      "/monitoring-sessions": {
        items: [
          {
            id: "3",
            mode: "OBSERVATION",
            source: "TWITCH",
            status: "RUNNING",
            connection_status: "CONNECTED",
            started_at: new Date(),
          },
        ],
      },
      "/monitoring-sessions/3/statistics": {
        messages_received: 120,
        rule_counts: [],
      },
    };
    await route.fulfill({
      json: data[path] ?? { items: [], total: 0, page: 1, page_size: 25 },
    });
  });
  await page.goto("/login");
  await expect(
    page.getByText("Continuar con Twitch", { exact: false }),
  ).toBeVisible();
  logged = true;
  await page.goto("/channels/select");
  await page.getByPlaceholder("Login o URL de Twitch").fill("canal");
  await page.getByText("Buscar canal").click();
  await page.getByText("Abrir dashboard", { exact: false }).click();
  await expect(page.getByText("120")).toBeVisible();
  await expect(page.getByText("Activar sanciones")).toBeDisabled();
  for (const name of ["Casos", "Sanciones", "Historial", "Reglas", "Ajustes"]) {
    await page.locator("nav").getByText(name).click();
    await expect(
      page.getByRole("heading", { name, exact: true }),
    ).toBeVisible();
    if (name === "Casos") {
      await page.getByLabel("Estado").selectOption("PENDING_REVIEW");
      await page.getByText("Buscar", { exact: true }).click();
      await expect.poll(() => filtered).toBe(true);
    }
  }
  await expect(page.getByText("Guardar cambios")).toBeVisible();
  expect(errors).toEqual([]);
});

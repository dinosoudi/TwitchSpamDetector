import test from "node:test";
import assert from "node:assert/strict";
import { canChangeMode, recordFilters } from "../moderation.ts";

const live = {
  source: "TWITCH",
  status: "RUNNING",
  mode: "OBSERVATION",
  connection_status: "CONNECTED",
};

for (const [name, overrides, permission, expected] of [
  ["permite activar con permiso y conexión", {}, true, true],
  ["bloquea mientras se consultan permisos", {}, undefined, false],
  ["bloquea sin permiso", {}, false, false],
  ["bloquea simulación", { source: "SIMULATED" }, true, false],
  ["bloquea sesión detenida", { status: "STOPPED" }, true, false],
  ["bloquea reconexión", { connection_status: "RECONNECTING" }, true, false],
  [
    "permite volver a observación sin permisos",
    { mode: "ACTIVE" },
    false,
    true,
  ],
]) {
  test(name, () => {
    assert.equal(
      canChangeMode({ ...live, ...overrides }, permission),
      expected,
    );
  });
}

test("conserva fuente y caracteres especiales y omite filtros vacíos", () => {
  const form = new FormData();
  form.set("source", "SIMULATED");
  form.set("q", "  Sol & Luna+1 ");
  form.set("status", "   ");
  form.set("from", "");
  assert.deepEqual(
    Object.fromEntries(new URLSearchParams(recordFilters(form))),
    {
      source: "SIMULATED",
      q: "Sol & Luna+1",
    },
  );
});

test("convierte ambas fechas locales a UTC", () => {
  const form = new FormData();
  form.set("from", "2026-12-21T10:30");
  form.set("to", "2026-12-21T11:45");
  const params = new URLSearchParams(recordFilters(form));
  assert.equal(
    params.get("from"),
    new Date(2026, 11, 21, 10, 30).toISOString(),
  );
  assert.equal(params.get("to"), new Date(2026, 11, 21, 11, 45).toISOString());
});

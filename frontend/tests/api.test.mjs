import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import { auth, client, request } from "../api.ts";

afterEach(() => client.clear());

function respond(t, response) {
  client.setQueryData([auth], { csrf_token: "csrf-test" });
  return t.mock.method(globalThis, "fetch", async () => response);
}

test("GET usa el prefijo de la API y evita guardar datos en caché HTTP", async (t) => {
  const fetch = respond(t, Response.json({ items: [] }));
  assert.deepEqual(await request("/sanctions"), { items: [] });
  const [path, options] = fetch.mock.calls[0].arguments;
  assert.equal(path, "/api/v1/sanctions");
  assert.equal(options.method, "GET");
  assert.equal(options.cache, "no-store");
  assert.deepEqual(options.headers, {});
});

test("PATCH manda JSON con CSRF y acepta 204", async (t) => {
  const fetch = respond(t, new Response(null, { status: 204 }));
  const body = { status: "DISMISSED", reason: "contexto" };
  assert.equal(await request("/review", body, "PATCH"), undefined);
  const [, options] = fetch.mock.calls[0].arguments;
  assert.equal(options.method, "PATCH");
  assert.equal(options.headers["X-CSRF-Token"], "csrf-test");
  assert.equal(options.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(options.body), body);
});

test("la sesión de desarrollo solo manda la clave dev", async (t) => {
  const fetch = respond(t, Response.json({}));
  await request("/dev/session", {}, "POST", "dev-test");
  const [, options] = fetch.mock.calls[0].arguments;
  assert.equal(options.headers["X-Dev-Key"], "dev-test");
  assert.equal(options.headers["X-CSRF-Token"], undefined);
});

test("401 en identidad permite mostrar el login", async (t) => {
  respond(t, new Response(null, { status: 401 }));
  assert.equal(await request(auth), null);
});

test("una sesión vencida limpia datos privados y redirige al login", async (t) => {
  respond(t, Response.json({ message: "Sesión vencida" }, { status: 401 }));
  client.setQueryData(["/moderation-cases"], { items: [1] });
  const replace = t.mock.fn();
  globalThis.location = { replace };
  t.after(() => {
    delete globalThis.location;
  });
  await assert.rejects(request("/moderation-cases"), /Sesión vencida/);
  assert.equal(client.getQueryCache().getAll().length, 0);
  assert.deepEqual(replace.mock.calls[0].arguments, ["/login"]);
});

test("expone el error de permisos sin repetir la mutación", async (t) => {
  const fetch = respond(
    t,
    Response.json({ error: { message: "Sin permiso" } }, { status: 403 }),
  );
  await assert.rejects(request("/sanctions", { case_id: "1" }), /Sin permiso/);
  assert.equal(fetch.mock.callCount(), 1);
});

test("un error HTML del proxy se traduce en un mensaje con el código HTTP", async (t) => {
  respond(t, new Response("<html>Error</html>", { status: 502 }));
  await assert.rejects(request("/sanctions"), /solicitud \(502\)/);
});

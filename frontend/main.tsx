import { useState } from "react";
import { canChangeMode } from "./moderation";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import {
  BrowserRouter,
  Link,
  NavLink,
  Navigate,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  ShieldCheck,
  LayoutDashboard,
  Inbox,
  Gavel,
  History,
  BookOpen,
  Settings,
  LogOut,
  Radio,
  MessagesSquare,
  ScanSearch,
  Clock3,
  CheckCheck,
} from "lucide-react";
import {
  auth,
  cases,
  client,
  date,
  request,
  sessions,
  useAction,
  useApi,
  type Account,
  type Case,
  type Channel,
  type Page,
  type Rule,
  type Session,
} from "./api";
import { Cases, Feedback, Records, Tag } from "./records";
import "./style.css";
const routes = [
  ["dashboard", "Dashboard", LayoutDashboard],
  ["cases", "Casos", Inbox],
  ["sanctions", "Sanciones", Gavel],
  ["history", "Historial", History],
  ["rules", "Reglas", BookOpen],
  ["settings", "Ajustes", Settings],
] as const;
const brand = (
  <div className="brand">
    <ShieldCheck size={33} />
    Vigía
  </div>
);
function Login() {
  const a = useAction();
  return (
    <main className="welcome">
      <section>
        {brand}
        <h1>Modera tu chat de Twitch</h1>
        <p>
          Detecta spam, revisa mensajes y controla las sanciones de tu canal.
        </p>
        <a className="button" href="/api/v1/auth/twitch/login">
          Continuar con Twitch →
        </a>
        {location.search.includes("error") && (
          <p role="alert">No se completó la autorización.</p>
        )}
        {import.meta.env.DEV && (
          <details>
            <summary>Simulación local</summary>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const key = String(new FormData(e.currentTarget).get("key"));
                a.run(async () => {
                  const result = await request<{
                    channel: Channel;
                    account: Account;
                  }>("/dev/session", {}, "POST", key);
                  sessionStorage.setItem(
                    result.account.id,
                    JSON.stringify({ ...result.channel, synthetic: true }),
                  );
                  location.replace("/dashboard");
                });
              }}
            >
              <input
                name="key"
                required
                type="password"
                placeholder="DEV_KEY"
              />
              <button disabled={a.busy}>Entrar</button>
            </form>
          </details>
        )}
        <span role="alert">{a.error}</span>
      </section>
    </main>
  );
}
function App() {
  const me = useApi<Account>(auth);
  if (me.error)
    return (
      <main>
        <Feedback q={me} />
        <button onClick={() => me.refetch()}>Reintentar</button>
      </main>
    );
  if (me.isLoading) return <main>Cargando cuenta…</main>;
  return me.data ? <Panel key={me.data.id} account={me.data} /> : <Login />;
}
function Panel({ account }: { account: Account }) {
  const [channel, select] = useState<Channel | null>(() =>
    JSON.parse(sessionStorage.getItem(account.id) || "null"),
  );
  const nav = useNavigate(),
    path = useLocation().pathname,
    route = routes.find(([slug]) => path === "/" + slug);
  const a = useAction(),
    id = channel?.id,
    base = "/channels/" + id;
  const source = channel?.synthetic ? "SIMULATED" : "TWITCH";
  const permissions = useApi<{
    can_activate: boolean;
    can_read_chat: boolean;
    reason: string;
  }>(id ? base + "/permissions" : "");
  const last = useApi<Page<Session>>(
    id ? sessions + "?channel_id=" + id + "&page_size=1" : "",
    true,
  );
  const s = last.data?.items[0],
    running = s?.status === "RUNNING",
    active = running && s.mode === "ACTIVE";
  const rules = useApi<Rule[]>(id ? "/catalogs/rules" : "");
  const logout = (
    <button
      className="quiet"
      disabled={a.busy}
      onClick={() =>
        a.run(async () => {
          await request("/auth/logout", {});
          sessionStorage.removeItem(account.id);
          client.clear();
          location.replace("/login");
        })
      }
    >
      <LogOut size={16} />
      Cerrar sesión
    </button>
  );
  const authorize = (
    <button
      disabled={a.busy}
      className="quiet"
      onClick={() =>
        a.run(async () => {
          location.assign(
            (
              await request<{ authorization_url: string }>(
                "/auth/twitch/authorize-moderation",
                {},
              )
            ).authorization_url,
          );
        })
      }
    >
      Autorizar moderación
    </button>
  );
  function mode(session: Session, enable: boolean) {
    if (
      enable &&
      !confirm(
        "¿Activar sanciones reales en " +
          channel?.login +
          "? Las reglas deterministas podrán aplicar timeouts automáticamente.",
      )
    )
      return;
    a.run(async () => {
      await request(
        sessions + "/" + session.id + "/mode",
        { mode: enable ? "ACTIVE" : "OBSERVATION", confirm_active: enable },
        "PATCH",
      );
    });
  }
  const controls = (
    <section>
      <div className="row">
        <div>
          <h2>
            <Radio size={20} />{" "}
            {running ? "Monitoreo en curso" : "Monitoreo detenido"}
          </h2>
          <p>
            {running
              ? active
                ? "Activo · Sanciones reales"
                : "Observación · Sin sanciones reales"
              : "Al iniciar se usará el modo observación."}
          </p>
        </div>
        <div className="row">
          {running && s.source === "TWITCH" && (
            <button
              disabled={
                a.busy || !canChangeMode(s, permissions.data?.can_activate)
              }
              onClick={() => mode(s, !active)}
            >
              {active ? "Volver a observación" : "Activar sanciones"}
            </button>
          )}
          <button
            className={running ? "quiet" : ""}
            disabled={!last.data || a.busy || last.isFetching}
            onClick={() =>
              a.run(async () => {
                if (running) await request(sessions + "/" + s.id + "/stop", {});
                else
                  await request(sessions, {
                    channel_id: id,
                    source,
                    mode: "OBSERVATION",
                  });
              })
            }
          >
            {running ? "Detener" : "Iniciar monitoreo"}
          </button>
        </div>
      </div>
      <Feedback q={last} />
      {s && (
        <details>
          <summary>
            {running ? "Sesión actual" : "Última sesión"} · {date(s.started_at)}
          </summary>
          {s.id} · {s.source} · {s.status}
        </details>
      )}
      {!channel?.synthetic && (
        <>
          <Feedback q={permissions} />
          {permissions.data && (
            <p>
              Lectura de chat · {permissions.data.can_read_chat ? "Sí" : "No"}　
              Moderación ·{" "}
              {permissions.data.can_activate
                ? "Disponible"
                : permissions.data.reason || "Sin permiso"}
            </p>
          )}
          {permissions.data && !permissions.data.can_activate && authorize}
        </>
      )}
    </section>
  );
  if (path === "/channels/select")
    return (
      <main className="welcome">
        <div>
          {brand}
          <h1>Selecciona un canal</h1>
          {!channel?.synthetic && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const channel = new FormData(e.currentTarget).get("channel");
                a.run(async () => {
                  const result = await request<Channel>("/channels/resolve", {
                    channel,
                  });
                  sessionStorage.setItem(account.id, JSON.stringify(result));
                  select(result);
                });
              }}
            >
              <input
                required
                name="channel"
                placeholder="Login o URL de Twitch"
              />
              <button disabled={a.busy}>Buscar canal</button>
            </form>
          )}
          {channel && (
            <>
              <h2>{channel.display_name}</h2>
              {controls}
              <button onClick={() => nav("/dashboard")}>
                Abrir dashboard →
              </button>
            </>
          )}
          <p role="alert">{a.error}</p>
          {logout}
        </div>
      </main>
    );
  if (!channel || !route)
    return (
      <Navigate replace to={channel ? "/dashboard" : "/channels/select"} />
    );
  const [kind, title] = route;
  return (
    <div className="shell">
      <aside>
        {brand}
        <nav>
          {routes.map(([slug, label, Icon]) => (
            <NavLink key={slug} to={"/" + slug}>
              <Icon size={19} />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="bottom">
          <Tag value={running ? s.mode : "DETENIDO"} />
          <p>{account.display_name}</p>
          {logout}
        </div>
      </aside>
      <main key={id}>
        <header>
          <Link to="/channels/select"># {channel.login} ⌄</Link>
          <Tag value={s?.connection_status || "SIN CONEXIÓN"} />
          {channel.synthetic && <Tag value="SIMULATED" />}
        </header>
        <h1>{title}</h1>
        <span role="alert">{a.error}</span>
        {(kind === "dashboard" || kind === "settings") && controls}
        {kind === "dashboard" && <Dashboard s={s} rules={rules.data || []} />}
        {kind === "settings" && (
          <section>
            <h2>{account.display_name}</h2>
            <p>{account.scopes?.join(" · ") || "Sin permisos de Twitch"}</p>
            {logout}
          </section>
        )}
        {(kind === "settings" || kind === "dashboard") && (
          <Preferences path={base + "/settings"} full={kind === "settings"} />
        )}
        {kind === "rules" && (
          <>
            <Feedback q={rules} />
            {rules.data?.map((r) => (
              <section key={r.id}>
                <div className="row">
                  <h2>
                    {r.id} · {r.name}
                  </h2>
                  <Tag value={r.timeout_seconds + " s"} />
                </div>
                <p>{r.description}</p>
              </section>
            ))}
          </>
        )}
        {["cases", "history", "sanctions"].includes(kind) && (
          <Records
            key={kind}
            kind={kind}
            channel={channel.id}
            source={source}
          />
        )}
      </main>
    </div>
  );
}
type Stats = {
  messages_received: number;
  messages_analyzed: number;
  cases_detected: number;
  cases_pending_review: number;
  pending_messages: number;
  processing_errors: number;
  dropped_messages: number;
  metrics_partial: boolean;
  rule_counts: { rule_id: number; detected: number }[];
};
function Dashboard({ s, rules }: { s?: Session; rules: Rule[] }) {
  const stats = useApi<Stats>(
      s ? sessions + "/" + s.id + "/statistics" : "",
      true,
    ),
    recent = useApi<Page<Case>>(
      s ? cases + "?session_id=" + s.id + "&page_size=5" : "",
      true,
    );
  const d = stats.data;
  return (
    <>
      <Feedback q={stats} />
      <div className="grid">
        {(
          [
            ["Recibidos", d?.messages_received, MessagesSquare],
            ["Analizados", d?.messages_analyzed, CheckCheck],
            ["Casos", d?.cases_detected, ScanSearch],
            ["Por revisar", d?.cases_pending_review, Clock3],
          ] as const
        ).map(([label, value, Icon]) => (
          <section key={label}>
            <Icon size={19} />
            {label}
            <b>{value?.toLocaleString("es-MX") ?? "—"}</b>
          </section>
        ))}
      </div>
      {d && (
        <p>
          {d.metrics_partial && "Datos parciales · "}
          {d.pending_messages} en cola · {d.processing_errors} errores ·{" "}
          {d.dropped_messages} descartados
        </p>
      )}
      <div className="columns">
        <section>
          <div className="row">
            <h2>Actividad reciente</h2>
            <Link to="/cases">Ver casos →</Link>
          </div>
          <Feedback q={recent} />
          {!s ? (
            <p>Inicia una sesión para ver la actividad del chat.</p>
          ) : (
            recent.data && <Cases items={recent.data.items} />
          )}
        </section>
        <section>
          <h2>Infracciones por regla</h2>
          {rules.map((r) => {
            const count =
              d?.rule_counts.find((v) => v.rule_id === r.id)?.detected || 0;
            return (
              <article key={r.id}>
                <div className="row">
                  {r.name}
                  <strong>{count}</strong>
                </div>
                <progress max={d?.cases_detected || 1} value={count} />
              </article>
            );
          })}
        </section>
      </div>
    </>
  );
}
function Preferences({ path, full }: { path: string; full: boolean }) {
  const q = useApi<{
      moderation_context: string;
      allowed_domains: string[];
      allowed_urls: string[];
      contextual_terms: string[];
      updated_at: string;
    }>(path),
    a = useAction(),
    [saved, show] = useState(false);
  const d = q.data;
  return (
    <section>
      <h2>Contexto del canal</h2>
      <Feedback q={q} />
      {d && (
        <form
          key={d.updated_at}
          onChange={() => show(false)}
          onSubmit={(e) => {
            e.preventDefault();
            const data = new FormData(e.currentTarget),
              body = Object.fromEntries(
                Array.from(data, ([k, v]) => [
                  k,
                  k === "moderation_context"
                    ? v
                    : String(v)
                        .split("\n")
                        .map((x) => x.trim())
                        .filter(Boolean),
                ]),
              );
            a.run(async () => {
              await request(path, body, "PATCH");
              show(true);
            });
          }}
        >
          <label>
            Notas para la revisión
            <textarea
              name="moderation_context"
              maxLength={2000}
              defaultValue={d.moderation_context}
            />
          </label>
          {full &&
            (
              [
                ["contextual_terms", "Términos contextuales"],
                ["allowed_domains", "Dominios permitidos"],
                ["allowed_urls", "URLs permitidas"],
              ] as const
            ).map(([name, label]) => (
              <label key={name}>
                {label} · Uno por línea
                <textarea name={name} defaultValue={d[name].join("\n")} />
              </label>
            ))}
          <button disabled={a.busy}>Guardar cambios</button>
          {saved && "Guardado"}
          <span role="alert">{a.error}</span>
        </form>
      )}
    </section>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </QueryClientProvider>,
);

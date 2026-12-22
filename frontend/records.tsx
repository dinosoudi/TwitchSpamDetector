import { useState } from "react";
import { recordFilters } from "./moderation";
import { Link } from "react-router-dom";
import {
  cases,
  date,
  request,
  useApi,
  useAction,
  type Case,
  type Page,
  type User,
  type Sanction,
  type Violation,
} from "./api";
export function Feedback({
  q,
}: {
  q: { isLoading: boolean; error: Error | null };
}) {
  return q.error ? (
    <p role="alert">{q.error.message}</p>
  ) : q.isLoading ? (
    <p>Cargando…</p>
  ) : null;
}
export function Tag({ value }: { value: string }) {
  return <small className={value}>{value.replaceAll("_", " ")}</small>;
}
function Review({ v, id }: { v: Violation; id: string }) {
  const a = useAction();
  return (
    <article>
      <b>Regla {v.rule_id}</b> <Tag value={v.status} />
      <p>
        {v.model_version}{" "}
        {v.confidence_score != null && "Score " + v.confidence_score}{" "}
        {v.review_reason}
      </p>
      <pre>{JSON.stringify(v.evidence, null, 2)}</pre>
      {v.status === "PENDING_REVIEW" && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const reason = String(
                new FormData(e.currentTarget).get("reason"),
              ).trim(),
              status = (e.nativeEvent as SubmitEvent).submitter?.getAttribute(
                "value",
              );
            if (reason && status)
              a.run(async () => {
                await request(
                  cases + "/" + id + "/violations/" + v.id,
                  { reason, status },
                  "PATCH",
                );
              });
          }}
        >
          <input
            required
            pattern=".*\S.*"
            maxLength={500}
            name="reason"
            placeholder="Motivo de la revisión"
          />
          <button disabled={a.busy} value="CONFIRMED">
            Confirmar
          </button>
          <button className="quiet" disabled={a.busy} value="DISMISSED">
            Descartar
          </button>
        </form>
      )}
      <span role="alert">{a.error}</span>
    </article>
  );
}
export function Cases({ items }: { items: Case[] }) {
  const a = useAction();
  return (
    <>
      {!items.length && <p>Sin casos para mostrar.</p>}
      {items.map((c) => (
        <details key={c.id}>
          <summary>
            <strong>{c.username_snapshot}</strong> <Tag value={c.status} />{" "}
            <time>{date(c.received_at)}</time>
            <p>{c.message_content}</p>
          </summary>
          {c.source} · {c.twitch_user_id} · {c.id}
          <h4>Contexto al detectar</h4>
          <pre>{JSON.stringify(c.context_snapshot, null, 2)}</pre>
          {c.violations.map((v) => (
            <Review key={v.id} id={c.id} v={v} />
          ))}
          {c.can_request_timeout && (
            <button
              disabled={a.busy}
              onClick={() =>
                confirm(
                  "¿Aplicar un timeout real de " +
                    c.confirmed_duration_seconds +
                    " s a " +
                    c.username_snapshot +
                    "?",
                ) &&
                a.run(async () => {
                  await request("/sanctions", { case_id: c.id });
                })
              }
            >
              Solicitar timeout real
            </button>
          )}
        </details>
      ))}
      <span role="alert">{a.error}</span>
    </>
  );
}
function Sanctions({ items }: { items: Sanction[] }) {
  const a = useAction();
  return (
    <>
      {items.map((s) => (
        <article key={s.id}>
          <strong>{s.username_snapshot}</strong> <Tag value={s.status} />{" "}
          {s.duration_seconds} s · {s.execution_mode} · {s.source}
          <p>
            {date(s.created_at)}{" "}
            {s.expires_at && " · Vence " + date(s.expires_at)}
          </p>
          {s.reason} <span role="alert">{s.error_code}</span>
          <p>
            <Link to={"/cases?id=" + s.case_id}>Ver caso</Link>
          </p>
          {s.can_revoke && (
            <button
              disabled={a.busy}
              onClick={() =>
                confirm(
                  "¿Revocar el timeout real de " + s.username_snapshot + "?",
                ) &&
                a.run(async () => {
                  await request("/sanctions/" + s.id + "/revoke", {});
                })
              }
            >
              Revocar timeout
            </button>
          )}
        </article>
      ))}
      <span role="alert">{a.error}</span>
    </>
  );
}
function Pages<T>({ page, set }: { page: Page<T>; set: (n: number) => void }) {
  return (
    <footer>
      <button
        className="quiet"
        disabled={page.page === 1}
        onClick={() => set(page.page - 1)}
      >
        Anterior
      </button>{" "}
      {page.page} / {Math.max(1, Math.ceil(page.total / page.page_size))} ·{" "}
      {page.total} registros{" "}
      <button
        className="quiet"
        disabled={page.page * page.page_size >= page.total}
        onClick={() => set(page.page + 1)}
      >
        Siguiente
      </button>
    </footer>
  );
}
function History({ path }: { path: string }) {
  const [view, change] = useState("violations"),
    [page, set] = useState(1);
  const [base, source] = path.split("?");
  const summary = useApi<{
    confirmed_cases: number;
    pending_cases: number;
    dismissed_cases: number;
    simulated_timeouts: number;
    real_timeouts_applied_total: number;
  }>(base + "/history?" + source);
  const list = useApi<
    Page<Sanction & { violation: Violation; received_at: string }>
  >(base + "/" + view + "?" + source + "&page=" + page);
  const h = summary.data;
  return (
    <section>
      <Feedback q={summary} />
      {h && (
        <p>
          {h.confirmed_cases} confirmados · {h.pending_cases} pendientes ·{" "}
          {h.dismissed_cases} descartados · {h.simulated_timeouts} simulaciones
          · {h.real_timeouts_applied_total} reales
        </p>
      )}
      <select
        aria-label="Historial"
        value={view}
        onChange={(e) => {
          change(e.target.value);
          set(1);
        }}
      >
        <option value="violations">Infracciones</option>
        <option value="sanctions">Sanciones</option>
      </select>
      <Feedback q={list} />
      {list.data && (
        <>
          {!list.data.total && <p>Sin registros.</p>}
          {view === "sanctions" ? (
            <Sanctions items={list.data.items} />
          ) : (
            list.data.items.map((r) => (
              <p key={r.violation.id}>
                <Link to={"/cases?id=" + r.case_id}>
                  Regla {r.violation.rule_id}
                </Link>{" "}
                · {date(r.received_at)} <Tag value={r.violation.status} />
              </p>
            ))
          )}
          <Pages page={list.data} set={set} />
        </>
      )}
    </section>
  );
}
export function Records({
  kind,
  channel,
  source,
}: {
  kind: string;
  channel: string;
  source: string;
}) {
  const history = kind === "history",
    isCase = kind === "cases";
  const [filters, apply] = useState("source=" + source),
    [page, set] = useState(1),
    [user, pick] = useState("");
  const base = "/channels/" + channel + "/users";
  const list = useApi<Page<Case & Sanction>>(
    history && !filters.includes("q=")
      ? ""
      : (history ? base : isCase ? cases : "/sanctions") +
          "?" +
          filters +
          "&page=" +
          page +
          (history ? "" : "&channel_id=" + channel),
  );
  const id = new URLSearchParams(location.search).get("id");
  const detail = useApi<Case>(
    isCase && id ? cases + "/" + encodeURIComponent(id) : "",
  );
  const data = list.data;
  return (
    <>
      <section>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            pick("");
            apply(recordFilters(new FormData(e.currentTarget)));
            set(1);
          }}
        >
          <select aria-label="Fuente" name="source" defaultValue={source}>
            <option>TWITCH</option>
            <option>SIMULATED</option>
          </select>
          <input
            name={history ? "q" : "user_id"}
            required={history}
            placeholder={history ? "Login o ID de Twitch" : "ID de usuario"}
          />
          {!history && (
            <>
              <input name="session_id" placeholder="ID de sesión" />
              <select name="status" aria-label="Estado">
                <option value="">Todos los estados</option>
                {(isCase
                  ? ["PENDING_REVIEW", "CONFIRMED", "DISMISSED"]
                  : [
                      "SIMULATED",
                      "PENDING",
                      "APPLIED",
                      "EXPIRED",
                      "REVOKED",
                      "FAILED",
                      "UNKNOWN",
                      "CANCELLED",
                    ]
                ).map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
              {isCase ? (
                <select aria-label="Regla" name="rule_id">
                  <option value="">Todas las reglas</option>
                  {[1, 2, 3, 4].map((i) => (
                    <option key={i} value={i}>
                      Regla {i}
                    </option>
                  ))}
                </select>
              ) : (
                <select name="execution_mode" aria-label="Modo">
                  <option value="">Ambos modos</option>
                  <option>OBSERVATION</option>
                  <option>ACTIVE</option>
                </select>
              )}
              <label>
                Desde
                <input type="datetime-local" name="from" />
              </label>
              <label>
                Hasta
                <input type="datetime-local" name="to" />
              </label>
            </>
          )}
          <button>Buscar</button>
        </form>
      </section>
      <Feedback q={detail} />
      {detail.data && (
        <section>
          <Cases items={[detail.data]} />
        </section>
      )}
      <section>
        <Feedback q={list} />
        {history && !list.isEnabled && (
          <p>Busca un usuario para consultar su actividad en este canal.</p>
        )}
        {data && (
          <>
            {!data.total ? (
              <p>Sin resultados.</p>
            ) : history ? (
              data.items.map((u: User) => (
                <button
                  key={u.twitch_user_id}
                  className="quiet"
                  onClick={() =>
                    pick(
                      base +
                        "/" +
                        encodeURIComponent(u.twitch_user_id) +
                        "?source=" +
                        u.source,
                    )
                  }
                >
                  {u.username_snapshot} · {u.twitch_user_id}
                </button>
              ))
            ) : isCase ? (
              <Cases items={data.items} />
            ) : (
              <Sanctions items={data.items} />
            )}
            <Pages
              page={data}
              set={(n) => {
                pick("");
                set(n);
              }}
            />
          </>
        )}
      </section>
      {user && <History key={user} path={user} />}
    </>
  );
}

import type { Session } from "./api";

export function canChangeMode(session: Session, canActivate?: boolean) {
  if (session.status !== "RUNNING" || session.source !== "TWITCH") return false;
  // Returning to observation must remain possible if permissions change.
  return (
    session.mode === "ACTIVE" ||
    (session.mode === "OBSERVATION" &&
      canActivate === true &&
      session.connection_status === "CONNECTED")
  );
}

export function recordFilters(form: FormData) {
  const params = new URLSearchParams();
  form.forEach((raw, key) => {
    const value = String(raw).trim();
    if (!value) return;
    params.set(
      key,
      key === "from" || key === "to" ? new Date(value).toISOString() : value,
    );
  });
  return params.toString();
}

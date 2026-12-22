import { QueryClient, useQuery } from "@tanstack/react-query";
import { useState } from "react";
export const client = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
});
export type Account = {
  id: string;
  display_name: string;
  csrf_token: string;
  scopes: string[];
};
export type Channel = {
  id: string;
  display_name: string;
  login: string;
  synthetic?: boolean;
};
export type Session = {
  id: string;
  mode: string;
  status: string;
  connection_status: string;
  started_at: string;
  source: string;
};
export type Page<T> = {
  items: T[];
  page: number;
  page_size: number;
  total: number;
};
export type Rule = {
  id: number;
  name: string;
  description: string;
  timeout_seconds: number;
};
export type User = {
  username_snapshot: string;
  twitch_user_id: string;
  source: string;
};
export type Violation = {
  id: string;
  rule_id: number;
  status: string;
  model_version: string;
  confidence_score: number | null;
  evidence: unknown;
  review_reason: string;
};
export type Case = User & {
  id: string;
  status: string;
  message_content: string;
  context_snapshot: unknown;
  received_at: string;
  violations: Violation[];
  can_request_timeout: boolean;
  confirmed_duration_seconds: number;
};
export type Sanction = User & {
  id: string;
  case_id: string;
  status: string;
  execution_mode: string;
  duration_seconds: number;
  created_at: string;
  expires_at: string;
  error_code: string;
  can_revoke: boolean;
  reason: string;
};
export const auth = "/auth/me",
  sessions = "/monitoring-sessions",
  cases = "/moderation-cases";
export async function request<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
  key?: string,
): Promise<T> {
  const account = client.getQueryData<Account>([auth]);
  const response = await fetch("/api/v1" + path, {
    method,
    cache: "no-store",
    headers:
      body === undefined
        ? {}
        : {
            "Content-Type": "application/json",
            ...(key
              ? { "X-Dev-Key": key }
              : { "X-CSRF-Token": account?.csrf_token ?? "" }),
          },
    body: JSON.stringify(body),
  });
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (response.status === 401 && !key) {
    if (path === auth) return null as T;
    client.clear();
    location.replace("/login");
  }
  if (!response.ok || !data)
    throw Error(
      data?.message ||
        data?.error?.message ||
        "No se pudo completar la solicitud (" + response.status + ")",
    );
  return data;
}
export function useApi<T>(path: string, poll = false) {
  return useQuery({
    queryKey: [path],
    enabled: !!path,
    queryFn: () => request<T>(path),
    refetchInterval: poll ? 5000 : false,
  });
}
export function useAction() {
  const [busy, set] = useState(false),
    [error, fail] = useState("");
  async function run(fn: () => Promise<void>) {
    if (busy) return;
    set(true);
    fail("");
    try {
      await fn();
      await client.invalidateQueries({
        predicate: (q) => q.queryKey[0] !== auth,
      });
    } catch (e) {
      fail(String(e));
    } finally {
      set(false);
    }
  }
  return { run, busy, error };
}
export const date = (v: string) => new Date(v).toLocaleString("es-MX");

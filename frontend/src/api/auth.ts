import { apiRequest } from "./client";

export interface AccountSession {
  enabled: boolean;
  username: string | null;
  workspace_id: string | null;
  simulation_at: string | null;
  example_slug: string | null;
}

export interface SandboxExample {
  slug: string;
  title: string;
  description: string;
  planning_date: string;
}

export const access = {
  me: () => apiRequest<AccountSession>("/auth/me"),
  login: (username: string, password: string) =>
    apiRequest<{ ok: boolean }>("/auth/login", { method: "POST", body: { username, password } }),
  logout: () => apiRequest<void>("/auth/logout", { method: "POST" }),
  examples: () => apiRequest<SandboxExample[]>("/sandbox/examples"),
  start: (example_slug: string | null, planning_date?: string) =>
    apiRequest<{ workspace_id: string }>("/sandbox/start", {
      method: "POST",
      body: { example_slug, planning_date },
    }),
};

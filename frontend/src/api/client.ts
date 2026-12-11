const configuredApiUrl = import.meta.env.VITE_API_BASE_URL ?? "/api";
// Local Vite proxy avoids a browser CORS failure when backend has no cors.origins.
const API_BASE_URL =
  import.meta.env.DEV && /^https?:\/\/(localhost|127\.0\.0\.1):8000\/api\/?$/.test(configuredApiUrl)
    ? "/api"
    : configuredApiUrl.replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  code: string;
  correlationId: string;
  details: Record<string, unknown>;

  constructor(status: number, body: unknown) {
    const fields =
      typeof body === "object" && body !== null ? (body as Record<string, unknown>) : {};
    const detail = fields.detail;
    const detailMessage =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail
              .flatMap((item: unknown) =>
                typeof item === "object" &&
                item !== null &&
                "msg" in item &&
                typeof item.msg === "string"
                  ? [item.msg]
                  : [],
              )
              .join("; ") || undefined
          : undefined;
    const message = typeof fields.message === "string" ? fields.message : undefined;
    super(message || detailMessage || `Backend вернул HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.code = typeof fields.code === "string" ? fields.code : "unknown_error";
    this.correlationId = typeof fields.correlation_id === "string" ? fields.correlation_id : "—";
    this.details =
      typeof fields.details === "object" &&
      fields.details !== null &&
      !Array.isArray(fields.details)
        ? (fields.details as Record<string, unknown>)
        : {};
  }

  static async fromResponse(response: Response): Promise<ApiError> {
    let body: unknown;
    try {
      body = await response.json();
    } catch {
      body = { message: response.statusText };
    }
    const error = new ApiError(response.status, body);
    if (error.correlationId === "—") {
      error.correlationId =
        response.headers.get("X-Request-ID") ?? response.headers.get("X-Correlation-ID") ?? "—";
    }
    return error;
  }
}

interface ApiOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  rawBody?: BodyInit;
}

export function csrfHeaders(): Record<string, string> {
  const cookie = document.cookie.split("; ").find((value) => value.startsWith("planner_csrf="));
  return cookie ? { "X-CSRF-Token": decodeURIComponent(cookie.slice("planner_csrf=".length)) } : {};
}

export async function apiRequest<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("X-Correlation-ID", crypto.randomUUID());
  if (options.method && !["GET", "HEAD", "OPTIONS"].includes(options.method.toUpperCase())) {
    Object.entries(csrfHeaders()).forEach(([key, value]) => headers.set(key, value));
  }

  let body = options.rawBody;
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    body,
    credentials: "include",
  });

  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/")) {
      window.dispatchEvent(new Event("planner:unauthorized"));
    }
    throw await ApiError.fromResponse(response);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function apiBlob(path: string): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "X-Correlation-ID": crypto.randomUUID() },
  });
  if (!response.ok) {
    throw await ApiError.fromResponse(response);
  }
  const disposition = response.headers.get("content-disposition") ?? "";
  const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] ?? "report";
  return { blob: await response.blob(), filename };
}

export { API_BASE_URL };

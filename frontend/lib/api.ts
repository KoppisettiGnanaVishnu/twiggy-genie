// Every call to the backend goes through here.

export const API =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "https://twiggy-genie-api-sooty.vercel.app";

const TOKEN_KEY = "twiggy-token";

export const savedToken = () => localStorage.getItem(TOKEN_KEY);
export const saveToken = (token: string) => localStorage.setItem(TOKEN_KEY, token);
export const forgetToken = () => localStorage.removeItem(TOKEN_KEY);

export class ApiError extends Error {
  constructor(readonly code: string, message: string, readonly status: number) {
    super(message);
  }
}

async function send(
  method: string, path: string, body?: unknown, signal?: AbortSignal, extra?: Record<string, string>,
) {
  const headers: Record<string, string> = { ...extra };
  const token = savedToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(API + path, {
      method, headers, signal, body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("OFFLINE", "Can't reach Twiggy. Check your connection and try again.", 0);
  }
  if (!response.ok) {
    const problem = (await response.json().catch(() => null))?.error;
    throw new ApiError(
      problem?.code ?? "FAILED", problem?.message ?? "Something went wrong. Try again.", response.status,
    );
  }
  return response;
}

export async function api<T>(
  method: string, path: string, body?: unknown, headers?: Record<string, string>,
): Promise<T> {
  const response = await send(method, path, body, undefined, headers);
  return response.status === 204 ? (undefined as T) : response.json();
}

/** Reads server-sent events one at a time, as they arrive. */
export async function* stream<T>(
  method: string, path: string, body?: unknown, signal?: AbortSignal,
): AsyncGenerator<T> {
  const response = await send(method, path, body, signal);
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    waiting += value;
    const events = waiting.split("\n\n");
    waiting = events.pop()!; // the last one may not be complete yet
    for (const event of events) if (event.startsWith("data: ")) yield JSON.parse(event.slice(6)) as T;
  }
}

export const errorText = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong. Try again.";
export const rupees = (amount: number) => `₹${amount.toLocaleString("en-IN")}`;
export const words = (value: string) => value.replaceAll("_", " ");

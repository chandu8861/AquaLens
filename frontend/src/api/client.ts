const BASE = (import.meta.env.VITE_API_BASE as string | undefined) || "";

function authHeaders(): Record<string, string> {
  const token = localStorage.getItem("aqualens-token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || data.message || detail;
    } catch { /* keep default */ }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function apiGet<T>(path: string): Promise<T> {
  return handle<T>(await fetch(`${BASE}${path}`, { headers: { ...authHeaders() } }));
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return handle<T>(await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: body === undefined ? undefined : JSON.stringify(body),
  }));
}

export async function apiPut<T>(path: string, body: unknown): Promise<T> {
  return handle<T>(await fetch(`${BASE}${path}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  }));
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  return handle<T>(await fetch(`${BASE}${path}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  }));
}

export async function apiDelete<T>(path: string): Promise<T> {
  return handle<T>(await fetch(`${BASE}${path}`, { method: "DELETE", headers: { ...authHeaders() } }));
}

export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  return handle<T>(await fetch(`${BASE}${path}`, { method: "POST", headers: { ...authHeaders() }, body: form }));
}

export async function downloadPdf(recordId: string): Promise<void> {
  const res = await fetch(`${BASE}/api/records/${recordId}/pdf`, { headers: { ...authHeaders() } });
  if (!res.ok) throw new Error("PDF generation failed");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `aqualens-civic-pack-${recordId}.pdf`;
  a.click();
  URL.revokeObjectURL(url);
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: { "Content-Type": "application/json", ...options.headers },
    });
  } catch {
    throw new Error("Can’t reach OfflineWebKit. Check that the backend is running.");
  }
  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    try {
      const body = await response.json();
      message = body.detail || message;
    } catch {
      // The response may not contain JSON.
    }
    throw new Error(message);
  }
  if (response.status === 204) return null;
  return response.json();
}

export const api = {
  health: () => request("/api/health"),
  scan: (payload) => request("/api/scan", { method: "POST", body: JSON.stringify(payload) }),
  convert: (payload) => request("/api/convert", { method: "POST", body: JSON.stringify(payload) }),
  job: (id) => request(`/api/jobs/${encodeURIComponent(id)}`),
  history: () => request("/api/history"),
  delete: (id) => request(`/api/history/${encodeURIComponent(id)}`, { method: "DELETE" }),
  downloadUrl: (id) => `/api/download/${encodeURIComponent(id)}`,
};

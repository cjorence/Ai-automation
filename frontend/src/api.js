const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function request(path, options = {}) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 60000);
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      signal: controller.signal,
      ...options,
    });
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error("Request timed out while waiting for AI triage. Please try again.");
    }
    throw err;
  } finally {
    clearTimeout(timeoutId);
  }

  const contentType = response.headers.get("content-type") || "";
  const body = contentType.includes("application/json")
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const detail =
      typeof body === "object" && body !== null
        ? Array.isArray(body.detail)
          ? body.detail.map((err) => `${err.loc?.slice(-1)[0]}: ${err.msg}`).join("; ")
          : body.detail || "Request failed."
        : body || `HTTP ${response.status}`;
    throw new Error(detail);
  }

  return body;
}

export function fetchHealth() {
  return request("/api/health");
}

export function fetchMetrics() {
  return request("/api/metrics");
}

export function fetchLeads({ status = "", urgency = "", search = "" } = {}) {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (urgency) params.set("urgency", urgency);
  if (search.trim()) params.set("search", search.trim());
  const qs = params.toString();
  return request(`/api/leads${qs ? `?${qs}` : ""}`);
}

export function createLead(payload) {
  return request("/api/leads", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function approveLead(leadId, draftedReply) {
  return request(`/api/leads/${leadId}/approve`, {
    method: "POST",
    body: JSON.stringify({ drafted_reply: draftedReply }),
  });
}

export function rejectLead(leadId, reason) {
  return request(`/api/leads/${leadId}/reject`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

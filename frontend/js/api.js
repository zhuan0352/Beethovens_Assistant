// What a sleeping or busy host answers while it starts up (free hosting sleeps when idle).
const WAKING = new Set([429, 502, 503, 504]);
const RETRY_DELAYS_MS = [2000, 4000, 8000, 15000, 20000];

/** An error where sending the same thing again may work. */
function temporary(message) {
  return Object.assign(new Error(message), { retryable: true });
}

async function request(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw temporary("Can't reach the Beethoven Assistant server.");
  }
  if (WAKING.has(response.status)) {
    throw temporary(`The server isn't answering right now (${response.status}). Try again in a minute.`);
  }
  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d) => d.msg).join("; ");
    } catch {
      /* not JSON */
    }
    throw new Error(detail);
  }
  return response;
}

async function patiently(attempt, onWait) {
  for (const delay of RETRY_DELAYS_MS) {
    try {
      return await attempt();
    } catch (err) {
      if (!err.retryable) throw err;
      onWait?.();
      await new Promise((resolve) => setTimeout(resolve, delay));
    }
  }
  return attempt();
}

/** Nudge a sleeping server awake while the user is still humming. */
export function wake() {
  fetch("/api/health").catch(() => {});
}

export async function createProject(wavBlob, { beatsPerBar = 4, onWait } = {}) {
  const form = new FormData();
  form.append("audio", wavBlob, "take.wav");
  form.append("beats_per_bar", String(beatsPerBar));
  const response = await patiently(() => request("/api/projects", { method: "POST", body: form }), onWait);
  return response.json();
}

export async function getProject(id) {
  return (await request(`/api/projects/${id}`)).json();
}

export async function rearrange(id, settings) {
  return (
    await request(`/api/projects/${id}/rearrange`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(settings),
    })
  ).json();
}

export async function fetchAudio(path) {
  return (await request(path)).arrayBuffer();
}

export const midiUrl = (id, style) => `/api/projects/${id}/midi/${style}`;

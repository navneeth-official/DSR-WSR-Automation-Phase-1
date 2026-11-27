const TEAM_HEADER = "X-Team-Name";

let teamScopeName: string | null = null;

export function setApiTeamScope(teamName: string | null): void {
  teamScopeName = teamName?.trim() || null;
}

export function getApiTeamScope(): string | null {
  return teamScopeName;
}

function mergeHeaders(init?: HeadersInit): Headers {
  const headers = new Headers(init);
  if (teamScopeName) {
    headers.set(TEAM_HEADER, teamScopeName);
  }
  return headers;
}

/** Fetch with the signed-in client's account scope (X-Team-Name). */
export function apiFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const headers = mergeHeaders(init?.headers);
  return fetch(input, { ...init, headers });
}

/** For `<img>` / window navigation URLs where custom headers are not sent. */
export function withTeamScopeQuery(url: string): string {
  const team = getApiTeamScope();
  if (!team) return url;
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}team_name=${encodeURIComponent(team)}`;
}
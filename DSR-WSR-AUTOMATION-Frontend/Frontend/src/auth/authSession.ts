import type { AuthUser } from "@/api/auth";
import { setApiTeamScope } from "@/api/http";

let session: AuthUser | null = null;

export function setAuthSession(user: AuthUser | null): void {
  session = user;
  setApiTeamScope(user?.team_name ?? null);
}

export function getAuthSession(): AuthUser | null {
  return session;
}
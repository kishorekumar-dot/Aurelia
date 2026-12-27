// src/utils/auth.ts
// Centralised auth helpers — token storage, user parsing, and logout.

export const TOKEN_KEY = 'academic_review_token';
export const AUTH_KEY = 'aurelia_auth';
export const USER_KEY = 'aurelia_user';

export interface AuthUser {
  id: number;
  email: string;
  role: string;
  name: string;
  department: string;
  institution_id?: number;
  approval_status?: string;
  approval_reason?: string;
  applied_at?: string;
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getAuthUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(AUTH_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export function getApprovalStatus(): string {
  const user = getAuthUser();
  const stored = user?.approval_status?.toUpperCase();
  if (stored) return stored;
  // Missing status must not open the lecturer workspace.
  return user?.role?.toUpperCase() === 'LECTURER' ? 'PENDING' : 'APPROVED';
}

export function isAuthenticated(): boolean {
  const token = getToken();
  if (!token) return false;

  try {
    const parts = token.split('.');
    if (parts.length !== 3) {
      logout();
      return false;
    }
    const payload = JSON.parse(atob(parts[1]));
    if (payload.exp && Date.now() / 1000 > payload.exp) {
      logout();
      return false;
    }
    return Boolean(payload.sub);
  } catch {
    logout();
    return false;
  }
}

export function getUserRole(): string | null {
  const user = getAuthUser();
  return user?.role?.toUpperCase() ?? null;
}

export function logout(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(AUTH_KEY);
  localStorage.removeItem(USER_KEY);
  // Also clear any legacy key that may have been stored
  localStorage.removeItem('aurelia_token');
}

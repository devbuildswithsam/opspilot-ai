// Mirrors the sign-in and user schemas in backend/app/api/auth.py and users.py.

export type Role = 'viewer' | 'engineer' | 'admin'

export const ROLES: readonly Role[] = ['viewer', 'engineer', 'admin']

export interface User {
  id: number
  email: string
  display_name: string
  role: Role
}

/** GET /api/auth/me */
export interface Me {
  auth_enabled: boolean
  user: User | null
  /** Sign-in is on, but no user exists yet (a fresh install). */
  needs_first_admin?: boolean
}

/** A user as an admin sees them (GET /api/users). */
export interface ManagedUser extends User {
  is_active: boolean
  created_at: string
  last_login_at: string | null
}

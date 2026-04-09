export type OrgRole = 'owner' | 'admin' | 'editor' | 'viewer'

export interface RoleInfo {
  name: OrgRole
  permissions: string[]
  is_default: boolean
}

export interface PermissionsData {
  roles: RoleInfo[]
  all_permissions: string[]
}

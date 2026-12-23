/**
 * Типы данных, соответствующие контракту API Shortify.
 */

export interface ApiErrorPayload {
  code: string
  message: string
  details?: unknown
}

export interface ApiErrorEnvelope {
  error: ApiErrorPayload
}

export interface User {
  id: string
  email: string
  is_active: boolean
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
}

export interface AuthResponse extends TokenResponse {
  user: User
}

export interface RegisterPayload {
  email: string
  password: string
}

export interface LoginPayload {
  email: string
  password: string
}

export interface GuestLinkCreatePayload {
  original_url: string
}

export interface GuestLinkResponse {
  short_code: string
  short_url: string
  expires_at: string
  quota_remaining: number
  quota_limit: number
}

export interface PasswordVerifyPayload {
  password: string
}

export interface PasswordVerifyResponse {
  original_url: string
}

export type LinkStatus = 'all' | 'active' | 'inactive' | 'expired'
export type LinkSort = 'created_at' | 'clicks_count'
export type ApiKeyScope = 'links:read' | 'links:write' | 'links:delete' | 'analytics:read' | 'qr:read'

export interface LinkItem {
  id: string
  short_code: string
  short_url: string
  original_url: string
  is_custom_alias: boolean
  title: string | null
  has_password: boolean
  expires_at: string | null
  is_active: boolean
  clicks_count: number
  created_via: 'guest' | 'web' | 'api_key' | 'mcp'
  created_at: string
  updated_at: string
}

export interface LinkListResponse {
  items: LinkItem[]
  total: number
  page: number
  page_size: number
  pages: number
}

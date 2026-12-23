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

export interface CreateLinkPayload {
  original_url: string
  custom_alias?: string
  title?: string
  expires_at?: string
  password?: string
}

export interface UpdateLinkPayload {
  original_url?: string
  title?: string | null
  is_active?: boolean
  expires_at?: string | null
  password?: string
  remove_password?: boolean
}

export interface LinkListParams {
  page?: number
  page_size?: number
  search?: string
  status?: LinkStatus
  sort?: LinkSort
}

export type QrFormat = 'svg' | 'png'

export interface TimeseriesPoint {
  date: string
  clicks: number
  unique_clicks: number
}

export interface NamedCount {
  name: string
  count: number
}

export interface CountryCount {
  code: string
  name: string
  count: number
}

export interface CityCount {
  country_code: string | null
  name: string
  count: number
}

export interface AnalyticsResponse {
  total_clicks: number
  unique_clicks: number
  timeseries: TimeseriesPoint[]
  referers: NamedCount[]
  browsers: NamedCount[]
  operating_systems: NamedCount[]
  devices: NamedCount[]
  countries: CountryCount[]
  cities: CityCount[]
}

export interface AnalyticsQuery {
  from?: string
  to?: string
  tz?: string
}

export interface ApiKeyItem {
  id: string
  name: string
  prefix: string
  scopes: ApiKeyScope[]
  expires_at: string | null
  last_used_at: string | null
  is_revoked: boolean
  created_at: string
}

export interface ApiKeyCreatePayload {
  name: string
  scopes: ApiKeyScope[]
  expires_at?: string
}

export interface ApiKeyCreateResponse extends ApiKeyItem {
  plain_key: string
}

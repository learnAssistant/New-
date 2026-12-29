// Handwritten API contracts; the only boundary between UI and backend fields.
export interface Health {
  name: string
  version: string
  status: 'running'
  llm_key_configured: boolean
  request_timeout: number
}
export type SettingKey = 'request_timeout' | 'log_level' | 'daily_briefing_time' | 'max_parallel_jobs' | 'api_port' | 'data_folder'
export interface Setting {
  key: SettingKey
  value: string | number
  active_value: string | number
  source: 'environment' | 'database' | 'default'
  editable: boolean
  requires_restart: boolean
  restart_pending: boolean
}
export interface SettingsResponse { settings: Setting[] }
export interface SettingsPatch {
  request_timeout?: number
  log_level?: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR'
  daily_briefing_time?: string
  max_parallel_jobs?: number
}
export type ApiErrorCode = 'INVALID_TOKEN' | 'OFFLINE' | 'TIMEOUT' | 'CANCELLED' | 'INVALID_ADDRESS' | 'INVALID_RESPONSE' | 'VALIDATION_ERROR' | 'SETTING_READ_ONLY' | 'SERVER_ERROR' | 'VERSION_CONFLICT' | 'IDEMPOTENCY_MISMATCH' | 'NOT_FOUND' | 'RECORD_INACTIVE' | 'PATH_FORBIDDEN' | 'RATE_LIMITED' | 'BODY_TOO_LARGE' | 'RECORD_EXPIRED' | 'REQUEST_REJECTED'
export interface ApiError {
  code: ApiErrorCode
  message: string
  status?: number
  fields?: Record<string, string>
  details?: unknown
  requestId?: string
}

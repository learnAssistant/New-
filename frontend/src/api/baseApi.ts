import { createApi } from '@reduxjs/toolkit/query/react'
import { z } from 'zod'
import type { Health, SettingsPatch, SettingsResponse } from './contracts'
import { localBaseQuery } from './baseQuery'

const healthSchema = z.object({ name: z.string(), version: z.string(), status: z.literal('running'),
  llm_key_configured: z.boolean(), request_timeout: z.number().int().min(1).max(120) })
const settingSchema = z.object({
  key: z.enum(['request_timeout','log_level','daily_briefing_time','max_parallel_jobs','api_port','data_folder']),
  value: z.union([z.string(), z.number()]), active_value: z.union([z.string(), z.number()]),
  source: z.enum(['environment','database','default']), editable: z.boolean(), requires_restart: z.boolean(), restart_pending: z.boolean(),
})
const settingsSchema = z.object({ settings: z.array(settingSchema) })
const invalidResponse = { error: { code: 'INVALID_RESPONSE' as const, message: 'This address did not return a valid Lumi response.' } }

export const api = createApi({
  reducerPath: 'api',
  baseQuery: localBaseQuery,
  tagTypes: ['Settings','Workspace','Record','Versions','Calendar','Folders','Jobs','Conversations','Schedules','Uploads','Assistant'],
  endpoints: builder => ({
    health: builder.query<Health, void>({
      async queryFn(_arg, _api, _extra, baseQuery) {
        const result = await baseQuery({ path: '/api/health', timeoutMs: 8000 })
        if (result.error) return { error: result.error }
        const parsed = healthSchema.safeParse(result.data)
        return parsed.success ? { data: parsed.data } : invalidResponse
      }
    }),
    settings: builder.query<SettingsResponse, void>({
      async queryFn(_arg, _api, _extra, baseQuery) {
        const result = await baseQuery({ path: '/api/settings' })
        if (result.error) return { error: result.error }
        const parsed = settingsSchema.safeParse(result.data)
        return parsed.success ? { data: parsed.data } : invalidResponse
      },
      providesTags: ['Settings'],
    }),
    updateSettings: builder.mutation<SettingsResponse, SettingsPatch>({
      async queryFn(body, _api, _extra, baseQuery) {
        const result = await baseQuery({ path: '/api/settings', method: 'PATCH', body })
        if (result.error) return { error: result.error }
        const parsed = settingsSchema.safeParse(result.data)
        return parsed.success ? { data: parsed.data } : invalidResponse
      },
      invalidatesTags: (_result, error) => error ? [] : ['Settings'],
    }),
  })
})
export const { useLazyHealthQuery, useHealthQuery, useSettingsQuery, useUpdateSettingsMutation } = api

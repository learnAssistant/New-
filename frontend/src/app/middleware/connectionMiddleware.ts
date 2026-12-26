import type { Middleware } from '@reduxjs/toolkit'
import { api } from '../../api/baseApi'
import { setRuntimeTimeout } from '../../api/baseQuery'
import { healthReceived, issueReceived } from '../../features/connection/connectionSlice'
import type { ApiError } from '../../api/contracts'

export const connectionMiddleware: Middleware = store => next => action => {
  const result = next(action)
  if (api.endpoints.health.matchFulfilled(action)) {
    setRuntimeTimeout(action.payload.request_timeout)
    store.dispatch(healthReceived(action.payload))
  } else if (api.endpoints.health.matchRejected(action) && action.payload) {
    store.dispatch(issueReceived(action.payload as ApiError))
  } else if (api.endpoints.updateSettings.matchFulfilled(action)) {
    const timeout = action.payload.settings.find(row => row.key === 'request_timeout')
    if (timeout && typeof timeout.value === 'number') setRuntimeTimeout(timeout.value)
  } else if ((api.endpoints.settings.matchRejected(action) || api.endpoints.updateSettings.matchRejected(action)) && action.payload) {
    const error = action.payload as ApiError
    if (['OFFLINE', 'INVALID_TOKEN', 'TIMEOUT'].includes(error.code)) store.dispatch(issueReceived(error))
  }
  return result
}

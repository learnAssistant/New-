import { createSlice } from '@reduxjs/toolkit'
import type { PayloadAction } from '@reduxjs/toolkit'
import type { ApiError, Health } from '../../api/contracts'
import { DEFAULT_ADDRESS } from '../../api/credentials'

interface ConnectionState {
  connected: boolean
  address: string
  health: Health | null
  issue: ApiError | null
  lastConnected: number | null
}
const initialState: ConnectionState = { connected: false, address: DEFAULT_ADDRESS, health: null, issue: null, lastConnected: null }
const slice = createSlice({
  name: 'connection', initialState,
  reducers: {
    connected(state, action: PayloadAction<{ address: string; connectedAt: number }> ) {
      state.connected = true
      state.address = action.payload.address
      state.lastConnected = action.payload.connectedAt
      state.issue = null
    },
    healthReceived(state, action: PayloadAction<Health>) { state.health = action.payload; state.issue = null },
    issueReceived(state, action: PayloadAction<ApiError>) {
      if (action.payload.code !== 'CANCELLED') state.issue = action.payload
    },
    disconnected: () => initialState,
  }
})
export const { connected, disconnected, healthReceived, issueReceived } = slice.actions
export default slice.reducer

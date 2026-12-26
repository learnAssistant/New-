import { configureStore } from '@reduxjs/toolkit'
import { useDispatch, useSelector } from 'react-redux'
import { api } from '../api/baseApi'
import connection from '../features/connection/connectionSlice'
import { connectionMiddleware } from './middleware/connectionMiddleware'

export const makeStore = () => configureStore({
  reducer: { connection, [api.reducerPath]: api.reducer },
  middleware: getDefault => getDefault().concat(api.middleware, connectionMiddleware),
  devTools: false,
})
export const store = makeStore()
export type RootState = ReturnType<typeof store.getState>
export type AppDispatch = typeof store.dispatch
export const useAppDispatch = useDispatch.withTypes<AppDispatch>()
export const useAppSelector = useSelector.withTypes<RootState>()

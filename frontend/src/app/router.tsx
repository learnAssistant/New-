import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { ConnectPage } from '../features/connection/ConnectPage'
import { SettingsPage } from '../features/settings/SettingsPage'
import { AppShell } from '../layouts/AppShell'
import { pages } from '../layouts/navigation'
import { CalendarPage } from '../features/calendar/CalendarPage'
import { FilesPage } from '../features/files/FilesPage'
import { WorkspacePage } from '../features/workspace/WorkspacePage'
const AssistantPage = lazy(() => import('../features/assistant/AssistantPage').then(module => ({default: module.AssistantPage})))
import { useAppSelector } from './store'

const ChatPage = lazy(() => import('../features/chat/ChatPage').then(module => ({default: module.ChatPage})))
const JobsPage = lazy(() => import('../features/jobs/JobsPage').then(module => ({default: module.JobsPage})))
const loading = <div role="status" className="future"><p>Loading workspace…</p></div>

export function AppRouter() {
  const connected = useAppSelector(state => state.connection.connected)
  return <Routes>
    <Route path="/connect" element={connected ? <Navigate replace to="/settings"/> : <ConnectPage/>}/>
    <Route element={connected ? <AppShell/> : <Navigate replace to="/connect"/>}>
      <Route index element={<Navigate replace to="/settings"/>}/>
      <Route path="settings" element={<SettingsPage/>}/>
      <Route path="tasks" element={<WorkspacePage key="tasks" kind="tasks"/>}/>
      <Route path="notes" element={<WorkspacePage key="notes" kind="notes"/>}/>
      <Route path="chat" element={<Suspense fallback={loading}><ChatPage/></Suspense>}/>
      <Route path="jobs" element={<Suspense fallback={loading}><JobsPage/></Suspense>}/>
      <Route path="calendar" element={<CalendarPage/>}/>
      <Route path="files" element={<FilesPage/>}/>
      {pages.filter(page => page.milestone > 4).map(page => <Route key={page.path} path={page.path} element={<Suspense fallback={loading}><AssistantPage key={page.path} page={page.path}/></Suspense>}/>)}
      <Route path="*" element={<Navigate replace to="/settings"/>}/>
    </Route>
  </Routes>
}

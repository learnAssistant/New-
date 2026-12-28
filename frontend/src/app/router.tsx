import { Navigate, Route, Routes, Link } from 'react-router-dom'
import { ConnectPage } from '../features/connection/ConnectPage'
import { SettingsPage } from '../features/settings/SettingsPage'
import { AppShell } from '../layouts/AppShell'
import { pages } from '../layouts/navigation'
import { CalendarPage } from '../features/calendar/CalendarPage'
import { FilesPage } from '../features/files/FilesPage'
import { WorkspacePage } from '../features/workspace/WorkspacePage'
import { Icon } from '../components/Icon'
import { useAppSelector } from './store'

export function AppRouter() {
  const connected = useAppSelector(state => state.connection.connected)
  return <Routes>
    <Route path="/connect" element={connected ? <Navigate replace to="/settings"/> : <ConnectPage/>}/>
    <Route element={connected ? <AppShell/> : <Navigate replace to="/connect"/>}>
      <Route index element={<Navigate replace to="/settings"/>}/>
      <Route path="settings" element={<SettingsPage/>}/>
      <Route path="tasks" element={<WorkspacePage key="tasks" kind="tasks"/>}/>
      <Route path="notes" element={<WorkspacePage key="notes" kind="notes"/>}/>
      <Route path="calendar" element={<CalendarPage/>}/>
      <Route path="files" element={<FilesPage/>}/>
      {pages.filter(page => page.milestone > 3).map(page => <Route key={page.path} path={page.path} element={<div className="future"><article><Icon name={page.icon} size={40}/><h2>{page.label}</h2><p>This feature is planned for milestone M{page.milestone}. It is not yet available. Your connection and settings are ready to use.</p><Link className="button secondary" to="/settings">Back to settings</Link></article></div>}/>)}
      <Route path="*" element={<Navigate replace to="/settings"/>}/>
    </Route>
  </Routes>
}

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Provider } from 'react-redux'
import { BrowserRouter } from 'react-router-dom'
import { store } from './app/store'
import { AppRouter } from './app/router'
import './styles/global.scss'

const theme = localStorage.getItem('lumi-theme')
document.documentElement.dataset.theme = theme === 'dark' || (theme !== 'light' && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light'
createRoot(document.getElementById('root')!).render(
  <StrictMode><Provider store={store}><BrowserRouter><AppRouter/></BrowserRouter></Provider></StrictMode>
)

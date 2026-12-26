import type { ReactNode } from 'react'
const drawings: Record<string, ReactNode> = {
  sparkles: <><path d="M12 2c0 6-4 10-10 10 6 0 10 4 10 10 0-6 4-10 10-10-6 0-10-4-10-10Z"/><path d="M20 2v6M17 5h6"/></>,
  plug: <><path d="M12 22v-5M9 3v6m6-6v6M7 9h10v3a5 5 0 0 1-10 0z"/></>,
  eye: <><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.5"/></>,
  eyeoff: <><path d="M3 3l18 18M9.5 6.3A11 11 0 0 1 12 6c6.5 0 10 6 10 6a19 19 0 0 1-3.3 3.7M6 7.8C3.5 9.5 2 12 2 12s3.5 6 10 6c1 0 2-.1 3-.4"/></>,
  shield: <><path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6z"/><path d="m9 12 2 2 4-4"/></>,
  key: <><circle cx="8" cy="8" r="5"/><path d="m12 12 9 9m-4-4 3-3m-6 0 3-3"/></>,
  wifi: <><path d="M2 8a16 16 0 0 1 20 0M5 12a11 11 0 0 1 14 0M9 16a4 4 0 0 1 6 0M3 3l18 18"/><circle cx="12" cy="20" r=".5"/></>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  chat: <path d="M4 4h16v12H9l-5 4z"/>,
  tasks: <><rect x="4" y="3" width="16" height="18" rx="2"/><path d="m7 9 2 2 3-4m-5 9h10"/></>,
  notes: <><path d="M4 3h16v13l-5 5H4zM15 21v-5h5M8 8h8M8 12h8"/></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 2v6m10-6v6M3 11h18m-13 4h2m4 0h2"/></>,
  folder: <path d="M3 6h7l2 2h9v12H3z"/>,
  document: <><path d="M5 3h9l5 5v13H5zM14 3v5h5M8 12h8M8 16h8"/></>,
  workflow: <><rect x="3" y="3" width="7" height="6" rx="1"/><rect x="14" y="15" width="7" height="6" rx="1"/><path d="M10 6h7v9M6 9v9h8"/></>,
  bot: <><rect x="4" y="6" width="16" height="13" rx="3"/><path d="M12 2v4M8 12h1m6 0h1M9 16h6"/></>,
  history: <><path d="M3 12a9 9 0 1 0 2-6L2 9m0-5v5h5M12 7v5l4 2"/></>,
  rules: <><path d="M4 6h16M4 12h16M4 18h16"/><circle cx="8" cy="6" r="2" fill="currentColor"/><circle cx="15" cy="12" r="2" fill="currentColor"/><circle cx="10" cy="18" r="2" fill="currentColor"/></>,
  settings: <><path d="m10 3 4 0 1 3 3 1 3 3-1 4-3 1-1 3-4 3-4-2-1-3-3-1-1-4 2-3 3-1z"/><circle cx="12" cy="12" r="3"/></>,
  search: <><circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/></>,
  check: <path d="m5 12 4 4L19 6"/>,
  chevron: <path d="m8 10 4 4 4-4"/>,
  info: <><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8v.1"/></>,
  refresh: <><path d="M20 7v5h-5M4 17v-5h5M5 8a8 8 0 0 1 14-2l1 6M4 12l1 6a8 8 0 0 0 14-2"/></>,
  logout: <><path d="M10 3H4v18h6m4-15 6 6-6 6m-5-6h11"/></>,
  chart: <><path d="M4 3v18h17M8 16l4-5 4 2 5-7"/></>,
}
export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">{drawings[name] ?? drawings.info}</svg>
}

// React hooks are used here to store sidebar status and read the current route.
import { useEffect, useState } from 'react'
// Link moves to a page, Outlet renders that page, and useLocation tells us which page is open.
import { Link, Outlet, useLocation } from 'react-router-dom'
// The layout asks the backend which analysis tools are online.
import { getWorkspaceStatus } from '../api/client'

// Small inline SVG icons keep the sidebar close to the attached design without adding a new package.
const icons = {
  dashboard: <path d="M4 13h6V4H4v9Zm0 7h6v-5H4v5Zm10 0h6v-9h-6v9Zm0-11h6V4h-6v5Z" />,
  program: <path d="M8 4h8v4h4v12H4V4h4Zm8 0v4h4M8 12h8M8 16h5" />,
  graph: <path d="M12 5a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm-6 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm12 0a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm-4-4 3 4M10 10l-3 4" />,
  rules: <path d="M6 3h12l2 4-8 14L4 7l2-4Zm-2 4h16M9 3l3 18 3-18" />,
  semantic: <path d="M12 3v18M5 8a4 4 0 0 1 7-2 4 4 0 0 1 7 2 4 4 0 0 1-3 3.87V16a4 4 0 0 1-4 4 4 4 0 0 1-4-4v-4.13A4 4 0 0 1 5 8Z" />,
  report: <path d="M7 3h8l4 4v14H7V3Zm8 0v5h5M10 13h7M10 17h7" />,
  admin: <path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm0-5v3m0 12v3M4.22 4.22l2.12 2.12m11.32 11.32 2.12 2.12M1 12h3m16 0h3M4.22 19.78l2.12-2.12M17.66 6.34l2.12-2.12" />,
}

const nav = [
  { to: '/', label: 'Dashboard', icon: 'dashboard' },
  { to: '/discovery', label: 'Program Explorer', icon: 'program' },
  { to: '/graph', label: 'Knowledge Graph', icon: 'graph' },
  { to: '/reasoning', label: 'Modernization Insights', icon: 'report' },
  { to: '/semantic', label: 'Impact Analysis', icon: 'semantic' },
]

// Icon renders one of the SVG paths above with consistent sizing and stroke.
function Icon({ name }) {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {icons[name]}
    </svg>
  )
}

// Layout is the permanent app frame: left navigation plus the page content area.
export default function Layout() {
  // Store live backend tool status for the sidebar footer.
  const [status, setStatus] = useState(null)
  // Read the current URL so duplicate sidebar destinations do not all look active at once.
  const location = useLocation()

  // Check tool status when the layout first appears.
  useEffect(() => {
    getWorkspaceStatus()
      .then(({ data }) => setStatus(data.stack))
      .catch(() => setStatus(null))
  }, [])

  return (
    <div className="app-shell">
      <aside className="sidebar">
        {/* Brand block matches the compact COBOL AI identity from the reference image. */}
        <div className="brand">
          <span className="brand-icon">⌬</span>
          <div>
            <strong>COBOL AI</strong>
            <small>COBOL knowledge graph</small>
          </div>
        </div>

        {/* Navigation exposes all requested business areas in a non-technical way. */}
        <nav>
          {nav.map((item) => {
            const active =
              item.to === '/'
                ? location.pathname === '/'
                : location.pathname === item.to || location.pathname.startsWith(`${item.to}/`)

            return (
              <Link key={item.to} to={item.to} className={active ? 'nav-link active' : 'nav-link'}>
                <span className="nav-icon"><Icon name={item.icon} /></span>
                {item.label}
              </Link>
            )
          })}
        </nav>

        {/* Assistant card is visual only for now, matching the dashboard mockup. */}
        <section className="assistant-card">
          <strong>AI Assistant</strong>
          <div>Ask questions about programs, variables, and dependencies in your workspace.</div>
          <button type="button">Ask Now</button>
        </section>

        {/* The footer gives the user a quick sense of who is signed in and whether tools are live. */}
        <footer className="sidebar-footer">
          <div className="user-card">
            <span>KPR</span>
            <div>
              <strong>Prithvi</strong>
              <small>Administrator</small>
            </div>
          </div>
          <div className="stack-status-mini">
            <div className="status-indicator">
              <span className={`pulse-dot ${status?.neo4j ? 'active' : 'inactive'}`} />
              <span>Neo4j</span>
            </div>
            <div className="status-indicator">
              <span className={`pulse-dot ${status?.milvus ? 'active' : 'inactive'}`} />
              <span>Milvus</span>
            </div>
          </div>
        </footer>
      </aside>

      {/* Outlet renders Dashboard, Graph, Discovery, Semantic, or Reasoning inside the shell. */}
      <main className="main-content">
        <Outlet />
      </main>
    </div>
  )
}

// React Router gives this single-page app multiple screens without full browser reloads.
import { BrowserRouter, Routes, Route } from 'react-router-dom'
// Layout is the permanent shell: sidebar plus the page area.
import Layout from './components/Layout'
// Dashboard is the main overview screen.
import Dashboard from './pages/Dashboard'
// Discovery supports searching programs, variables, copybooks, and entities.
import Discovery from './pages/Discovery'
// GraphExplorer shows graph and dependency relationships.
import GraphExplorer from './pages/GraphExplorer'
// SemanticLab shows contextual meaning and impact analysis.
import SemanticLab from './pages/SemanticLab'
// Reasoning shows business rules and modernization evidence.
import Reasoning from './pages/Reasoning'
// App.css contains the shared visual system and dashboard styling.
import './App.css'

// App defines the route table for every frontend screen.
function App() {
  return (
    // BrowserRouter reads and updates the browser URL.
    <BrowserRouter>
      {/* Routes chooses which page component should render for the current URL. */}
      <Routes>
        {/* Layout wraps every route below it, so the sidebar stays visible. */}
        <Route path="/" element={<Layout />}>
          {/* The index route is the dashboard at http://localhost:5173/. */}
          <Route index element={<Dashboard />} />
          {/* Each child route renders inside Layout's <Outlet />. */}
          <Route path="discovery" element={<Discovery />} />
          <Route path="graph" element={<GraphExplorer />} />
          <Route path="semantic" element={<SemanticLab />} />
          <Route path="reasoning" element={<Reasoning />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App

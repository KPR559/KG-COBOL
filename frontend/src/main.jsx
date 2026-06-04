// StrictMode helps React point out unsafe patterns during development.
import { StrictMode } from 'react'
// createRoot connects the React app to the real HTML element in index.html.
import { createRoot } from 'react-dom/client'
// index.css holds global browser reset styles.
import './index.css'
// App contains the route table and top-level page structure.
import App from './App.jsx'

// Find the <div id="root"> in index.html and render the React app inside it.
createRoot(document.getElementById('root')).render(
  // StrictMode wraps the app with extra development checks.
  <StrictMode>
    <App />
  </StrictMode>,
)

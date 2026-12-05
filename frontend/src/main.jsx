import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import './style.css'

class ErrorBoundary extends React.Component {
  constructor(props) { super(props); this.state = { error: null } }
  static getDerivedStateFromError(error) { return { error } }
  componentDidCatch(error, info) { console.error('ProcureIQ screen error', error, info) }
  render() {
    if (this.state.error) return <main style={{ fontFamily: 'sans-serif', margin: '12vh auto', maxWidth: 560, padding: 24, color: '#24334a' }}>
      <h1>ProcureIQ couldn’t display this result</h1>
      <p>The comparison may still have completed. Reload the page and try again.</p>
      <details><summary>Technical details</summary><pre style={{ whiteSpace: 'pre-wrap' }}>{String(this.state.error)}</pre></details>
      <button onClick={() => window.location.reload()}>Reload</button>
    </main>
    return this.props.children
  }
}

createRoot(document.getElementById('root')).render(<React.StrictMode><ErrorBoundary><App /></ErrorBoundary></React.StrictMode>)

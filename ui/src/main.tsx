import { createRoot } from 'react-dom/client'
import './design/tokens.css'
import './design/components.css'
import { App } from './App'

createRoot(document.getElementById('root')!).render(<App />)
if (location.search === '?smoke') void import('./smoke').then((m) => m.smoke())

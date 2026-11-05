import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
import "./styles/typography.css";
import "./styles/erp-ui.css";
import "./styles/stock-priority.css";
import "./styles/rhidroperu-theme.css";

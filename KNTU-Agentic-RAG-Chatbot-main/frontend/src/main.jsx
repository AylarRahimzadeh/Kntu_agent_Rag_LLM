import React from 'react'
import ReactDOM from 'react-dom/client'
import { MotionConfig } from 'motion/react'
import App from './App.jsx'
import './index.css'
import { ThemeProvider } from './context/ThemeContext'
import { ToastProvider } from './context/ToastContext'

document.documentElement.dir = 'rtl'
document.documentElement.lang = 'fa'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ThemeProvider>
      <ToastProvider>
        {/* Roadmap 0.5: motion/react drops transform/layout animations when the
            user asks for reduced motion, but keeps opacity fades so content
            still appears. JS timelines (GSAP/Typewriter) check the hook too. */}
        <MotionConfig reducedMotion="user">
          <App />
        </MotionConfig>
      </ToastProvider>
    </ThemeProvider>
  </React.StrictMode>
)

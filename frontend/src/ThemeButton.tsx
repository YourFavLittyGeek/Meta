import { useState } from 'react'

export function ThemeButton() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme)
  const other = theme === 'light' ? 'dark' : 'light'
  return (
    <button
      type="button" className="theme"
      onClick={() => {
        document.documentElement.dataset.theme = other
        setTheme(other)
        try {
          localStorage.setItem('theme', other)
        } catch {
          // Storage is blocked: the choice lasts until the page is closed
        }
      }}
    >
      {other === 'light' ? 'Light mode' : 'Dark mode'}
    </button>
  )
}

// Runs before the page is drawn, so a saved light theme does not flash dark first
(() => {
  const system = matchMedia('(prefers-color-scheme: light)')
  // The glass themes are dark or light, with glass on top: glass-night, glass-day and glass-black
  // Light and clear glass are gone. Who had chosen one of them gets the glass theme nearest to it
  const moved = { light: 'glass-day', 'glass-clear': 'glass-night' }
  window.showTheme = (chosen) => {
    const page = document.documentElement.dataset
    // "Like this computer" is daylight glass by day and dark by night
    const name = chosen === 'auto' ? (system.matches ? 'glass-day' : 'dark') : (moved[chosen] ?? chosen)
    // Dark glass is night glass on true black: the same rules, other colours
    const glass = /^glass-(night|day|black)$/.exec(name ?? '')?.[1]
    if (glass) page.glass = glass === 'black' ? 'night' : glass
    else delete page.glass
    if (glass === 'black') page.black = ''
    else delete page.black
    page.theme = glass === 'day' ? 'light' : 'dark'
  }
  const apply = () => {
    let saved = null
    try {
      saved = localStorage.getItem('theme')
    } catch {
      // Storage is blocked: Dark glass
    }
    // Who never chose a theme gets Dark glass
    window.showTheme(saved ?? 'glass-black')
  }
  apply()
  system.addEventListener('change', apply)
})()

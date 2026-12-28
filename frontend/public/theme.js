// Runs before the page is drawn, so a saved light theme does not flash dark first
(() => {
  const system = matchMedia('(prefers-color-scheme: light)')
  // The glass themes are dark or light, with glass on top: glass-night, glass-clear and glass-day
  window.showTheme = (name) => {
    const page = document.documentElement.dataset
    const glass = /^glass-(night|clear|day)$/.exec(name ?? '')?.[1]
    if (glass) page.glass = glass
    else delete page.glass
    page.theme = name === 'light' || glass === 'day' || (name === 'auto' && system.matches) ? 'light' : 'dark'
  }
  const apply = () => {
    let saved = null
    try {
      saved = localStorage.getItem('theme')
    } catch {
      // Storage is blocked: dark
    }
    window.showTheme(saved)
  }
  apply()
  system.addEventListener('change', apply)
})()

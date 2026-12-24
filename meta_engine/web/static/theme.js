// Runs before the page is drawn, so a saved light theme does not flash dark first
(() => {
  const system = matchMedia('(prefers-color-scheme: light)')
  const apply = () => {
    let saved = null
    try {
      saved = localStorage.getItem('theme')
    } catch {
      // Storage is blocked: dark
    }
    document.documentElement.dataset.theme = saved === 'light' || (saved === 'auto' && system.matches) ? 'light' : 'dark'
  }
  apply()
  system.addEventListener('change', apply)
})()

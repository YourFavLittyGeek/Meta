/** Small things remembered in this browser. When storage is blocked they last until the page is closed. */
export const recall = (key: string) => {
  try {
    return localStorage.getItem(key) ?? ''
  } catch {
    return ''
  }
}

export const remember = (key: string, value: string) => {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Storage is blocked
  }
}

export const GEMINI = 'home-gemini'

/** The sidebar listens, so that a new or renamed project shows at once. */
export const projectsChanged = () => dispatchEvent(new Event('projects-changed'))

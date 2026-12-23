// Runs before the page is drawn, so a saved light theme does not flash dark first
try {
  document.documentElement.dataset.theme = localStorage.getItem('theme') === 'light' ? 'light' : 'dark'
} catch {
  document.documentElement.dataset.theme = 'dark'
}

// Text size, chosen in Settings
try {
  var size = localStorage.getItem('text-size')
  if (size) document.documentElement.style.fontSize = size
} catch (e) {}

// Every drop menu opens as a glass list that matches the theme. The real select stays on the page,
// so keyboards, forms and the code that reads it work as before; a click opens this list instead of the system one.
// A long list, or a select marked data-sheet, opens as a sheet in the middle with a search at the top and the page blurred behind.

type Item = { value: string; label: string; disabled: boolean; group?: string }

let current: { select: HTMLSelectElement; close: (refocus?: boolean) => void } | null = null

const CHECK = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12.5 4.500 4.500L19 7.500"/></svg>'

function itemsOf(select: HTMLSelectElement): Item[] {
  return [...select.options].map((o) => ({ value: o.value, label: o.label || o.text, disabled: o.disabled || !!(o.parentElement as HTMLOptGroupElement).disabled, group: o.parentElement instanceof HTMLOptGroupElement ? o.parentElement.label : undefined }))
}

function nameOf(select: HTMLSelectElement) {
  const own = select.getAttribute('aria-label')
  if (own) return own.trim()
  const label = select.labels?.[0]
  if (!label) return ''
  // The label's own words, not the options of the select inside it
  return [...label.childNodes].filter((n) => !(n instanceof HTMLSelectElement)).map((n) => n.textContent).join(' ').replace(/\s+/g, ' ').trim()
}

function choose(select: HTMLSelectElement, value: string) {
  if (select.value === value) return
  Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')!.set!.call(select, value)
  select.dispatchEvent(new Event('input', { bubbles: true }))
  select.dispatchEvent(new Event('change', { bubbles: true }))
}

function open(select: HTMLSelectElement) {
  const items = itemsOf(select)
  const sheet = select.dataset.sheet !== undefined || items.length > 12
  const searchable = sheet || items.length > 8
  const layer = document.createElement('div')
  layer.className = sheet ? 'select-scrim' : 'select-layer'
  const panel = document.createElement('div')
  panel.className = sheet ? 'select-sheet' : 'select-pop'
  panel.setAttribute('role', 'dialog')
  const name = nameOf(select)
  if (name) panel.setAttribute('aria-label', name)
  if (sheet && name) {
    const title = document.createElement('div')
    title.className = 'select-title'
    title.textContent = name
    panel.append(title)
  }
  let find: HTMLInputElement | null = null
  if (searchable) {
    find = document.createElement('input')
    find.type = 'search'
    find.className = 'select-find'
    find.placeholder = 'Search'
    find.setAttribute('aria-label', name ? `Search: ${name}` : 'Search')
    panel.append(find)
  }
  const list = document.createElement('ul')
  list.className = 'select-list'
  list.setAttribute('role', 'listbox')
  panel.append(list)
  const empty = document.createElement('p')
  empty.className = 'select-empty muted'
  empty.textContent = 'Nothing matches'
  layer.append(panel)

  let active = -1
  let rows: HTMLLIElement[] = []
  const draw = () => {
    const q = (find?.value ?? '').trim().toLowerCase()
    list.replaceChildren()
    rows = []
    let group: string | undefined
    for (const it of items) {
      if (q && !it.label.toLowerCase().includes(q)) continue
      if (it.group && it.group !== group) {
        group = it.group
        const h = document.createElement('li')
        h.className = 'select-group'
        h.setAttribute('role', 'presentation')
        h.textContent = it.group
        list.append(h)
      }
      const li = document.createElement('li')
      li.setAttribute('role', 'option')
      li.dataset.value = it.value
      const on = it.value === select.value
      li.setAttribute('aria-selected', String(on))
      if (it.disabled) li.setAttribute('aria-disabled', 'true')
      li.innerHTML = `<span class="select-check">${on ? CHECK : ''}</span>`
      const text = document.createElement('span')
      text.textContent = it.label
      li.append(text)
      list.append(li)
      if (!it.disabled) rows.push(li)
    }
    if (!rows.length) list.append(empty)
    active = Math.max(0, rows.findIndex((r) => r.dataset.value === select.value))
    mark()
  }
  const mark = () => rows.forEach((r, i) => r.toggleAttribute('data-active', i === active))
  const pick = (li: HTMLLIElement | undefined) => {
    if (!li || li.getAttribute('aria-disabled')) return
    close(true)
    choose(select, li.dataset.value!)
  }

  const place = () => {
    if (sheet) return
    const r = select.getBoundingClientRect()
    const below = innerHeight - r.bottom - 12
    const above = r.top - 12
    const up = below < 220 && above > below
    panel.style.minWidth = `${Math.max(r.width, 180)}px`
    panel.style.maxHeight = `${Math.max(140, Math.min(360, up ? above : below))}px`
    panel.style.left = `${Math.max(8, Math.min(r.left, innerWidth - Math.max(r.width, 180) - 8))}px`
    panel.style.top = up ? '' : `${r.bottom + 6}px`
    panel.style.bottom = up ? `${innerHeight - r.top + 6}px` : ''
  }

  const away = (e: PointerEvent) => {
    if (!panel.contains(e.target as Node) && e.target !== select) close(false)
  }
  const keys = (e: KeyboardEvent) => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true) }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (rows.length) active = (active + (e.key === 'ArrowDown' ? 1 : -1) + rows.length) % rows.length
      mark()
      rows[active]?.scrollIntoView({ block: 'nearest' })
    } else if (e.key === 'Enter') { e.preventDefault(); pick(rows[active]) }
    else if (e.key === 'Tab') close(false)
  }
  const scrolled = (e: Event) => { if (!sheet && !panel.contains(e.target as Node)) close(false) }
  const close = (refocus = false) => {
    if (current?.select !== select) return
    current = null
    removeEventListener('pointerdown', away, true)
    removeEventListener('keydown', keys, true)
    removeEventListener('scroll', scrolled, true)
    removeEventListener('resize', place)
    select.removeAttribute('data-open')
    if (sheet) document.body.removeAttribute('data-sheet')
    layer.remove()
    if (refocus) select.focus({ preventScroll: true })
  }

  list.addEventListener('click', (e) => pick((e.target as HTMLElement).closest('li[role=option]') as HTMLLIElement))
  list.addEventListener('pointermove', (e) => {
    const li = (e.target as HTMLElement).closest('li[role=option]') as HTMLLIElement | null
    const i = li ? rows.indexOf(li) : -1
    if (i >= 0 && i !== active) { active = i; mark() }
  })
  find?.addEventListener('input', draw)
  if (sheet) layer.addEventListener('click', (e) => { if (e.target === layer) close(true) })

  current?.close(false)
  current = { select, close }
  draw()
  document.body.append(layer)
  if (sheet) document.body.setAttribute('data-sheet', '')
  place()
  select.setAttribute('data-open', '')
  addEventListener('pointerdown', away, true)
  addEventListener('keydown', keys, true)
  addEventListener('scroll', scrolled, true)
  addEventListener('resize', place)
  if (find) find.focus({ preventScroll: true })
  else panel.tabIndex = -1, panel.focus({ preventScroll: true })
  rows[active]?.scrollIntoView({ block: 'nearest' })
}

const usable = (t: EventTarget | null): HTMLSelectElement | null => {
  const s = t instanceof Element ? t.closest('select') : null
  return s && !s.multiple && !s.disabled && s.size <= 1 && s.dataset.native === undefined ? s : null
}

export function glassSelects() {
  addEventListener('mousedown', (e) => {
    const s = usable(e.target)
    if (!s || e.button !== 0) return
    e.preventDefault()
    if (current?.select === s) return current.close(true)
    s.focus({ preventScroll: true })
    open(s)
  }, true)
  addEventListener('keydown', (e) => {
    const s = usable(e.target)
    if (!s || current?.select === s) return
    if (e.key === 'Enter' || e.key === ' ' || (e.altKey && e.key === 'ArrowDown')) { e.preventDefault(); open(s) }
  }, true)
}

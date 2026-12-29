/** The iris and the name. The letters are drawn, so no font has to be loaded for them. */
export function Logo() {
  return (
    <div className="logo" role="img" aria-label="Murph">
      <span className="murph" />
      <svg viewBox="0 0 520 100" fill="none" stroke="currentColor" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M8 92V8l33 52L74 8v84M128 8v52c0 21 12 32 30 32s30-11 30-32V8M242 92V8h30c17 0 27 9 27 24s-10 24-27 24h-30M274 56l27 36M352 92V8h30c17 0 28 10 28 26s-11 26-28 26h-30M458 8v84M512 8v84M458 49h54" />
      </svg>
    </div>
  )
}

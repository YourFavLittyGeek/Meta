const icon = (d: string) => () => <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>

export const Expand = icon('M9.5 2H14v4.5M14 2 9 7M6.500 14H2V9.500M2 14l5-5')
/** A page with an arrow into it */
export const Swap = icon('M9 1.800H4a1 1 0 0 0-1 1v10.400a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1V5.800zM9 1.800v4h4M8 11.800V8M6.300 9.600 8 7.900l1.700 1.700')
export const Save = icon('M8 2.500v7.500M4.800 7 8 10.200 11.200 7M3 13.500h10')
export const Close = icon('M4 4l8 8M12 4l-8 8')

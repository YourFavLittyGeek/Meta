import { recall, remember } from './store'

/** Whether the way through the pupil is shown. It is a large piece of code, so it is loaded only when it is needed. */
const KEY = 'flight'
export const FLOWN = 'flight-seen' // the whole way once, then the short one
export const flightOn = () => recall(KEY) !== 'off'
export const setFlight = (on: boolean) => remember(KEY, on ? '' : 'off')
export const plays = () => flightOn() && !matchMedia('(prefers-reduced-motion: reduce)').matches
export const flies = () => import('./fall')

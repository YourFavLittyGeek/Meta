import { useEffect, useState } from 'react'

/** Shown one after another while the AI works. */
const LINES = [
  'Wubba lubba dub dub!', 'Pickle Rick is on it', 'Asking a Meeseeks', 'Opening a portal to the library', 'Doing a little science, Morty',
  'Accio papers!', 'Up to no good, solemnly', 'Checking the Restricted Section', 'Brewing, like a potion',
  'Elementary, my dear Watson', 'The game is afoot', 'Following the white rabbit', 'Learning kung fu', 'Bending the spoon',
  'Using the Force', 'These are the papers you are looking for', 'Never tell me the odds', 'Punching it, Chewie', 'Making the Kessel Run',
  'Engage!', 'Making it so', 'Fascinating', 'Calibrating the flux capacitor', 'Reaching 88 miles per hour', 'Great Scott!',
  'PIVOT! PIVOT!', 'We were on a coffee break', 'Could this BE any more interesting?', 'Bazinga!', 'Knock, knock, knock. Penny?',
  'It will be legen… wait for it… dary!', 'Suiting up', 'Challenge accepted', 'Cool cool cool cool cool', 'Treating myself to one more thought',
  'Serenity now!', 'Yada yada yada', 'Identity theft is not a joke, Jim', 'That is what the data said', 'Bears. Beets. Battlestar Galactica.',
  "It's never lupus", 'Yeah, science!', 'Saying my name', 'Winter is coming, the answer too', 'One does not simply answer',
  'Second breakfast, then the answer', 'My precious… data', "I'll be back", 'Houston, we have a question', 'Hakuna matata',
  'Just keep swimming', 'To infinity and beyond', 'Running, Forrest, running', 'Life is like a box of abstracts', "D'oh! Thinking again",
  'Good news, everyone!', 'Inconceivable!', 'Assembling the Avengers', 'I could do this all day',
]

/** What the AI does now, a film or series line, and how long it has taken. */
export function Thinking({ what = 'Thinking', local }: { what?: string; local?: boolean }) {
  const [order] = useState(() => LINES.map((line) => ({ line, at: Math.random() })).sort((a, b) => a.at - b.at).map((x) => x.line))
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const started = Date.now()
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [])
  const n = Math.floor(seconds / 4)
  const time = seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`
  return (
    <div className="thinking">
      <span className="unseen" role="status">{what}</span>
      <p className="line" key={n} aria-hidden="true">{order[n % order.length]}</p>
      <p className="muted" aria-hidden="true">{what}{seconds > 2 && ` · ${time}`}{local && seconds > 14 && ' · An AI on your own computer needs a moment'}</p>
    </div>
  )
}

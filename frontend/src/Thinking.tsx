import { useEffect, useState } from 'react'
import { Murph } from './Murph'

const WUBBA = 'Wubba Lubba Dub-Dub'
let greeted = false // it comes first, once each time the window is opened

/** Shown one after another while the AI works. */
const LINES = [
  // Science fiction and fantasy
  WUBBA, 'Pickle Rick is on it', 'Asking a Meeseeks', 'Opening a portal to the library', 'Accio papers', 'Up to no good, solemnly',
  'Checking the Restricted Section', 'Following the white rabbit', 'Learning kung fu', 'Bending the spoon', 'There is no spoon', 'Using the Force',
  'These are the papers you are looking for', 'Never tell me the odds', 'Punching it, Chewie', 'Making the Kessel Run', 'Do or do not, there is no try',
  'Making it so', 'Boldly going where no reviewer has gone before', 'Beaming up the results', 'Calibrating the flux capacitor', 'Reaching 88 miles per hour', 'Great Scott',
  'Where we are going, we do not need roads', 'One does not simply finish a review', 'Second breakfast first', 'My precious data', 'You shall not pass without a citation',
  'Winter is coming, and so is the answer', 'You know nothing, Jon Snow, but the papers do', 'A reviewer always pays their debts', 'The spice must flow', 'Phoning home',
  'Now I am become Methods, destroyer of bias', 'Entering a dream within a dream', 'Asking TARS to set honesty to 90 percent', 'Running up that hill', 'Friends do not lie, and neither do forest plots',
  'This is the way', "I'll be back", 'Opening the pod bay doors', 'Eleven is moving it with her mind', 'Wibbly wobbly, timey wimey', 'Allons-y', 'May the odds be ever in your favour',
  // Heroes
  'Assembling the Avengers', 'I could do this all day', 'I am inevitable, says the deadline', 'With great power comes great sample size', 'Why so serious', 'Wakanda forever',
  'To the Batcave', 'I am Groot', 'Dormammu, I have come to bargain', 'Puny bias', 'Perfectly balanced, as all trials should be',
  // Comedies
  'PIVOT', 'We were on a coffee break', 'Could this BE any more interesting', 'How you doin', 'Joey does not share data', 'Bazinga', 'Knock, knock, knock. Penny', 'Legen, wait for it, dary',
  'Suiting up', 'Challenge accepted', 'Cool cool cool cool cool', 'Nine-nine', 'Title of your systematic review', 'Treat yourself to one more thought', 'Serenity now', 'Yada yada yada', 'No soup for you',
  'Identity theft is not a joke, Jim', 'That is what the data said', 'Bears. Beets. Battlestar Galactica', 'I declare significance', 'Would I rather be feared or cited? Both',
  'Six seasons and a meta-analysis', "D'oh, thinking again", 'Good news, everyone', 'Excellent, says Mr. Burns', 'Oh my God, they killed the null hypothesis', 'Ew, David', 'Clear eyes, full hearts, small p',
  'I have made a huge mistake, checking again', 'There is always money in the banana stand', 'How do you do, fellow researchers',
  // Detectives, doctors and dramas
  'Elementary, my dear Watson', 'The game is afoot', 'Going to the mind palace', "It's never lupus", 'Everybody lies, except the raw data', 'Yeah, science', 'Say my name', 'I am the one who knocks',
  'Better call a statistician', 'Just one more thing', 'By order of the Peaky Blinders', 'Omar comin', 'The truth is out there', 'I want to believe the abstract', 'You can not handle the truth',
  'Pick me, choose me, cite me', 'Who are you, and where is your control group', 'We have to go back', 'Shaken, not stirred', 'Bond, covalent bond',
  // Films
  'Houston, we have a question', 'Hakuna matata', 'Just keep swimming', 'To infinity and beyond', 'Running, Forrest, running', 'Life is like a box of abstracts', 'Inconceivable',
  'My name is Inigo Montoya, prepare to be reviewed', 'Making an offer you cannot refuse', 'Here is looking at you, cohort', 'There is no place like home', 'We are going to need a bigger sample',
  'Life finds a way', 'Hold on to your butts', 'Keep the change, you filthy animal', 'Wax on, wax off', 'The first rule of peer review', 'Get busy reading, or get busy writing',
  'Carpe diem, seize the data', 'I see significant people', 'Are you not entertained', 'On Wednesdays we wear pink', 'As if', 'Nobody puts Baby in the exclusion list', 'Do not panic, and bring a towel',
  'Some people are worth melting for', 'Ohana means nobody gets left behind', 'Just a spoonful of sugar', 'Ogres are like onions, reviews have layers', 'Wingardium leviosa, not leviosar',
]
const EACH = 9

/** While the AI works: a line from a film or a series, and how long it has taken. A screen reader hears `what`. */
export function Thinking({ what = 'Thinking', murph }: { what?: string; murph?: boolean }) {
  const [order] = useState(() => LINES.map((line) => ({ line, at: Math.random() })).sort((a, b) => a.at - b.at).map((x) => (x.line === WUBBA && !greeted ? { ...x, at: -1 } : x)).sort((a, b) => a.at - b.at).map((x) => x.line))
  useEffect(() => { greeted = true }, [])
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const started = Date.now()
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [])
  const n = Math.floor(seconds / EACH)
  return (
    <p className="thinking">
      {murph && <Murph mood="thinking" size={30} />}
      <span className="unseen" role="status">{what}</span>
      <span className="line" key={n} aria-hidden="true">{order[n % order.length]}<i className="dots"><i>.</i><i>.</i><i>.</i></i></span>
      <span className="time" aria-hidden="true">{seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`}</span>
    </p>
  )
}

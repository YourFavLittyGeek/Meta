/** Said by, in: one of these waits in the empty box on the home page. */
const LINES = 'quotes'
export const quotesShown = () => { try { return localStorage.getItem(LINES) !== '0' } catch { return true } }
export const showQuotes = (on: boolean) => { try { localStorage.setItem(LINES, on ? '1' : '0') } catch { /* Storage is blocked: they stay on */ } }
export const QUOTES: [string, string][] = [
  ["Nobody exists on purpose, nobody belongs anywhere, everybody's gonna die. Come watch TV.", 'Morty, Rick and Morty'],
  ["Your boos mean nothing. I've seen what makes you cheer.", 'Rick, Rick and Morty'],
  ['Existence is pain to a Meeseeks!', 'Mr. Meeseeks, Rick and Morty'],
  ['Wubba lubba dub dub!', 'Rick, Rick and Morty'],
  ['Sometimes science is more art than science.', 'Rick, Rick and Morty'],
  ['I solemnly swear that I am up to no good.', "Harry Potter and the Prisoner of Azkaban"],
  ['Mischief managed.', 'Harry Potter and the Prisoner of Azkaban'],
  ['It does not do to dwell on dreams and forget to live.', 'Dumbledore, Harry Potter'],
  ['Happiness can be found even in the darkest of times, if one only remembers to turn on the light.', 'Dumbledore, Harry Potter'],
  ['Fear of a name only increases fear of the thing itself.', 'Hermione, Harry Potter'],
  ['After all this time? Always.', 'Dumbledore and Snape, Harry Potter'],
  ['No matter where you run into it, prejudice obscures the truth.', 'Juror 8, 12 Angry Men'],
  ['When you look at someone through rose-colored glasses, all the red flags just look like flags.', 'Wanda, BoJack Horseman'],
  ['Every day it gets a little easier. But you gotta do it every day. That’s the hard part.', 'The jogging baboon, BoJack Horseman'],
  ['Every lie we tell incurs a debt to the truth.', 'Legasov, Chernobyl'],
  ["You're gonna need a bigger boat.", 'Brody, Jaws'],
  ['Never tell me the odds!', 'Han Solo, The Empire Strikes Back'],
  ['Do. Or do not. There is no try.', 'Yoda, The Empire Strikes Back'],
  ['You keep using that word. I do not think it means what you think it means.', 'Inigo Montoya, The Princess Bride'],
  ['Round up the usual suspects.', 'Captain Renault, Casablanca'],
  ["You can't handle the truth!", 'Colonel Jessup, A Few Good Men'],
  ['Show me the money!', 'Rod Tidwell, Jerry Maguire'],
  ['Why so serious?', 'The Joker, The Dark Knight'],
  ['There is no spoon.', 'The Matrix'],
  ['I am the one who knocks.', 'Walter White, Breaking Bad'],
  ['A mind needs books like a sword needs a whetstone.', 'Tyrion, Game of Thrones'],
  ['You know nothing, Jon Snow.', 'Ygritte, Game of Thrones'],
  ["I'm not superstitious, but I am a little stitious.", 'Michael Scott, The Office'],
  ['All we have to decide is what to do with the time that is given to us.', 'Gandalf, The Fellowship of the Ring'],
  ["Roads? Where we're going, we don't need roads.", 'Doc Brown, Back to the Future'],
  ['Everybody lies.', 'Dr. House, House'],
  ['The truth is out there.', 'The X-Files'],
  ['Carpe diem. Seize the day, boys.', 'John Keating, Dead Poets Society'],
  ["I'm gonna make him an offer he can't refuse.", 'Vito Corleone, The Godfather'],
  ['To infinity and beyond!', 'Buzz Lightyear, Toy Story'],
  ['Just keep swimming.', 'Dory, Finding Nemo'],
  ["Toto, I've a feeling we're not in Kansas anymore.", 'Dorothy, The Wizard of Oz'],
  ["Here's looking at you, kid.", 'Rick, Casablanca'],
  ['May the Force be with you.', 'Star Wars'],
  ["I'll be back.", 'The Terminator'],
  ['Hasta la vista, baby.', 'Terminator 2: Judgment Day'],
  ['Life moves pretty fast. If you don’t stop and look around once in a while, you could miss it.', "Ferris, Ferris Bueller's Day Off"],
  ['Get busy living, or get busy dying.', 'Andy, The Shawshank Redemption'],
  ['With great power comes great responsibility.', 'Uncle Ben, Spider-Man'],
  ['Why do we fall? So we can learn to pick ourselves up.', 'Thomas Wayne, Batman Begins'],
  ['You is kind. You is smart. You is important.', 'Aibileen, The Help'],
  ['Hakuna matata.', 'Timon and Pumbaa, The Lion King'],
  ['Elementary, my dear Watson.', 'The Adventures of Sherlock Holmes'],
  ['How you doin’?', 'Joey, Friends'],
  ['We were on a break!', 'Ross, Friends'],
  ['Pivot! Pivot! Pivot!', 'Ross, Friends'],
  ['Could I BE wearing any more clothes?', 'Joey, Friends'],
  ['Bazinga!', 'Sheldon, The Big Bang Theory'],
  ["I'm not crazy. My mother had me tested.", 'Sheldon, The Big Bang Theory'],
  ['Challenge accepted!', 'Barney, How I Met Your Mother'],
  ["When I get sad, I stop being sad and be awesome instead.", 'Barney, How I Met Your Mother'],
  ["That's what she said.", 'Michael Scott, The Office'],
  ['Bears. Beets. Battlestar Galactica.', 'Jim, The Office'],
  ['Serenity now!', 'Frank Costanza, Seinfeld'],
  ['No soup for you!', 'The Soup Nazi, Seinfeld'],
  ['Treat yo self!', 'Donna and Tom, Parks and Recreation'],
  ['Cool cool cool.', 'Abed, Community'],
  ['Good news, everyone!', 'Professor Farnsworth, Futurama'],
  ["D'oh!", 'Homer, The Simpsons'],
  ['Yeah, science!', 'Jesse, Breaking Bad'],
]

const KEY = 'last-quote'

/** Another one each time, also after the app was closed. */
export function anyQuote(): number {
  let last = -1
  try {
    last = Number(localStorage.getItem(KEY) ?? -1)
  } catch {
    // Storage is blocked: then the same line can come twice
  }
  let next = Math.floor(Math.random() * (QUOTES.length - 1))
  if (next >= last && last >= 0) next++
  try {
    localStorage.setItem(KEY, String(next))
  } catch {
    // as above
  }
  return next
}

var e=`# Ganymede: Network meta-analysis

*It moves in step with Io and Europa. Three moons, one network.*

[← Callisto](13-callisto.md) · [All planets](README.md) · [Io →](15-io.md)

<a id="index"></a>

**Index: 7 lessons**

1. **[Direct and indirect](#lesson-1)**
   [Example 1: Who’s taller, Ben or Mia?](#lesson-1-1) · [Example 2: Three pizzerias](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[Reading a network plot](#lesson-2)**
   [Example 1: A map of tests](#lesson-2-1) · [Example 2: A net with a hole](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[Transitivity](#lesson-3)**
   [Example 1: Was it the same Tom?](#lesson-3-1) · [Example 2: Hotels in summer and in winter](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[Inconsistency](#lesson-4)**
   [Example 1: Two ways, two answers](#lesson-4-1) · [Example 2: When they fit](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[League table](#lesson-5)**
   [Example 1: Football, but with pizza](#lesson-5-1) · [Example 2: Your turn, with hotels](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[Ranking treatments](#lesson-6)**
   [Example 1: The gold medal](#lesson-6-1) · [Example 2: The lucky newcomer](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)
7. **[CINeMA](#lesson-7)**
   [Example 1: How sure are you about this ranking?](#lesson-7-1) · [Example 2: Not the same trust for each pair](#lesson-7-2) · [In short](#lesson-7-3) · [In medicine](#lesson-7-4) · [Check yourself](#lesson-7-5)

---

<a id="lesson-1"></a>

## 1. Direct and indirect

<a id="lesson-1-1"></a>

### Example 1: Who’s taller, Ben or Mia?

<!--board net {"nodes":[["Ben",6],["Tom",8],["Mia",6]],"edges":[[0,1,2,"Ben is 10 cm taller than Tom"],[2,1,2,"Mia is 4 cm taller than Tom"]],"indirect":[0,2]}-->

> **On the board**
>
> - **Ben – Tom:** Ben is 10 cm taller than Tom
> - **Mia – Tom:** Mia is 4 cm taller than Tom

Ben and Mia have never stood next to each other. But Ben stood next to Tom, and so did Mia.

👉 **Tap the two lines.** Can you now say who’s taller, Ben or Mia?

Ben is 10 cm taller than Tom, Mia 4 cm. So Ben is 6 cm taller than **Mia**. You found it out without ever seeing them together! <!--ind-->

What you measured yourself is **direct**. What you worked out through Tom is **indirect**. <!--edges ind-->

<a id="lesson-1-2"></a>

### Example 2: Three pizzerias

<!--board net {"nodes":[["Tony’s",9],["Mario’s",12],["Luigi’s",7]],"edges":[[0,1,4,"4 tests: Tony’s is 2 points better"],[1,2,3,"3 tests: Luigi’s is 0.5 points better than Mario’s"]],"indirect":[0,2]}-->

> **On the board**
>
> - **Tony’s – Mario’s:** 4 tests: Tony’s is 2 points better
> - **Mario’s – Luigi’s:** 3 tests: Luigi’s is 0.5 points better than Mario’s

Tony’s was tested against Mario’s, and Luigi’s against Mario’s. Nobody ever tested Tony’s against Luigi’s.

👉 **Tap the lines** and work it out: is Tony’s better than Luigi’s, and by how much?

2 minus 0.5 is 1.5 points. But careful: this way is **less sure**, because both tests can be a bit wrong, and the mistakes add up. <!--ind-->

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** you can compare two things that nobody compared directly, if both were compared with the same third one.

| If | It means | So you |
|---|---|---|
| Only direct studies | The plain way | A normal meta-analysis is enough |
| Only indirect | Possible, but less sure | Say it clearly |
| Both | They’re put together | You get a stronger answer, if they agree |
| No path from one to the other | No way to compare | You can’t |

- **The name:** a network meta-analysis, NMA, puts many such comparisons in one net.
- **When to use it:** when there are three or more treatments, and you want to know which is best.

<a id="lesson-1-4"></a>

### In medicine

Five trials test drug A against placebo, and four test drug B against placebo. No company pays for a trial of A against B. (Guess why!) With an indirect comparison, you can still get an answer.

<a id="lesson-1-5"></a>

### Check yourself

**A was compared with C, and B with C. What can you work out?**
- [x] A against B, indirectly — Right.
- [ ] Nothing — C connects them.

**Which one is usually surer, if the number of studies is the same?**
- [x] The direct one — Yes.
- [ ] The indirect one — Two unsure steps make it less sure.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. Reading a network plot

<a id="lesson-2-1"></a>

### Example 1: A map of tests

<!--board net {"nodes":[["Tony’s",20],["Mario’s",45],["Luigi’s",12],["Anna’s",8],["Gino’s",4]],"edges":[[0,1,5,"5 tests"],[1,2,3,"3 tests"],[0,2,1,"only 1 test"],[1,3,2,"2 tests"],[1,4,1,"only 1 test"]]}-->

> **On the board**
>
> - **Tony’s – Mario’s:** 5 tests
> - **Mario’s – Luigi’s:** 3 tests
> - **Tony’s – Luigi’s:** only 1 test
> - **Mario’s – Anna’s:** 2 tests
> - **Mario’s – Gino’s:** only 1 test

It looks like a map of the metro. **Every circle** is a pizzeria. A big circle: many people ate there. <!--nodes-->

**Every line** is a real comparison. A thick line: many tests. No line: nobody ever compared them. <!--edges-->

👉 **Tap the lines.** Who was tested most? And who hangs on only one test?

**Mario’s** is in the middle, everybody was compared with him. **Gino’s** hangs on one thin line. Be careful with everything about Gino’s. <!--n1 n4-->

<a id="lesson-2-2"></a>

### Example 2: A net with a hole

<!--board net {"nodes":[["Beach hotel",15],["City hotel",12],["Camping",8],["Cruise",9]],"edges":[[0,1,4,"4 comparisons"],[2,3,2,"2 comparisons"]]}-->

> **On the board**
>
> - **Beach hotel – City hotel:** 4 comparisons
> - **Camping – Cruise:** 2 comparisons

Holidays this time. Look closely: can you compare **the beach hotel** with **the cruise**? <!--n0 n3-->

No! There are two islands without a bridge. No path from one to the other. So this isn’t one network, and you can’t put it into one analysis. <!--edges-->

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** the network plot shows who was compared with whom, and how often.

| If | It means | So you |
|---|---|---|
| A thick line | Many studies | This comparison is on solid ground |
| A thin line | One or two studies | Be careful with it |
| No line | Never compared directly | Only indirect evidence |
| Two parts without a connection | Not one network | Don’t analyse them together |
| Everything goes through placebo (a star) | Hardly any direct comparisons | You can’t check if direct and indirect agree |

- **Read the note:** what circle size and line width mean isn’t the same in every paper.

<a id="lesson-2-4"></a>

### In medicine

<!--board net {"nodes":[["Placebo",60],["Drug A",35],["Drug B",28],["Drug C",10],["Drug D",14]],"edges":[[0,1,6,"6 trials"],[0,2,5,"5 trials"],[1,2,2,"2 trials"],[0,3,1,"1 trial, 80 patients"],[0,4,2,"2 trials"]]}-->

> **On the board**
>
> - **Placebo – Drug A:** 6 trials
> - **Placebo – Drug B:** 5 trials
> - **Drug A – Drug B:** 2 trials
> - **Placebo – Drug C:** 1 trial, 80 patients
> - **Placebo – Drug D:** 2 trials

👉 **Tap the lines.** A headline says: “Drug C is the best!” What do you think?

**Drug C** hangs on one trial with 80 patients. Maybe it’s the best, maybe it was lucky. <!--n3 e3-->

<a id="lesson-2-5"></a>

### Check yourself

**There’s no line between A and B. What does it mean?**
- [ ] They’re the same — We don’t know that.
- [x] No study compared them directly — Right.

**A treatment hangs on one thin line. What do you do?**
- [x] Be careful with its results — Yes.
- [ ] Trust it, it’s special — No.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. Transitivity

<a id="lesson-3-1"></a>

### Example 1: Was it the same Tom?

<!--board cards {"cards":[["Ben stood next to Tom…","…last week. Tom is grown up. Ben is 10 cm taller."],["Mia stood next to Tom…","…five years ago! Tom was a child then."],["So who’s taller, Ben or Mia?","You can’t say. Tom wasn’t the same."]]}-->

> **On the board**
>
> - **Ben stood next to Tom…:** …last week. Tom is grown up. Ben is 10 cm taller.
> - **Mia stood next to Tom…:** …five years ago! Tom was a child then.
> - **So who’s taller, Ben or Mia?:** You can’t say. Tom wasn’t the same.

We said: Ben is taller than Mia, because of Tom.

👉 But **tap the cards** and see what I forgot to tell you.

An indirect comparison only works if the one in the middle is really the same in both. That’s transitivity (you may go from A over B to C).

<a id="lesson-3-2"></a>

### Example 2: Hotels in summer and in winter

<!--board table {"head":["Test","Season","Guests"],"rows":[["Beach against city hotel","summer","families"],["Mountain against city hotel","winter","skiers"]]}-->

> **On the board**
>
> | Test | Season | Guests |
> | --- | --- | --- |
> | Beach against city hotel | summer | families |
> | Mountain against city hotel | winter | skiers |

Can you compare the beach with the mountains, through the city hotel?

Look at **the season** and **the guests**. Other people, other time. The city hotel in July isn’t the city hotel in January. So better not. <!--c1 c2-->

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** if it’s fair to compare treatments through a third one.

| If | It means | So you |
|---|---|---|
| The studies are alike in people, dose and time | Each patient could have been in any of them | An indirect comparison is fair |
| One group of studies has much sicker patients | Not the same middle | Don’t compare, or only with great care |
| You can’t find out who was in the studies | You can’t check it | Trust it less |

- **How to check it:** no test can do it for you. Make a table of age, illness, dose and year for each comparison, and look at it.
- **A good question:** could any patient of this network have been given any of these treatments?

<a id="lesson-3-4"></a>

### In medicine

A was tested against placebo in the 1990s, in hospital. B was tested against placebo last year, in people at home. The two placebo groups have nothing in common. The computer will still give you “A against B” with a nice interval. It doesn’t know. You do.

<a id="lesson-3-5"></a>

### Check yourself

**Who can check transitivity?**
- [ ] The program — It only sees numbers.
- [x] You, by comparing who was in the studies — Right.

**In the A trials, people are 40 years old. In the B trials, 75. What do you do?**
- [x] Be very careful with A against B — Yes.
- [ ] Nothing, the program corrects it — No, it doesn’t.

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. Inconsistency

<a id="lesson-4-1"></a>

### Example 1: Two ways, two answers

<!--board net {"nodes":[["Tony’s",10],["Mario’s",10],["Luigi’s",10]],"edges":[[0,1,3,"Tony’s is 2 points better than Mario’s"],[2,1,3,"Luigi’s is 0.5 points better than Mario’s"],[0,2,2,"Asked directly: Luigi’s is 1 point better than Tony’s!"]]}-->

> **On the board**
>
> - **Tony’s – Mario’s:** Tony’s is 2 points better than Mario’s
> - **Luigi’s – Mario’s:** Luigi’s is 0.5 points better than Mario’s
> - **Tony’s – Luigi’s:** Asked directly: Luigi’s is 1 point better than Tony’s!

This time, there’s also a direct test of Tony’s against Luigi’s.

👉 **Tap all three lines** and compare the two ways.

Through Mario’s, Tony’s should be 1.5 points **better** than Luigi’s. But asked directly, Tony’s is 1 point **worse**! The two ways don’t fit. That’s inconsistency. <!--e0 e1 e2-->

<a id="lesson-4-2"></a>

### Example 2: When they fit

<!--board forest {"rows":[["Direct",-1.4,-2.3,-0.5],["Indirect",-1.1,-2.6,0.4],["Both together",-1.3,-2.1,-0.5]],"min":-4,"max":2,"ticks":[-4,-3,-2,-1,0,1],"left":"beach better","right":"city better","show":[],"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Direct | -1.4 | -2.3 | -0.5 |
> | Indirect | -1.1 | -2.6 | 0.4 |
> | Both together | -1.3 | -2.1 | -0.5 |
>
> Left: beach better. Right: city better.

Beach or city hotel? **Asked directly** and **worked out**: nearly the same. So you can put them **together**, and you’re a bit surer. <!--r0 r1 r2-->

<a id="lesson-4-3"></a>

### In short

- **What it tells you:** if the direct and the indirect way give the same answer.

| If | It means | So you |
|---|---|---|
| They’re close, large p-value | No sign of a problem | Use the network result |
| They’re far apart, small p-value | Something isn’t the same | Look for the reason. Neither way is right just because of its name |
| There’s no closed loop (no triangle) | You can’t check it | Say so |

- **The tests you’ll meet:** node-splitting looks at one comparison at a time. The global test looks at the whole network at once.
- **Large p isn’t proof.** These tests often miss a problem. So you still check transitivity yourself.

<a id="lesson-4-4"></a>

### In medicine

Direct: drug A lowers pain more than B, by 0.8. Indirect: B is better, by 0.6. Node-splitting says p = 0.02. You look closer and find: in the direct trials, B was given in a very low dose. There’s your reason.

<a id="lesson-4-5"></a>

### Check yourself

**Direct says −1.4, indirect says −1.1. What do you think?**
- [x] They fit together — Right.
- [ ] A big problem — That’s just a small difference.

**The network is a star, all against placebo. Can you check inconsistency?**
- [ ] Yes — There’s no direct comparison to check against.
- [x] No, there’s no closed loop — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. League table

<a id="lesson-5-1"></a>

### Example 1: Football, but with pizza

<!--board table {"head":["","Mario’s","Luigi’s","Anna’s"],"rows":[["Tony’s","2.0 (1.2 to 2.8)","1.5 (0.4 to 2.6)","0.6 (−0.7 to 1.9)"],["Mario’s","","−0.5 (−1.4 to 0.4)","−1.4 (−2.8 to 0.0)"],["Luigi’s","","","−0.9 (−2.4 to 0.6)"]],"note":"Points: the one on the left minus the one at the top"}-->

> **On the board**
>
> |  | Mario’s | Luigi’s | Anna’s |
> | --- | --- | --- | --- |
> | Tony’s | 2.0 (1.2 to 2.8) | 1.5 (0.4 to 2.6) | 0.6 (−0.7 to 1.9) |
> | Mario’s |  | −0.5 (−1.4 to 0.4) | −1.4 (−2.8 to 0.0) |
> | Luigi’s |  |  | −0.9 (−2.4 to 0.6) |
>
> Points: the one on the left minus the one at the top

Four pizzerias, everyone against everyone. How do you put that in one table? Like in football!

Find **Tony’s** on the left and **Mario’s** at the top. Where they meet, it says 2.0. So Tony’s is 2 points better. <!--r0c1-->

Now Tony’s against **Anna’s**: 0.6, but from −0.7 to 1.9. The 0 is inside, so we don’t know who’s better. <!--r0c3-->

<a id="lesson-5-2"></a>

### Example 2: Your turn, with hotels

<!--board table {"head":["","City","Camping"],"rows":[["Beach","1.3 (0.5 to 2.1)","2.2 (0.9 to 3.5)"],["City","","0.9 (−0.4 to 2.2)"]],"hide":[[0,1],[0,2],[1,2]],"note":"Points: the one on the left minus the one at the top"}-->

> **On the board**
>
> |  | City | Camping |
> | --- | --- | --- |
> | Beach | 1.3 (0.5 to 2.1) | 2.2 (0.9 to 3.5) |
> | City |  | 0.9 (−0.4 to 2.2) |
>
> Points: the one on the left minus the one at the top

👉 Is the city hotel better than camping? **Tap the right box** to find out.

**0.9, from −0.4 to 2.2.** It looks a bit better, but the 0 is inside. So: we’re not sure. <!--r1c2-->

<a id="lesson-5-3"></a>

### In short

- **What it tells you:** the league table has the result of every treatment against every other one.

| If | It means | So you |
|---|---|---|
| The interval doesn’t include “no difference” | A clear winner in this pair | Look how big the difference is |
| It includes “no difference” | Not clear | Don’t call one of them better |
| The table has two halves with different numbers | Often network results in one, direct ones in the other | Read the note below the table |

- **Always read first:** which one is compared with which? Left against top, or the other way round? Papers do both!
- **For ratios**, “no difference” is 1. For differences, it’s 0.

<a id="lesson-5-4"></a>

### In medicine

<!--board table {"head":["","Drug B","Drug C","Placebo"],"rows":[["Drug A","0.85 (0.70 to 1.03)","0.72 (0.55 to 0.94)","0.60 (0.50 to 0.72)"],["Drug B","","0.85 (0.63 to 1.14)","0.71 (0.60 to 0.84)"],["Drug C","","","0.83 (0.65 to 1.06)"]],"note":"Risk ratio of death: left against top. Below 1 is good for the one on the left."}-->

> **On the board**
>
> |  | Drug B | Drug C | Placebo |
> | --- | --- | --- | --- |
> | Drug A | 0.85 (0.70 to 1.03) | 0.72 (0.55 to 0.94) | 0.60 (0.50 to 0.72) |
> | Drug B |  | 0.85 (0.63 to 1.14) | 0.71 (0.60 to 0.84) |
> | Drug C |  |  | 0.83 (0.65 to 1.06) |
>
> Risk ratio of death: left against top. Below 1 is good for the one on the left.

**Against placebo**, A and B are clearly better, C isn’t. <!--c3-->

But is **A better than B**? 0.85, from 0.70 to 1.03. The 1 is inside. So you can’t say A is the winner. <!--r0c1-->

<a id="lesson-5-5"></a>

### Check yourself

**Row A, column B: RR 0.70 (0.55 to 0.89) for infections. What does it mean?**
- [x] Fewer infections with A than with B — Right.
- [ ] Fewer infections with B — Left against top, and below 1 is good for the left one.

**What do you check before you read any number?**
- [x] Who is compared with whom — Yes.
- [ ] The biggest number — That could go in either direction.

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. Ranking treatments

<a id="lesson-6-1"></a>

### Example 1: The gold medal

<!--board bars {"bars":[["Tony’s",82],["Anna’s",76],["Luigi’s",30],["Mario’s",12]],"unit":"%","max":100}-->

> **On the board**
>
> |  | % |
> | --- | --- |
> | Tony’s | 82 |
> | Anna’s | 76 |
> | Luigi’s | 30 |
> | Mario’s | 12 |

Everybody loves a ranking. Here **Tony’s** has 82%, **Anna’s** 76%. This number is called SUCRA. 100% means: the model puts it first every time. 0% means: last every time. <!--b0 b1-->

So Tony’s wins? Look back at the league table: Tony’s against Anna’s was 0.6, and the 0 was inside. We don’t know who’s better!

It’s like a race. One is first, but only by the length of a nose. The medal doesn’t tell you that.

<a id="lesson-6-2"></a>

### Example 2: The lucky newcomer

<!--board forest {"rows":[["Beach hotel, 20 tests",1.3,1.1,1.5],["New hotel, 1 test",1.7,-0.8,4.2],["City hotel, 15 tests",0.5,0.3,0.7]],"min":-2,"max":5,"ticks":[-1,0,1,2,3,4],"left":"worse","right":"better than camping","show":[],"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Beach hotel, 20 tests | 1.3 | 1.1 | 1.5 |
> | New hotel, 1 test | 1.7 | -0.8 | 4.2 |
> | City hotel, 15 tests | 0.5 | 0.3 | 0.7 |
>
> Left: worse. Right: better than camping.

**The new hotel** has the best number, so it often comes first. But look at its line! It could also be worse than camping. <!--r1-->

Rankings love such surprises. **The beach hotel** is the safer choice. <!--r0-->

<a id="lesson-6-3"></a>

### In short

- **What it tells you:** the ranking puts treatments in order, from probably best to probably worst.

| If | It means | So you |
|---|---|---|
| SUCRA near 100% | Often among the best | Look at the real effect and its interval |
| Two are close, like 82% and 76% | Practically the same | Don’t make a winner out of it |
| The first one has only one small study | It may be luck | Don’t trust the medal |
| The best for benefit is the worst for harm | You need both rankings | Look at them side by side |

- **The names:** SUCRA is short for “surface under the cumulative ranking curve”. The P-score is nearly the same thing.
- **Golden rule:** never read a ranking without the effects.

<a id="lesson-6-4"></a>

### In medicine

“Drug D ranks first for pain (SUCRA 88%).” Before you prescribe it: how much better is it than number two? How many patients? And where does it rank for side effects? Often you’ll find: 0.2 points better, 90 patients, and last place for side effects.

<a id="lesson-6-5"></a>

### Check yourself

**A has SUCRA 80%, B has 75%. Is A better?**
- [ ] Yes, 80 is more than 75 — Only by a nose, maybe not at all.
- [x] We must look at A against B in the league table — Right.

**What does a ranking hide?**
- [x] How big and how sure the differences are — Yes.
- [ ] The names — No, those are there.

[↑ Back to the index](#index)

---

<a id="lesson-7"></a>

## 7. CINeMA

<a id="lesson-7-1"></a>

### Example 1: How sure are you about this ranking?

<!--board flow {"steps":[["Were the tests fair?","risk of bias in the studies"],["Is something missing?","quiet pizzerias"],["Were they about your question?","kids’ pizza, but you’re an adult?"],["Is the range narrow enough?","or could it be anything?"],["Do the tests agree?","or is one 9 and another one 3?"],["Do both ways agree?","direct and indirect"]]}-->

> **On the board**
>
> - **Were the tests fair?** risk of bias in the studies
> - **Is something missing?** quiet pizzerias
> - **Were they about your question?** kids’ pizza, but you’re an adult?
> - **Is the range narrow enough?** or could it be anything?
> - **Do the tests agree?** or is one 9 and another one 3?
> - **Do both ways agree?** direct and indirect

You have a whole net of pizzerias. But how much can you trust each result? You ask six questions.

👉 **Tap them.** You know every one of these from other planets!

That’s CINeMA. It has nothing to do with films: it’s short for “Confidence In Network Meta-Analysis”.

<a id="lesson-7-2"></a>

### Example 2: Not the same trust for each pair

<!--board table {"head":["Pair","Fair","Nothing missing","Range","Agree","Trust"],"rows":[["Beach and city","g:","g:","g:","g:","high"],["Beach and camping","g:","g:","y:","g:","moderate"],["City and cruise","r:","y:","r:","g:","very low"]],"hide":[[0,5],[1,5],[2,5]]}-->

> **On the board**
>
> | Pair | Fair | Nothing missing | Range | Agree | Trust |
> | --- | --- | --- | --- | --- | --- |
> | Beach and city | 🟢 | 🟢 | 🟢 | 🟢 | high |
> | Beach and camping | 🟢 | 🟢 | 🟡 | 🟢 | moderate |
> | City and cruise | 🔴 | 🟡 | 🔴 | 🟢 | very low |

In one network, some answers are solid and others are shaky. So you don’t give one grade for the whole net, but one for **each pair**.

👉 Look at the lights, guess, and **tap the last column**.

<a id="lesson-7-3"></a>

### In short

- **What it tells you:** how much you can trust each comparison in a network: high, moderate, low or very low.

| If | It means | So you |
|---|---|---|
| High | The truth is very probably close to this | Can build on it |
| Moderate | Probably close to the truth | Can use it, with some care |
| Low | The truth may be quite different | Say “may” |
| Very low | We hardly know anything | Don’t decide with this alone |

- **The six questions:** bias in the studies, missing results, does it fit your question, how wide is the interval, do studies agree, do direct and indirect agree.
- **What helps you:** a free web tool with the same name. It also looks at how much each study gives to each comparison.

<a id="lesson-7-4"></a>

### In medicine

Your ranking says drug C is the best. CINeMA says: very low trust for C against all others, because of one small, weak trial. Drug A is second, with high trust. What do you tell the doctors? “A is our best-supported choice. C looks interesting, but we need more trials.”

<a id="lesson-7-5"></a>

### Check yourself

**Do you give one grade for the whole network?**
- [ ] Yes — Some pairs are solid, others aren’t.
- [x] No, one for each comparison — Right.

**First place, but very low trust. What do you say?**
- [x] Interesting, but we don’t know enough — Yes.
- [ ] Give it to everybody — Please don’t.

[↑ Back to the index](#index)

[← Callisto](13-callisto.md) · [All planets](README.md) · [Io →](15-io.md)
`;export{e as default};
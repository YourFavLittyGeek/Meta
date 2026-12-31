var e=`# Neptune: When studies disagree

*The fastest winds of all the planets. Studies can pull in different directions, too.*

[← Jupiter](09-jupiter.md) · [All planets](README.md) · [Uranus →](11-uranus.md)

<a id="index"></a>

**Index: 10 lessons**

1. **[What heterogeneity is](#lesson-1)**
   [Example 1: Do the friends agree?](#lesson-1-1) · [Example 2: The same trip, other weather](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[Cochran’s Q](#lesson-2)**
   [Example 1: Is it more than luck?](#lesson-2-1) · [Example 2: The hotel fight](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[I²](#lesson-3)**
   [Example 1: How much is real, how much is luck?](#lesson-3-1) · [Example 2: A trap](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[Tau²](#lesson-4)**
   [Example 1: How far apart, in points?](#lesson-4-1) · [Example 2: Is the island warm everywhere?](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[Prediction interval](#lesson-5)**
   [Example 1: The next pizzeria](#lesson-5-1) · [Example 2: Sun on the next holiday](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[Subgroups](#lesson-6)**
   [Example 1: Pizza or fish?](#lesson-6-1) · [Example 2: The lucky Tuesday](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)
7. **[Meta-regression, bubble plot](#lesson-7)**
   [Example 1: More cheese, more stars?](#lesson-7-1) · [Example 2: A strange conclusion](#lesson-7-2) · [In short](#lesson-7-3) · [In medicine](#lesson-7-4) · [Check yourself](#lesson-7-5)
8. **[Leave-one-out and influence](#lesson-8)**
   [Example 1: The loud friend](#lesson-8-1) · [Example 2: A quiet team](#lesson-8-2) · [In short](#lesson-8-3) · [In medicine](#lesson-8-4) · [Check yourself](#lesson-8-5)
9. **[Baujat, L’Abbé, radial, GOSH](#lesson-9)**
   [Example 1: Who makes the trouble?](#lesson-9-1) · [Example 2: Both groups at once](#lesson-9-2) · [In short](#lesson-9-3) · [In medicine](#lesson-9-4) · [Check yourself](#lesson-9-5)
10. **[Sensitivity analysis](#lesson-10)**
   [Example 1: Would you still go?](#lesson-10-1) · [Example 2: The shaky hotel](#lesson-10-2) · [In short](#lesson-10-3) · [In medicine](#lesson-10-4) · [Check yourself](#lesson-10-5)

---

<a id="lesson-1"></a>

## 1. What heterogeneity is

<a id="lesson-1-1"></a>

### Example 1: Do the friends agree?

<!--board forest {"rows":[["Ben",7,6,8],["Lea",7.3,6.4,8.2],["Tom",6.8,5.7,7.9],["Mia",7.1,6.2,8]],"min":1,"max":11,"ticks":[2,4,6,8,10],"left":"","right":"tastier","show":["diamond"],"model":"random","d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Ben | 7 | 6 | 8 |
> | Lea | 7.3 | 6.4 | 8.2 |
> | Tom | 6.8 | 5.7 | 7.9 |
> | Mia | 7.1 | 6.2 | 8 |
>
> Right: tastier.

Four friends give points to Tony’s pizza. All say about **7**. You believe them, right? <!--studies-->

<!--board forest {"rows":[["Ben",10,9,11],["Lea",3,2,4],["Tom",9,8,10],["Mia",4,3,5]],"min":1,"max":11,"ticks":[2,4,6,8,10],"left":"","right":"tastier","show":["diamond"],"model":"random","d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Ben | 10 | 9 | 11 |
> | Lea | 3 | 2 | 4 |
> | Tom | 9 | 8 | 10 |
> | Mia | 4 | 3 | 5 |
>
> Right: tastier.

Now four other friends: 10, 3, 9, 4. The average is 6.5, nearly the same. But something’s wrong here! **Two love it, two hate it.** <!--r0 r2 r1 r3-->

You ask, and find out: Ben and Tom had the pizza, Lea and Mia had the fish. That’s the reason!

When results differ more than luck can explain, it’s called heterogeneity (being different). The Greek word “hetero” means other.

<a id="lesson-1-2"></a>

### Example 2: The same trip, other weather

<!--board sort {"bins":["Just luck","A real reason"],"items":[["Two hotels on the same beach: 7.1 and 7.3 points",0],["The island in summer: 9. The island in winter: 3",1],["For families: 9. For couples who want quiet: 4",1],["Monday 8.0 and Tuesday 8.1",0]]}-->

> **On the board**
>
> - **Just luck:** Two hotels on the same beach: 7.1 and 7.3 points; Monday 8.0 and Tuesday 8.1
> - **A real reason:** The island in summer: 9. The island in winter: 3; For families: 9. For couples who want quiet: 4

👉 Is it luck, or is there a reason behind it? **Sort them.**

You can always look for reasons in four places: the people, what was done, how it was measured, and how well the study was made.

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** heterogeneity means the studies differ more than luck alone can explain.

| If | It means | So you |
|---|---|---|
| The lines in the forest plot overlap well | They tell the same story | The diamond is a fair summary |
| Some lines don’t touch each other | They tell different stories | Look for the reason |
| You find the reason | It may be the most useful result | Report the groups apart |
| You don’t find it | Something is unknown | Say so, and trust the average less |

- **It isn’t bad luck.** It’s a hint that something interesting is hidden.

<a id="lesson-1-4"></a>

### In medicine

<!--board forest {"rows":[["Trial 1, high dose",0.5,0.38,0.66],["Trial 2, high dose",0.55,0.42,0.72],["Trial 3, low dose",0.98,0.82,1.17],["Trial 4, low dose",1.02,0.85,1.22]],"log":true,"min":0.3,"max":1.6,"ticks":[0.5,0.75,1,1.5],"left":"drug better","right":"placebo better","show":["diamond"],"model":"random"}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Trial 1, high dose | 0.5 | 0.38 | 0.66 |
> | Trial 2, high dose | 0.55 | 0.42 | 0.72 |
> | Trial 3, low dose | 0.98 | 0.82 | 1.17 |
> | Trial 4, low dose | 1.02 | 0.85 | 1.22 |
>
> Left: drug better. Right: placebo better.

**The diamond** sits in the middle, at 0.73. But no trial in this picture found anything like that! <!--diamond-->

**With the high dose** it helps a lot. **With the low dose** you see no clear effect. That’s what your patient needs to know. <!--r0 r1 r2 r3-->

<a id="lesson-1-5"></a>

### Check yourself

**Two studies: 20% better and 21% better. Is that heterogeneity?**
- [x] Not really, such a small difference fits with luck — Right.
- [ ] Yes, the numbers differ — Numbers always differ a bit.

**You see a lot of heterogeneity. What’s your first step?**
- [ ] Throw out the strange study — Not so fast!
- [x] Look for the reason — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. Cochran’s Q

<a id="lesson-2-1"></a>

### Example 1: Is it more than luck?

<!--board forest {"rows":[["Ben",7,6,8],["Lea",7.4,6.4,8.4],["Tom",6.7,5.7,7.7],["Mia",7.2,6.2,8.2]],"min":1,"max":11,"ticks":[2,4,6,8,10],"left":"","right":"tastier","show":["diamond","q"],"model":"random","d":1,"tap":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Ben | 7 | 6 | 8 |
> | Lea | 7.4 | 6.4 | 8.4 |
> | Tom | 6.7 | 5.7 | 7.7 |
> | Mia | 7.2 | 6.2 | 8.2 |
>
> Right: tastier.

Four friends again. They say 7, 7.4, 6.7 and 7.2. A bit different, but that’s normal.

Cochran’s Q measures it: how far is **each friend** from **the average**, all together? <!--studies diamond-->

Then it compares that with what luck would do. Four friends, so you expect a Q of about 3 (always one less than the number of studies). <!--q-->

Here **Q is small** and p is big. So: no sign that they really disagree. <!--q-->

<a id="lesson-2-2"></a>

### Example 2: The hotel fight

<!--board forest {"rows":[["Guest 1",9,8,10],["Guest 2",4,3,5],["Guest 3",8.5,7.5,9.5],["Guest 4",5,4,6],["Guest 5",7,6,8]],"min":1,"max":11,"ticks":[2,4,6,8,10],"left":"","right":"better","show":["diamond","q"],"model":"random","d":1,"tap":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Guest 1 | 9 | 8 | 10 |
> | Guest 2 | 4 | 3 | 5 |
> | Guest 3 | 8.5 | 7.5 | 9.5 |
> | Guest 4 | 5 | 4 | 6 |
> | Guest 5 | 7 | 6 | 8 |
>
> Right: better.

Five guests, five very different scores. You’d expect Q to be about 4. **Look what it is!** <!--q-->

So p is tiny: if they all agreed, luck would hardly ever do this. That speaks strongly against “they all agree”.

👉 **Take out guest 2 and guest 4.** What happens to Q?

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** Q asks one question. Are the studies more different than luck would make them?

| If | It means | So you |
|---|---|---|
| p below 0.10 | More than luck | There’s heterogeneity, look for the reason |
| p above 0.10, many studies | No sign of it | Fine, but still look at the plot |
| p above 0.10, only a few studies | Q is too weak to see it | Don’t say “they’re the same” |
| Very many big studies | Q finds even tiny differences | Look at how big they are (tau²) |

- **What you give it:** the effect and the interval of each study. Nothing else.
- **Why 0.10 and not 0.05?** Because with few studies, Q misses a lot. So people are less strict.
- **The name:** Cochran was a scientist. He isn’t the Cochrane from Mercury!

<a id="lesson-2-4"></a>

### In medicine

A paper with 4 trials writes: “Q = 4.1, p = 0.25, so there’s no heterogeneity.” Careful! With only 4 trials, Q often doesn’t notice it. A better sentence is: “We found no clear sign of heterogeneity, but with 4 trials we can’t exclude it.”

<a id="lesson-2-5"></a>

### Check yourself

**10 studies, Q = 9. What do you think?**
- [x] That’s about what luck does — Right, you expect 9.
- [ ] Very different studies — Then Q would be much bigger than 9.

**3 studies, p = 0.30 for Q. What do you say?**
- [ ] They’re surely the same — Three are too few to know.
- [x] No clear sign, but Q can miss it — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. I²

<a id="lesson-3-1"></a>

### Example 1: How much is real, how much is luck?

<!--board forest {"rows":[["Ben",7,6,8],["Lea",8.6,7.6,9.6],["Tom",6,5,7],["Mia",7.6,6.6,8.6]],"min":1,"max":11,"ticks":[2,4,6,8,10],"left":"","right":"tastier","show":["diamond","i2"],"model":"random","d":1,"tap":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Ben | 7 | 6 | 8 |
> | Lea | 8.6 | 7.6 | 9.6 |
> | Tom | 6 | 5 | 7 |
> | Mia | 7.6 | 6.6 | 8.6 |
>
> Right: tastier.

The scores of your friends jump around. A part of this is just luck, because everybody has good and bad days. The rest is a real difference in taste.

**I²** estimates how big the part is that luck doesn’t explain. Here, most of the jumping isn’t luck. <!--i2-->

👉 **Take out Tom**, then Lea. Watch I² go down.

At 0%, luck explains it all. At 100%, luck explains nearly nothing.

<a id="lesson-3-2"></a>

### Example 2: A trap

<!--board forest {"rows":[["Website 1, 10,000 votes",8,7.96,8.04],["Website 2, 12,000 votes",8.1,8.06,8.14],["Website 3, 9,000 votes",8.2,8.16,8.24]],"min":7,"max":9,"ticks":[7,7.5,8,8.5,9],"left":"","right":"better","show":["diamond","i2"],"model":"random","d":2}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Website 1, 10,000 votes | 8 | 7.96 | 8.04 |
> | Website 2, 12,000 votes | 8.1 | 8.06 | 8.14 |
> | Website 3, 9,000 votes | 8.2 | 8.16 | 8.24 |
>
> Right: better.

A hotel gets 8.0, 8.1 and 8.2 on three websites. That’s the same for you, right?

But look at **I²**: more than 90%! How can that be? <!--i2-->

These websites have thousands of votes, so **the lines** are super short, and luck is nearly gone. What’s left is “real”, but it’s tiny. <!--ci-->

So I² tells you **which part** is real, not **how big** the difference is.

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** of all the differences you see between the studies, about which part is more than luck. It’s an estimate.

| If | It means | So you |
|---|---|---|
| 0% to 40% | Mostly luck | May not be important, but look at the plot |
| 30% to 60% | Some of it is more than luck | Look for a reason |
| 50% to 90% | Much of it is more than luck | Don’t lean on the average alone |
| 75% to 100% | Most of it is more than luck | Ask how big the differences are (tau²), and if the studies belong together |

- **Yes, the limits overlap.** That’s on purpose: they’re a rough guide, not a law.
- **The name:** the I stands for inconsistency (not saying the same). You say “I squared”.
- **What you give it:** the same as before. The program gives you I² for free.
- **Where it comes from:** Q, from the last lesson. Q minus what you’d expect, divided by Q. If Q is 12 and you expect 3, that’s 9 of 12, so 75%.
- **Use it with care:** it goes up when studies are big, and with few studies it’s only a rough guess. So also look at tau² and the prediction interval.

<a id="lesson-3-4"></a>

### In medicine

<!--board scale {"note":"The limits are rough, and other books use other ones. The same I² can be harmless or serious: it depends on how big the differences are.","name":"I²","unit":"%","min":0,"max":100,"step":1,"v":68,"d":0,"zones":[[30,"mostly luck","But look at the plot, too. With few studies, this is a rough guess."],[60,"some of it is more than luck","Look for a reason: people, dose, time?"],[80,"much of it is more than luck","The average alone isn’t enough. Show the prediction interval."],[100,"most of it is more than luck","Ask how big the differences are, and if the studies belong together."]]}-->

> **On the board**
>
> | I² |  | What it means |
> | --- | --- | --- |
> | 0 to 30% | mostly luck | But look at the plot, too. With few studies, this is a rough guess. |
> | 30 to 60% | some of it is more than luck | Look for a reason: people, dose, time? |
> | 60 to 80% | much of it is more than luck | The average alone isn’t enough. Show the prediction interval. |
> | 80 to 100% | most of it is more than luck | Ask how big the differences are, and if the studies belong together. |
>
> The limits are rough, and other books use other ones. The same I² can be harmless or serious: it depends on how big the differences are.

You read: “I² = 68%.”

👉 **Move it** and read what you’d think at each value.

And your next question is always the same: do they differ in **how much** it helps, or in **whether** it helps? If all studies are on the good side, 68% is much less scary.

<a id="lesson-3-5"></a>

### Check yourself

**I² = 85%. What does it mean?**
- [x] About 85% of the differences you see are more than luck — Right. But it doesn’t say how big they are.
- [ ] The drug works in 85% — It has nothing to do with that.
- [ ] 85% of the studies are bad — No, it’s about how they differ.

**I² is 90%, but all studies say between 8.0 and 8.2. Is it a problem?**
- [ ] Yes, 90% is terrible — Look at how small the difference is.
- [x] Not really, the difference is tiny — Yes!

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. Tau²

<a id="lesson-4-1"></a>

### Example 1: How far apart, in points?

<!--board dots {"rows":[{"name":"Town A","v":[6.8,6.9,7,7.1,7.2]},{"name":"Town B","v":[4,5.5,7,8.5,10]}],"min":3,"max":11,"unit":"","show":["mean","sd"],"d":1}-->

> **On the board**
>
> - **Town A:** 6.8, 6.9, 7, 7.1, 7.2
> - **Town B:** 4, 5.5, 7, 8.5, 10

Imagine you know the true score of every pizzeria in two towns. **In town A**, all are close to 7. **In town B**, they go from 4 to 10. <!--g0 g1-->

I² gave you a percentage. But you want to know: how far apart are they **in points**?

That’s **tau**: the usual distance between the true effects. It’s an SD, but of studies, not of people. Tau² is just tau times itself. <!--sd-->

<a id="lesson-4-2"></a>

### Example 2: Is the island warm everywhere?

“The islands have 25 °C on average, tau is 1.” So most islands are between about 23 and 27. Take a T-shirt.

“25 °C on average, tau is 6.” So they go from about 13 to 37. Now you’d better ask **which** island!

See? Tau speaks your language: degrees, minutes, points.

<a id="lesson-4-3"></a>

### In short

- **What it tells you:** how far apart the true effects are, in the unit of your result.

| If | It means | So you |
|---|---|---|
| Tau = 0 | No sign of real differences | Fixed and random give the same |
| Tau small compared with the effect | It works a bit more here, a bit less there | The average is useful |
| Tau as big as the effect | In some places it may not work at all | Look at the prediction interval |
| Only a few studies | Tau is a rough guess | Look at its interval, too |

- **The name:** tau is a Greek letter. You say it like “tow” in “town”.
- **Careful with ratios:** for RR, OR or HR, tau is on the log scale. So don’t read it directly, use the prediction interval.

<a id="lesson-4-4"></a>

### In medicine

Blood pressure falls by 8 mmHg on average, tau is 2. So in most places, it falls by about 4 to 12. It works everywhere, more or less.

If tau was 6, it would be −4 to 20. In some places, the drug would do nothing, or even harm. Same average, another decision!

<a id="lesson-4-5"></a>

### Check yourself

**What’s the difference between tau and I²?**
- [x] Tau says how far apart in real units, I² which part isn’t luck — Right.
- [ ] They’re the same — They answer different questions.

**The effect is 5 points, and tau is 0.3. What do you think?**
- [x] It works about the same everywhere — Yes.
- [ ] It’s very different from place to place — 0.3 is small next to 5.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. Prediction interval

<a id="lesson-5-1"></a>

### Example 1: The next pizzeria

<!--board forest {"rows":[["Naples",9,8.2,9.8],["Rome",7.5,6.8,8.2],["Berlin",5.5,4.7,6.3],["Paris",6.5,5.8,7.2],["Vienna",8,7.2,8.8],["Madrid",6,5.2,6.8]],"min":2,"max":12,"ticks":[2,4,6,8,10,12],"left":"","right":"tastier","show":["diamond","pi"],"model":"random","d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Naples | 9 | 8.2 | 9.8 |
> | Rome | 7.5 | 6.8 | 8.2 |
> | Berlin | 5.5 | 4.7 | 6.3 |
> | Paris | 6.5 | 5.8 | 7.2 |
> | Vienna | 8 | 7.2 | 8.8 |
> | Madrid | 6 | 5.2 | 6.8 |
>
> Right: tastier.

Six towns, six scores. **The diamond** says: on average about 7, and we’re quite sure of that average. <!--diamond-->

Now you travel to a new town, Lisbon. What will the pizza be like there? About 7, surely?

No! Towns are very different. It could be anything from about 4 to 11. That’s **the thin line** under the diamond: the prediction interval. <!--pi-->

So **the diamond** tells you about the average. **The thin line** tells you about the next place. <!--diamond pi-->

<a id="lesson-5-2"></a>

### Example 2: Sun on the next holiday

<!--board forest {"rows":[["2020",8.2,7.7,8.7],["2021",7.9,7.4,8.4],["2022",8.1,7.6,8.6],["2023",8.3,7.8,8.8],["2024",8,7.5,8.5]],"min":5,"max":11,"ticks":[5,6,7,8,9,10,11],"left":"","right":"hours of sun","show":["diamond","pi"],"model":"random","d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | 2020 | 8.2 | 7.7 | 8.7 |
> | 2021 | 7.9 | 7.4 | 8.4 |
> | 2022 | 8.1 | 7.6 | 8.6 |
> | 2023 | 8.3 | 7.8 | 8.8 |
> | 2024 | 8 | 7.5 | 8.5 |
>
> Right: hours of sun.

Hours of sun on your island, five years. All about the same. Now **the thin line** is hardly wider than **the diamond**. <!--pi diamond-->

So you can book for next year and relax.

<a id="lesson-5-3"></a>

### In short

- **What it tells you:** where the true effect of the next, similar study will probably be.

| If | It means | So you |
|---|---|---|
| Narrow, all on the good side | It will probably work in a new place, too | Can be confident |
| Diamond clear, but this line crosses “no difference” | Works on average, maybe not where you are | Look for what makes the difference |
| Very wide | Studies are very different | Don’t promise anything |
| Fewer than about 5 studies | Hard to calculate well | Read it with great care |

- **What it expects:** that the true effects form a bell, and that the next place is similar to these.
- **Careful:** programs work out this line in slightly different ways. With few studies, two programs can give you different lines. So write down which program and method you used.
- **What you give it:** nothing new. Your program can draw it when you use random effects.
- **Why I like it:** a doctor doesn’t treat the average hospital. They treat in **their** hospital, the next one.

<a id="lesson-5-4"></a>

### In medicine

<!--board forest {"rows":[["Trial 1",0.55,0.42,0.72],["Trial 2",0.95,0.76,1.19],["Trial 3",0.62,0.5,0.77],["Trial 4",1.05,0.82,1.34],["Trial 5",0.7,0.55,0.89],["Trial 6",0.58,0.44,0.77]],"log":true,"min":0.25,"max":2.2,"ticks":[0.25,0.5,1,2],"left":"drug better","right":"placebo better","show":["diamond","pi","i2"],"model":"random"}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Trial 1 | 0.55 | 0.42 | 0.72 |
> | Trial 2 | 0.95 | 0.76 | 1.19 |
> | Trial 3 | 0.62 | 0.5 | 0.77 |
> | Trial 4 | 1.05 | 0.82 | 1.34 |
> | Trial 5 | 0.7 | 0.55 | 0.89 |
> | Trial 6 | 0.58 | 0.44 | 0.77 |
>
> Left: drug better. Right: placebo better.

**The diamond** is clearly on the left: the drug helps on average. <!--diamond-->

But **the thin line** goes past 1. So in the next hospital, it could also do nothing. Many papers show you only the diamond. Now you know what to ask for. <!--pi null-->

<a id="lesson-5-5"></a>

### Check yourself

**RR 0.75 (0.63 to 0.90), prediction interval 0.45 to 1.25. What do you say?**
- [ ] It works everywhere — The prediction interval goes past 1.
- [x] It works on average, but maybe not everywhere — Right.

**Which one tells you about the next hospital?**
- [ ] The confidence interval — That’s about the average.
- [x] The prediction interval — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. Subgroups

<a id="lesson-6-1"></a>

### Example 1: Pizza or fish?

<!--board forest {"rows":[["Pizza: Ben",9,8,10],["Pizza: Tom",9.4,8.4,10.4],["Fish: Lea",3.6,2.6,4.6],["Fish: Mia",4,3,5]],"min":1,"max":11,"ticks":[2,4,6,8,10],"left":"","right":"tastier","show":["diamond","i2"],"model":"random","d":1,"tap":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Pizza: Ben | 9 | 8 | 10 |
> | Pizza: Tom | 9.4 | 8.4 | 10.4 |
> | Fish: Lea | 3.6 | 2.6 | 4.6 |
> | Fish: Mia | 4 | 3 | 5 |
>
> Right: tastier.

Remember the friends who didn’t agree? Let’s make two groups. **Who had pizza**, and **who had fish**? <!--r0 r1 r2 r3-->

👉 **Take out both fish eaters.** What happens to the diamond and to I²?

Inside each group, they agree. So the dish was the reason! That’s a subgroup analysis: you look at parts of your studies.

<a id="lesson-6-2"></a>

### Example 2: The lucky Tuesday

<!--board cards {"cards":[["Beach or city hotel?","Decided before the trip, with a good reason","good"],["Guests born in spring?","Found after looking at 25 groups","bad"],["Rooms with odd numbers?","Why should that matter?","bad"]]}-->

> **On the board**
>
> - **Beach or city hotel?:** Decided before the trip, with a good reason
> - **Guests born in spring?:** Found after looking at 25 groups
> - **Rooms with odd numbers?:** Why should that matter?

You compare hotels in all kinds of groups. If you look long enough, some group always looks special, just by luck.

👉 **Tap the cards.** Which one would you believe?

<a id="lesson-6-3"></a>

### In short

- **What it tells you:** if the effect is really different between groups of studies.

| If | It means | So you |
|---|---|---|
| The test between the groups has p below 0.05 | “The groups are the same” doesn’t fit well with the data | Ask if it makes sense |
| One group is significant, the other isn’t | That’s NOT proof of a difference | Look at the test between the groups |
| Planned before, few groups, a good reason | You can take it seriously | Report it |
| Found later, one of many | Could be luck | Call it an idea, not a result |

- **The most common mistake** is in the second row. Even good papers make it.
- **What you give it:** a label for each study, like “high dose” or “low dose”.

<a id="lesson-6-4"></a>

### In medicine

<!--board forest {"rows":[["Women",0.78,0.62,0.98],["Men",0.8,0.6,1.07]],"log":true,"min":0.4,"max":1.6,"ticks":[0.5,0.75,1,1.5],"left":"drug better","right":"placebo better","show":[]}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Women | 0.78 | 0.62 | 0.98 |
> | Men | 0.8 | 0.6 | 1.07 |
>
> Left: drug better. Right: placebo better.

A paper writes: “The drug works in **women**, but not in **men**.” The women’s line doesn’t touch 1, the men’s line does. <!--r0 r1-->

But look: 0.78 and 0.80! That’s **nearly the same effect**. There’s just less information about the men. The test between the two groups gives p = 0.89. So there’s no sign that men and women differ. <!--squares-->

<a id="lesson-6-5"></a>

### Check yourself

**Young: RR 0.7, p = 0.03. Old: RR 0.72, p = 0.08. Does it work only in the young?**
- [ ] Yes, only there it’s significant — Look at the two effects again.
- [x] No, the effects are nearly the same — Right.

**When can you believe a subgroup most?**
- [x] When it was planned and makes sense — Yes.
- [ ] When it surprises everybody — That’s when you should doubt it.

[↑ Back to the index](#index)

---

<a id="lesson-7"></a>

## 7. Meta-regression, bubble plot

<a id="lesson-7-1"></a>

### Example 1: More cheese, more stars?

<!--board plot {"x":[50,250],"y":[2,5],"note":"A simple line: big bubbles count more. A real meta-regression also counts the differences that are left between studies.","xn":"grams of cheese","yn":"stars","pts":[[60,2.6,6],[90,3,12],[120,3.3,8],[150,3.7,14],[180,3.9,7],[210,4.4,11],[240,4.5,5]],"fit":true,"weighted":true,"r":"slope","drag":true,"d":1}-->

> **On the board**
>
> A picture. Across: grams of cheese. Up: stars.
>
> - **Dots:** (60, 2.6), (90, 3), (120, 3.3), (150, 3.7), (180, 3.9), (210, 4.4), (240, 4.5)
>
> A simple line: big bubbles count more. A real meta-regression also counts the differences that are left between studies.

Seven pizzerias. How much cheese do they use, and how many stars do they get?

**Every bubble** is a pizzeria. A big bubble has more votes, so it counts more. <!--pts-->

**The line** goes up: more cheese, more stars. That’s a meta-regression: a regression line, but the dots are studies. <!--fit-->

👉 **Drag a big bubble**, and then a small one. Which one pulls the line more?

<a id="lesson-7-2"></a>

### Example 2: A strange conclusion

<!--board plot {"x":[20,60],"y":[2,5],"xn":"average age of the guests","yn":"stars","pts":[[25,2.8,8],[32,3.2,10],[40,3.6,9],[48,4,12],[55,4.4,8]],"fit":true,"weighted":true,"r":"slope","d":1}-->

> **On the board**
>
> A picture. Across: average age of the guests. Up: stars.
>
> - **Dots:** (25, 2.8), (32, 3.2), (40, 3.6), (48, 4), (55, 4.4)

Hotels with older guests get more stars. So older people give more stars?

Maybe not! Perhaps hotels with older guests are just quieter, and **everybody** there gives more stars, also the young ones. <!--fit-->

You only know the average age of each hotel. You don’t know who gave which stars. Mixing this up is called ecological bias (thinking what’s true for groups is true for each person).

<a id="lesson-7-3"></a>

### In short

- **What it tells you:** if the effect changes with something you can measure, like dose, age or year.

| If | It means | So you |
|---|---|---|
| The line goes up or down, and p is small | The effect changes with it | It may explain the heterogeneity |
| The line is flat | No sign of a link | Look for another reason |
| Fewer than about 10 studies | Usually too few (a rough rule) | Better don’t do it |
| It’s about an average, like mean age | It’s about studies, not people | Don’t say “older patients gain more” |

- **What you give it:** one number for each study, like the dose.
- **The picture:** it’s called a bubble plot, because the dots look like bubbles.

<a id="lesson-7-4"></a>

### In medicine

<!--board plot {"x":[0,100],"y":[-12,2],"xn":"dose in mg","yn":"change in blood pressure","pts":[[10,-1.5,8],[20,-2.8,10],[25,-3.6,6],[40,-5,14],[50,-6.4,9],[60,-6.9,11],[75,-8.7,7],[80,-9,12],[90,-10.2,6],[100,-10.8,8]],"fit":true,"weighted":true,"r":"slope","h":0,"d":1}-->

> **On the board**
>
> A picture. Across: dose in mg. Up: change in blood pressure.
>
> - **Dots:** (10, -1.5), (20, -2.8), (25, -3.6), (40, -5), (50, -6.4), (60, -6.9), (75, -8.7), (80, -9), (90, -10.2), (100, -10.8)

Ten trials, ten doses. **The line** falls: 10 mg more gives about 1 mmHg less. That’s useful. <!--fit r-->

But nobody tossed a coin about **which trial** got which dose. So it’s a good hint, not a proof.

<a id="lesson-7-5"></a>

### Check yourself

**You have 5 studies and want to test 4 reasons. Good idea?**
- [ ] Yes, more is better — With 5 studies, you’ll find anything.
- [x] No, far too few studies — Right.

**“Trials with older patients show bigger effects.” Do older people gain more?**
- [x] We can’t know from this — Yes, you only see averages.
- [ ] Yes — That’s the trap.

[↑ Back to the index](#index)

---

<a id="lesson-8"></a>

## 8. Leave-one-out and influence

<a id="lesson-8-1"></a>

### Example 1: The loud friend

<!--board forest {"rows":[["Ben",2,1.2,2.8],["Lea",0.6,-0.6,1.8],["Tom",0.5,-0.7,1.7],["Mia",0.7,-0.5,1.9]],"min":-3,"max":5,"ticks":[-2,0,2,4],"left":"stay home","right":"go there","show":["diamond"],"model":"random","d":1,"tap":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Ben | 2 | 1.2 | 2.8 |
> | Lea | 0.6 | -0.6 | 1.8 |
> | Tom | 0.5 | -0.7 | 1.7 |
> | Mia | 0.7 | -0.5 | 1.9 |
>
> Left: stay home. Right: go there.

Four friends about a new pizzeria. Together they say: go there!

👉 **Take out one after the other**, and put them back. Whose voice changes everything?

It’s **Ben**. Without him, the others say: hm, nothing special. So your whole decision hangs on one person. <!--r0 diamond-->

You just did a leave-one-out analysis: always leave one out and look again.

<a id="lesson-8-2"></a>

### Example 2: A quiet team

<!--board forest {"rows":[["Guest 1",1.4,0.6,2.2],["Guest 2",1.2,0.3,2.1],["Guest 3",1.6,0.7,2.5],["Guest 4",1.3,0.5,2.1],["Guest 5",1.1,0.1,2.1]],"min":-3,"max":5,"ticks":[-2,0,2,4],"left":"worse","right":"better","show":["diamond"],"model":"random","d":1,"tap":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Guest 1 | 1.4 | 0.6 | 2.2 |
> | Guest 2 | 1.2 | 0.3 | 2.1 |
> | Guest 3 | 1.6 | 0.7 | 2.5 |
> | Guest 4 | 1.3 | 0.5 | 2.1 |
> | Guest 5 | 1.1 | 0.1 | 2.1 |
>
> Left: worse. Right: better.

Now five guests about a hotel.

👉 **Take out whoever you like.** Can you make the diamond touch 0?

No chance. That’s a stable result. It feels good, doesn’t it?

<a id="lesson-8-3"></a>

### In short

- **What it tells you:** if your result hangs on one single study.

| If | It means | So you |
|---|---|---|
| The diamond hardly moves | The result is stable | Say it, that’s a strong point |
| Without one study, it’s not clear any more | It hangs on this one | Look at this study closely, and tell the reader |
| Without one study, I² drops to nearly 0 | This one is different | Find out what’s special about it |

- **Don’t throw it out** just because it’s different. First look for a reason: another dose? a mistake? weak methods?
- **Influence plots** show the same for many measures at once. High peaks are the ones to look at.

<a id="lesson-8-4"></a>

### In medicine

<!--board forest {"rows":[["Trial 1",0.9,0.7,1.16],["Trial 2",0.95,0.74,1.22],["Trial 3",0.25,0.15,0.42],["Trial 4",0.88,0.7,1.11],["Trial 5",0.92,0.68,1.24]],"log":true,"min":0.1,"max":2,"ticks":[0.1,0.25,0.5,1,2],"left":"drug better","right":"placebo better","show":["diamond","i2"],"model":"random","tap":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Trial 1 | 0.9 | 0.7 | 1.16 |
> | Trial 2 | 0.95 | 0.74 | 1.22 |
> | Trial 3 | 0.25 | 0.15 | 0.42 |
> | Trial 4 | 0.88 | 0.7 | 1.11 |
> | Trial 5 | 0.92 | 0.68 | 1.24 |
>
> Left: drug better. Right: placebo better.

👉 One of these five is very different. **Take it out**, and look at I² and the diamond.

Without **trial 3**, all the others agree, and the effect is small. You read trial 3 again and see: it was done with much sicker patients. Now you have a story to tell! <!--r2-->

<a id="lesson-8-5"></a>

### Check yourself

**Without one study, the result is no longer clear. What do you do?**
- [ ] Delete it quietly — Never quietly.
- [x] Look at that study and report both results — Right.

**With leave-one-out, nothing changes. Good or bad?**
- [x] Good, it’s stable — Yes.
- [ ] Bad — No, that’s what you hope for.

[↑ Back to the index](#index)

---

<a id="lesson-9"></a>

## 9. Baujat, L’Abbé, radial, GOSH

<a id="lesson-9-1"></a>

### Example 1: Who makes the trouble?

<!--board plot {"x":[0,10],"y":[0,10],"xn":"how much it disagrees","yn":"how much it moves the result","pts":[[1,2,8],[2,1,7],[1.5,3.5,9],[2.5,2,8],[9,8.5,12],[3,1.2,6]],"xt":[],"yt":[]}-->

> **On the board**
>
> A picture. Across: how much it disagrees. Up: how much it moves the result.
>
> - **Dots:** (1, 2), (2, 1), (1.5, 3.5), (2.5, 2), (9, 8.5), (3, 1.2)

This is a Baujat plot of six pizzerias. Two questions in one picture.

To **the right**: this one disagrees with the others. **Higher up**: it moves the average a lot. <!--x y-->

So who makes the trouble? **The one at the top right.** That’s the first one you look at. <!--p4-->

<a id="lesson-9-2"></a>

### Example 2: Both groups at once

<!--board plot {"x":[0,100],"y":[0,100],"xn":"late with the old driver, %","yn":"late with the new driver, %","pts":[[20,10,8],[35,20,10],[50,30,12],[60,35,7],[70,75,9]],"diagonal":true}-->

> **On the board**
>
> A picture. Across: late with the old driver, %. Up: late with the new driver, %.
>
> - **Dots:** (20, 10), (35, 20), (50, 30), (60, 35), (70, 75)

And this one is a L’Abbé plot. Every dot is a town. How many pizzas were late with **the old driver**, and how many with **the new** one? <!--x y-->

**On the dashed line**, both are the same. **Below it**, the new driver is better. Nearly all are below, only **one town** isn’t. <!--diagonal p4-->

<a id="lesson-9-3"></a>

### In short

- **What they tell you:** four pictures to find studies that don’t fit with the others.

| If | It means | So you |
|---|---|---|
| Baujat: a dot at the top right | It disagrees and it’s important | Look at it first |
| L’Abbé: dots on both sides of the line | The effect goes in both directions | Look at how ill the people were |
| Radial (Galbraith): dots outside the band | They don’t fit the average | Check them |
| GOSH: two clouds instead of one | There are probably two kinds of studies | Look for what separates them |

- **When to use them:** when I² is high and you don’t know why. For yes or no outcomes, take L’Abbé.
- **The names:** Baujat, L’Abbé and Galbraith are people. GOSH is short for “graphical display of heterogeneity”: the program pools every possible mix of studies, thousands of them, and draws a dot for each.

<a id="lesson-9-4"></a>

### In medicine

<!--board plot {"x":[0.3,1.3],"y":[0,100],"xn":"pooled RR of each mix","yn":"I², %","pts":[[0.45,20],[0.48,30],[0.5,15],[0.52,35],[0.47,40],[0.55,25],[0.5,45],[0.95,20],[1,30],[0.98,15],[1.03,25],[0.97,40],[1.05,35],[0.92,30]],"xt":[0.5,0.75,1,1.25],"d":2}-->

> **On the board**
>
> A picture. Across: pooled RR of each mix. Up: I², %.
>
> - **Dots:** (0.45, 20), (0.48, 30), (0.5, 15), (0.52, 35), (0.47, 40), (0.55, 25), (0.5, 45), (0.95, 20), (1, 30), (0.98, 15), (1.03, 25), (0.97, 40), (1.05, 35), (0.92, 30)

A GOSH plot from trials of a drug. You see **two clouds**: one around 0.5, one around 1. <!--pts-->

So there isn’t one answer, there are two. It turned out that one group of trials started the drug early, the other late.

<a id="lesson-9-5"></a>

### Check yourself

**In a Baujat plot, one study is far to the right and high up. What does it mean?**
- [x] It disagrees and it moves the result — Right.
- [ ] It’s the best study — The plot doesn’t say anything about quality.

**What does a dot on the diagonal line of a L’Abbé plot mean?**
- [x] The event was equally common in both groups — Yes.
- [ ] The treatment worked very well — Then it would be far from the line.

[↑ Back to the index](#index)

---

<a id="lesson-10"></a>

## 10. Sensitivity analysis

<a id="lesson-10-1"></a>

### Example 1: Would you still go?

<!--board cards {"cards":[["Without your cousin who works there","still 7.9","good"],["Only people who went this year","still 8.1","good"],["With the review nobody can read","still 8.0","good"]]}-->

> **On the board**
>
> - **Without your cousin who works there:** still 7.9
> - **Only people who went this year:** still 8.1
> - **With the review nobody can read:** still 8.0

You think Tony’s is great: 8.0 points. But on the way, you had to decide small things. Does your cousin count? Do old visits count?

👉 **Tap the cards** and see what happens if you decide differently.

The answer stays the same. So your small decisions don’t matter. That’s what a sensitivity analysis shows.

<a id="lesson-10-2"></a>

### Example 2: The shaky hotel

<!--board forest {"rows":[["All reviews",1.2,0.3,2.1],["Without reviews that look fake",0.4,-0.6,1.4],["Only this year",0.5,-0.7,1.7],["Without the best score",0.6,-0.3,1.5]],"min":-3,"max":4,"ticks":[-2,0,2,4],"left":"worse","right":"better","show":[],"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | All reviews | 1.2 | 0.3 | 2.1 |
> | Without reviews that look fake | 0.4 | -0.6 | 1.4 |
> | Only this year | 0.5 | -0.7 | 1.7 |
> | Without the best score | 0.6 | -0.3 | 1.5 |
>
> Left: worse. Right: better.

Here’s another hotel. **With all reviews**, it looks good. But whatever you change, **the good news is gone**. <!--r0 r1 r2 r3-->

So would you book it? I’d keep looking.

<a id="lesson-10-3"></a>

### In short

- **What it tells you:** if your answer stays the same when you make other, also reasonable decisions.

| If | It means | So you |
|---|---|---|
| All versions say the same | The result is robust (it holds) | Say it, readers love it |
| One decision changes everything | The result hangs on this decision | Say which one, and trust it less |
| You try 30 versions and show the best | That’s cheating | Show all that you planned |

- **What to try:** without studies at high risk of bias, without the numbers you had to estimate, another model, another effect measure.
- **Not the same as subgroups:** in a subgroup analysis you ask **who** gains more. Here you ask if **your own decisions** made the result.

<a id="lesson-10-4"></a>

### In medicine

<!--board forest {"rows":[["Main analysis",0.78,0.66,0.92],["Low risk of bias only",0.8,0.65,0.98],["Without estimated SDs",0.77,0.64,0.92],["Fixed effect",0.79,0.7,0.89],["With unpublished trials",0.83,0.7,0.98]],"log":true,"min":0.5,"max":1.3,"ticks":[0.5,0.75,1,1.25],"left":"drug better","right":"placebo better","show":[]}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Main analysis | 0.78 | 0.66 | 0.92 |
> | Low risk of bias only | 0.8 | 0.65 | 0.98 |
> | Without estimated SDs | 0.77 | 0.64 | 0.92 |
> | Fixed effect | 0.79 | 0.7 | 0.89 |
> | With unpublished trials | 0.83 | 0.7 | 0.98 |
>
> Left: drug better. Right: placebo better.

Five versions of the same question. **All five** stay on the left side. You can write: “The conclusion stayed the same in all sensitivity analyses.” The numbers did move a bit, so show them. <!--studies-->

<a id="lesson-10-5"></a>

### Check yourself

**The effect is only there if you include the weak trials. What do you write?**
- [ ] Only the main result — Readers must know this!
- [x] That the result depends on the weak trials — Right.

**What’s the difference from a subgroup analysis?**
- [x] Here I test my own decisions, there I compare kinds of people — Yes.
- [ ] There’s none — They answer different questions.

[↑ Back to the index](#index)

[← Jupiter](09-jupiter.md) · [All planets](README.md) · [Uranus →](11-uranus.md)
`;export{e as default};
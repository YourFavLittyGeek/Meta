var e=`# Jupiter: Putting studies together

*It weighs more than all the other planets together. Big studies carry the most weight.*

[← Pluto](08-pluto.md) · [All planets](README.md) · [Neptune →](10-neptune.md)

<a id="index"></a>

**Index: 10 lessons**

1. **[The weighted average](#lesson-1)**
   [Example 1: Whose stars count more?](#lesson-1-1) · [Example 2: How warm is the island?](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[Inverse variance](#lesson-2)**
   [Example 1: The friend who’s sure](#lesson-2-1) · [Example 2: It isn’t only about how many](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[Fixed or random effects](#lesson-3)**
   [Example 1: One pizza oven or many?](#lesson-3-1) · [Example 2: What’s a normal hotel price?](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[Forest plot: one row](#lesson-4)**
   [Example 1: One pizzeria, one line](#lesson-4-1) · [Example 2: Three hotels, read them yourself](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[Forest plot: the diamond](#lesson-5)**
   [Example 1: All pizzerias together](#lesson-5-1) · [Example 2: A diamond in the middle](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[Mantel-Haenszel and Peto](#lesson-6)**
   [Example 1: Three ways to count votes](#lesson-6-1) · [Example 2: Lost suitcases](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)
7. **[REML and DerSimonian-Laird](#lesson-7)**
   [Example 1: How different are the pizzerias?](#lesson-7-1) · [Example 2: Two ways to guess](#lesson-7-2) · [In short](#lesson-7-3) · [In medicine](#lesson-7-4) · [Check yourself](#lesson-7-5)
8. **[Hartung-Knapp](#lesson-8)**
   [Example 1: Three friends are never sure](#lesson-8-1) · [Example 2: The same result, more honest](#lesson-8-2) · [In short](#lesson-8-3) · [In medicine](#lesson-8-4) · [Check yourself](#lesson-8-5)
9. **[Rare events and zeros](#lesson-9)**
   [Example 1: Nobody choked](#lesson-9-1) · [Example 2: Zero on both sides](#lesson-9-2) · [In short](#lesson-9-3) · [In medicine](#lesson-9-4) · [Check yourself](#lesson-9-5)
10. **[When you cannot pool](#lesson-10)**
   [Example 1: Pizza, soup and a song](#lesson-10-1) · [Example 2: Counting which way they point](#lesson-10-2) · [In short](#lesson-10-3) · [In medicine](#lesson-10-4) · [Check yourself](#lesson-10-5)

---

<a id="lesson-1"></a>

## 1. The weighted average

<a id="lesson-1-1"></a>

### Example 1: Whose stars count more?

<!--board forest {"rows":[["Website A, 5 votes",5.0,3.6,6.4],["Website B, 2,000 votes",4.0,3.93,4.07]],"note":"The line for website A goes past 5 stars. Nobody can give that. Simple maths does this when there are very few votes.","min":3,"max":6.5,"ticks":[3,4,5,6],"left":"","right":"more stars","show":["diamond","weights"],"model":"fixed","d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Website A, 5 votes | 5.0 | 3.6 | 6.4 |
> | Website B, 2,000 votes | 4.0 | 3.93 | 4.07 |
>
> Right: more stars.
>
> The line for website A goes past 5 stars. Nobody can give that. Simple maths does this when there are very few votes.

Tony’s has 5.0 stars on website A and 4.0 on website B. So on average 4.5?

Wait. Website A has **5 votes**: Tony, his mother, and three cousins. Website B has **2,000**. <!--r0 r1-->

It would be silly to count them the same. So B gets much more **weight** (how much a voice counts). <!--squares-->

The fair answer is **the diamond**: nearly 4.0. That’s a weighted average, and it’s the heart of every meta-analysis. <!--diamond-->

<a id="lesson-1-2"></a>

### Example 2: How warm is the island?

<!--board forest {"rows":[["Your aunt, 1 day",31,25,37],["A blog, 10 days",25,23,27],["Weather station, 30 days",24,23,25]],"min":20,"max":38,"ticks":[20,25,30,35],"left":"cooler","right":"warmer","show":["diamond","weights"],"model":"fixed","tap":true,"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Your aunt, 1 day | 31 | 25 | 37 |
> | A blog, 10 days | 25 | 23 | 27 |
> | Weather station, 30 days | 24 | 23 | 25 |
>
> Left: cooler. Right: warmer.

Your aunt was there for one day and says 31 degrees. A blog says 25, a weather station says 24.

**The diamond** stays close to the weather station. Your aunt is allowed to speak, but quietly. <!--diamond r0-->

👉 **Tap the weather station** to take it out. What happens to the diamond?

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** a meta-analysis is an average in which some studies count more than others.

| If | It means | So you |
|---|---|---|
| A study has a big weight | It pulls the result to itself | Look at this one very carefully |
| A study has a small weight | It hardly changes anything | Don’t worry too much |
| One study has nearly all the weight | The average is just this study | Say so |

- **What it isn’t:** adding all patients into one big pot. The comparison stays inside each study.

<a id="lesson-1-4"></a>

### In medicine

<!--board forest {"rows":[["Small trial, 40 people",0.4,0.12,1.33],["Medium trial, 400",0.8,0.55,1.16],["Big trial, 4,000",0.93,0.82,1.05]],"log":true,"min":0.1,"max":2,"ticks":[0.1,0.25,0.5,1,2],"left":"drug better","right":"placebo better","show":["diamond","weights"],"model":"fixed"}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Small trial, 40 people | 0.4 | 0.12 | 1.33 |
> | Medium trial, 400 | 0.8 | 0.55 | 1.16 |
> | Big trial, 4,000 | 0.93 | 0.82 | 1.05 |
>
> Left: drug better. Right: placebo better.

The small trial looks fantastic. But it has very little weight, and **the diamond** listens to **the big one**. <!--diamond r2-->

<a id="lesson-1-5"></a>

### Check yourself

**Two studies: 20 people say 10, 2,000 people say 2. Where’s the average?**
- [ ] Around 6 — That’s if both count the same.
- [x] Close to 2 — Right.

**One study has 90% of the weight. What do you do?**
- [x] Check how good this study is — Yes, everything hangs on it.
- [ ] Nothing — If it’s wrong, your answer is wrong.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. Inverse variance

<a id="lesson-2-1"></a>

### Example 1: The friend who’s sure

<!--board forest {"rows":[["Ben: “10, give or take 8”",10,2,18],["Lea: “20, give or take 2”",20,18,22]],"min":0,"max":26,"ticks":[0,5,10,15,20,25],"left":"","right":"minutes","show":["diamond","weights"],"model":"fixed","d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Ben: “10, give or take 8” | 10 | 2 | 18 |
> | Lea: “20, give or take 2” | 20 | 18 | 22 |
>
> Right: minutes.

How long is the wait at Tony’s? **Ben** says: “10 minutes, but it could be 2 or 18.” **Lea** says: “20, maybe 18 or 22.” <!--ci-->

Who do you listen to more? Lea, because she’s surer. **A short line means more weight.** <!--r1 squares-->

That’s inverse variance. Variance is how unsure somebody is, and inverse means turned around: less unsure, more weight.

<a id="lesson-2-2"></a>

### Example 2: It isn’t only about how many

<!--board sort {"bins":["Short line, more weight","Long line, less weight"],"items":[["2,000 guests gave a score",0],["8 guests gave a score",1],["100 guests, and all said nearly the same",0,"Right! When people agree, you’re surer."],["100 guests, from 0 to 10, all over the place",1]]}-->

> **On the board**
>
> - **Short line, more weight:** 2,000 guests gave a score; 100 guests, and all said nearly the same
> - **Long line, less weight:** 8 guests gave a score; 100 guests, from 0 to 10, all over the place

👉 Who gets more weight? **Sort them.**

So more people help. But it also helps if the people are similar.

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** studies that are more precise (surer of their number) get more weight.

| If | It means | So you |
|---|---|---|
| Short confidence interval | Precise study | It counts a lot |
| Long confidence interval | Unsure study | It counts little |
| A tiny study with a very short interval | That’s strange | Check for a mistake, like SE typed as SD |

- **What you give it:** the effect and its standard error or interval. The program does the rest.
- **When to use it:** it’s the normal way. Special cases come in lesson 6.

<a id="lesson-2-4"></a>

### In medicine

<!--board table {"head":["Trial","People","Mean difference","95% CI"],"rows":[["A","900","−4","−5 to −3"],["B","60","−7","−13 to −1"],["C","50","−9","−9.2 to −8.8"]]}-->

> **On the board**
>
> | Trial | People | Mean difference | 95% CI |
> | --- | --- | --- | --- |
> | A | 900 | −4 | −5 to −3 |
> | B | 60 | −7 | −13 to −1 |
> | C | 50 | −9 | −9.2 to −8.8 |

Look at **trial C**. 50 people, and nearly no doubt at all? Trial A has 900, and is much less sure. <!--r2-->

That can’t be right. Probably somebody typed a standard error as a standard deviation. If you don’t notice, C gets nearly all the weight, and your result is wrong.

<a id="lesson-2-5"></a>

### Check yourself

**Which study gets the most weight?**
- [x] The one with the shortest interval — Right.
- [ ] The one with the biggest effect — The effect doesn’t matter for the weight here.
- [ ] The newest one — No.

**A small trial has by far the biggest weight. What’s your first idea?**
- [ ] A great trial! — Hmm, check first.
- [x] There may be a typing mistake — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. Fixed or random effects

<a id="lesson-3-1"></a>

### Example 1: One pizza oven or many?

<!--board cards {"cards":[["One oven, five thermometers","There’s one true temperature. They differ only by luck."],["Five pizzerias, five ovens","Each one has its own temperature. You want the average of all."]]}-->

> **On the board**
>
> - **One oven, five thermometers:** There’s one true temperature. They differ only by luck.
> - **Five pizzerias, five ovens:** Each one has its own temperature. You want the average of all.

Five numbers for “how hot is a pizza oven”: 380, 395, 400, 410, 440.

👉 **Tap both stories.** The numbers are the same, but the question is different!

In the first story, there’s one truth. That’s the **fixed effect** model. In the second one, every place has its own truth. That’s the **random effects** model. <!--c0 c1-->

Studies are usually like the second story. Other hospitals, other people, other doses. The model imagines all these true values as one big hill, and looks for its middle.

<a id="lesson-3-2"></a>

### Example 2: What’s a normal hotel price?

<!--board forest {"rows":[["City 1",60,55,65],["City 2",95,85,105],["City 3",120,105,135],["City 4",75,62,88],["City 5",100,88,112]],"min":40,"max":140,"ticks":[40,60,80,100,120,140],"left":"","right":"€","show":["diamond","weights"],"model":"fixed","models":true,"d":0}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | City 1 | 60 | 55 | 65 |
> | City 2 | 95 | 85 | 105 |
> | City 3 | 120 | 105 | 135 |
> | City 4 | 75 | 62 | 88 |
> | City 5 | 100 | 88 | 112 |
>
> Right: €.

Hotel prices in five cities. Of course they’re different, it’s not one price.

👉 Now **switch between fixed and random**. Watch the squares and the diamond.

With random, two things happen. **The diamond** gets wider, because now it also counts that cities really differ. And **the weights** become more equal, because each city tells you something about cities. <!--diamond squares-->

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** the model says what you believe about the studies: one truth, or many.

| If | It means | So you |
|---|---|---|
| Studies differ in people, dose or place | Each has its own true effect | Use random effects |
| They’re really the same thing repeated | One true effect | Fixed can be fine |
| Both give the same answer | The studies agree | No problem |
| They give different answers | Small studies pull, or studies disagree | Find out why |

- **When to decide:** in the plan, by thinking about your studies. Not by looking at I² afterwards, and not by picking the nicer result.
- **What it can’t do:** random effects don’t repair apples and fish. If studies don’t belong together, no model helps.
- **Other names:** fixed effect is also called common effect.

<a id="lesson-3-4"></a>

### In medicine

<!--board forest {"rows":[["Trial, Norway",0.62,0.45,0.85],["Trial, Egypt",0.9,0.72,1.12],["Trial, Japan",0.75,0.6,0.94],["Trial, Brazil",1.05,0.8,1.38],["Trial, Canada",0.6,0.42,0.86]],"log":true,"min":0.35,"max":1.8,"ticks":[0.5,0.75,1,1.5],"left":"drug better","right":"placebo better","show":["diamond","weights"],"model":"random","models":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Trial, Norway | 0.62 | 0.45 | 0.85 |
> | Trial, Egypt | 0.9 | 0.72 | 1.12 |
> | Trial, Japan | 0.75 | 0.6 | 0.94 |
> | Trial, Brazil | 1.05 | 0.8 | 1.38 |
> | Trial, Canada | 0.6 | 0.42 | 0.86 |
>
> Left: drug better. Right: placebo better.

Five countries, other doses, other patients. The drug probably doesn’t work exactly the same everywhere. So random effects fits.

The diamond then means: **the average effect over such places**. Not “the” effect for everybody. <!--diamond-->

<a id="lesson-3-5"></a>

### Check yourself

**Ten trials in different countries with different doses. Which model?**
- [ ] Fixed — That would say there’s only one true effect.
- [x] Random effects — Right.

**When do you choose the model?**
- [ ] After I see which one is significant — Oh no!
- [x] In the plan — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. Forest plot: one row

<a id="lesson-4-1"></a>

### Example 1: One pizzeria, one line

<!--board forest {"rows":[["Tony’s",2,0.5,3.5]],"min":-4,"max":6,"ticks":[-4,-2,0,2,4,6],"left":"old oven better","right":"new oven better","show":[],"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Tony’s | 2 | 0.5 | 3.5 |
>
> Left: old oven better. Right: new oven better.

Is the new oven better? Tony asked his guests. Here’s one row of a forest plot. Let’s go through it.

**The square** is the best guess: 2 points better. <!--squares-->

**The line** is the confidence interval: it could be 0.5, or 3.5. <!--ci-->

**The line in the middle** is “no difference”. Tony’s line doesn’t touch it. So the data speak for the new oven. <!--null-->

<a id="lesson-4-2"></a>

### Example 2: Three hotels, read them yourself

<!--board forest {"rows":[["Hotel Sun",1.5,0.8,2.2],["Hotel Sea",1,-1.2,3.2],["Hotel Sand",-1.4,-2.3,-0.5]],"min":-4,"max":5,"ticks":[-4,-2,0,2,4],"left":"worse with music","right":"better with music","show":[],"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Hotel Sun | 1.5 | 0.8 | 2.2 |
> | Hotel Sea | 1 | -1.2 | 3.2 |
> | Hotel Sand | -1.4 | -2.3 | -0.5 |
>
> Left: worse with music. Right: better with music.

Three hotels tried music at breakfast.

Which one is better with music? **Sun**: its whole line is on the right. <!--r0-->

Which one don’t we know? **Sea**: its line goes through the middle. <!--r1 null-->

And **Sand** got worse. Always read **the words** below first, so you know which side is which. <!--r2 left right-->

<a id="lesson-4-3"></a>

### In short

- **What it tells you:** one row is one study. Square: its best guess. Line: how unsure it is. Size of the square: its weight.

| If | It means | So you |
|---|---|---|
| The line doesn’t touch the middle | A clear result in this study | Look which side it’s on |
| The line crosses the middle | This study can’t tell | Don’t say “no effect” |
| A big square | A lot of weight | Check this study well |
| An arrow at the end of a line | It goes on outside the picture | It’s a very unsure study |

- **The name:** all the lines together look a bit like trees in a forest. And you see the forest, not only the trees.
- **Where’s the middle?** At 1 for ratios, at 0 for differences.

<a id="lesson-4-4"></a>

### In medicine

<!--board forest {"rows":[["Trial 1",0.7,0.5,0.98],["Trial 2",0.85,0.6,1.2],["Trial 3",0.5,0.2,1.25]],"log":true,"min":0.15,"max":2,"ticks":[0.25,0.5,1,2],"left":"fewer deaths with the drug","right":"more deaths","show":["weights"]}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Trial 1 | 0.7 | 0.5 | 0.98 |
> | Trial 2 | 0.85 | 0.6 | 1.2 |
> | Trial 3 | 0.5 | 0.2 | 1.25 |
>
> Left: fewer deaths with the drug. Right: more deaths.

**Trial 3** has the best number, 0.5. But its line is very long, and **its square** is tiny. Don’t fall in love with it. <!--r2-->

**Trial 1** is clear, but only just: 0.98 is very close to 1. <!--r0-->

<a id="lesson-4-5"></a>

### Check yourself

**A risk ratio of 0.8 (0.6 to 1.1). Where’s the middle line?**
- [x] At 1, and the interval crosses it — Right.
- [ ] At 0 — That’s for differences.

**What does a big square mean?**
- [ ] A big effect — The place shows the effect, not the size.
- [x] A big weight — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. Forest plot: the diamond

<a id="lesson-5-1"></a>

### Example 1: All pizzerias together

<!--board forest {"rows":[["Tony’s",2,0.5,3.5],["Mario’s",0.8,-0.6,2.2],["Luigi’s",1.6,0.2,3],["Anna’s",0.4,-1.4,2.2]],"min":-4,"max":6,"ticks":[-4,-2,0,2,4,6],"left":"old oven better","right":"new oven better","show":["diamond","weights"],"model":"random","tap":true,"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Tony’s | 2 | 0.5 | 3.5 |
> | Mario’s | 0.8 | -0.6 | 2.2 |
> | Luigi’s | 1.6 | 0.2 | 3 |
> | Anna’s | 0.4 | -1.4 | 2.2 |
>
> Left: old oven better. Right: new oven better.

Four pizzerias tried the new oven. One line each. And below them, **the diamond**. <!--diamond-->

**The middle of the diamond** is the answer of all of them together. **Its left and right corners** are the confidence interval. So a wide diamond means: not very sure. <!--diamond-->

It doesn’t touch **the middle line**. So together, they say the new oven is better, even though two of them couldn’t say it alone. <!--null r1 r3-->

👉 **Tap Tony’s** to take it out. Does the answer still hold?

<a id="lesson-5-2"></a>

### Example 2: A diamond in the middle

<!--board forest {"rows":[["Hotel 1",1.5,0.4,2.6],["Hotel 2",-1.6,-2.8,-0.4],["Hotel 3",1.8,0.6,3],["Hotel 4",-1.4,-2.6,-0.2]],"min":-4,"max":4,"ticks":[-4,-2,0,2,4],"left":"worse","right":"better","show":["diamond","i2"],"model":"random","d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Hotel 1 | 1.5 | 0.4 | 2.6 |
> | Hotel 2 | -1.6 | -2.8 | -0.4 |
> | Hotel 3 | 1.8 | 0.6 | 3 |
> | Hotel 4 | -1.4 | -2.6 | -0.2 |
>
> Left: worse. Right: better.

Music at breakfast, four hotels. **The diamond** is in the middle. So music does nothing?

Look at the rows! In two hotels it’s clearly **better**, in two clearly **worse**. The average hides a fight. <!--r0 r2 r1 r3-->

So never read only the diamond. First the forest, then the diamond.

<a id="lesson-5-3"></a>

### In short

- **What it tells you:** the diamond is the answer of all studies together. Its width shows how sure it is.

| If | It means | So you |
|---|---|---|
| It doesn’t touch the middle line | Together, there’s a clear difference | Ask if it’s big enough to matter |
| It touches the middle line | Not clear, even together | Say so. It isn’t “no effect” |
| The rows point in different directions | The average hides something | Find out why (Neptune!) |
| Only one or two studies | A diamond can look too sure | Be careful |

- **How to read a forest plot, in order:** 1. What’s compared? 2. Which side is good? 3. Do the rows agree? 4. Where’s the diamond? 5. How different are the studies (I², prediction interval)?

<a id="lesson-5-4"></a>

### In medicine

<!--board forest {"rows":[["Trial 1",0.7,0.5,0.98],["Trial 2",0.85,0.6,1.2],["Trial 3",0.5,0.2,1.25],["Trial 4",0.78,0.62,0.98],["Trial 5",0.9,0.7,1.16]],"log":true,"min":0.15,"max":2,"ticks":[0.25,0.5,1,2],"left":"fewer deaths with the drug","right":"more deaths","show":["diamond","weights","i2"],"model":"random","tap":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Trial 1 | 0.7 | 0.5 | 0.98 |
> | Trial 2 | 0.85 | 0.6 | 1.2 |
> | Trial 3 | 0.5 | 0.2 | 1.25 |
> | Trial 4 | 0.78 | 0.62 | 0.98 |
> | Trial 5 | 0.9 | 0.7 | 1.16 |
>
> Left: fewer deaths with the drug. Right: more deaths.

Let’s read it together. Risk ratio for death. **Left** is good for the drug. <!--left-->

**All rows** lean to the left, so they agree. **The diamond** doesn’t touch 1. <!--studies diamond-->

👉 Take out **one trial after the other**. Does the diamond ever touch 1?

<a id="lesson-5-5"></a>

### Check yourself

**The diamond is at 0.80, from 0.70 to 0.92 (risk ratio). What do you say?**
- [x] About 20% less risk, and it’s clear — Right.
- [ ] No difference — 1 isn’t inside.

**What do you look at before the diamond?**
- [x] Whether the rows agree — Yes.
- [ ] The colour of the plot — Ha, no.

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. Mantel-Haenszel and Peto

<a id="lesson-6-1"></a>

### Example 1: Three ways to count votes

<!--board cards {"cards":[["Inverse variance","Whoever is surer counts more. Works for everything."],["Mantel-Haenszel","Made for yes or no. Counts people directly, good when events are few."],["Peto","For very rare things, and groups of about equal size."]]}-->

> **On the board**
>
> - **Inverse variance:** Whoever is surer counts more. Works for everything.
> - **Mantel-Haenszel:** Made for yes or no. Counts people directly, good when events are few.
> - **Peto:** For very rare things, and groups of about equal size.

You want to put together how many pizzas were burned in ten pizzerias. That’s yes or no, burned or not.

👉 There’s more than one way to give weights. **Tap the cards.**

They nearly always give the same answer. Only when burned pizzas are very rare do they start to differ.

<a id="lesson-6-2"></a>

### Example 2: Lost suitcases

Ten airlines. Most lost 0 or 1 suitcases of 200. Inverse variance needs a standard error for each airline, and with one suitcase, that’s only a wild guess.

Mantel-Haenszel doesn’t need this guess. It works directly with the four boxes of the 2×2 table. So with few events, it’s safer.

<a id="lesson-6-3"></a>

### In short

- **What they tell you:** all of them give you one pooled number. They only share out the weights in another way.

| If | It means | So you |
|---|---|---|
| Averages, or ratios from papers | You have an effect and its error | Inverse variance |
| Yes or no, and you know events and totals | You have the 2×2 tables | Mantel-Haenszel is a good choice |
| Very rare events, equal groups, small effect | Special case | Peto’s odds ratio can be used |
| Very unequal groups or a big effect | Peto can be wrong | Don’t use it |

- **The names:** all three are scientists. It doesn’t matter who.

<a id="lesson-6-4"></a>

### In medicine

In your review on infections after surgery, you have events and totals for all 9 trials. You choose Mantel-Haenszel. The program shows a RR of 0.72. With inverse variance: 0.71. Good, it doesn’t hang on the method.

<a id="lesson-6-5"></a>

### Check yourself

**You only have hazard ratios from the papers. Which method?**
- [x] Inverse variance — Right, there’s no 2×2 table.
- [ ] Mantel-Haenszel — It needs events and totals.

**You try two methods and get nearly the same answer. What does it mean?**
- [x] The result is stable — Yes.
- [ ] One of them is broken — No, that’s good news.

[↑ Back to the index](#index)

---

<a id="lesson-7"></a>

## 7. REML and DerSimonian-Laird

<a id="lesson-7-1"></a>

### Example 1: How different are the pizzerias?

<!--board dots {"rows":[{"name":"One street","v":[8.8,9,9.1,9.2,9.4]},{"name":"The whole country","v":[6,8,9.5,11,14]}],"min":4,"max":16,"unit":"€","show":["mean","sd"],"d":1}-->

> **On the board**
>
> - **One street:** 8.8, 9, 9.1, 9.2, 9.4 €
> - **The whole country:** 6, 8, 9.5, 11, 14 €

You compare the prices of five pizzerias. In **one street**, they’re nearly the same. In **the whole country**, they’re very different. <!--g0 g1-->

The random effects model needs one number for this: how different are the true values? It’s called tau² (tau is a Greek letter, you say “tow” like in “town”).

And now the question: how do you guess that number, if you have only five pizzerias? REML and DerSimonian-Laird are two ways to guess it.

<a id="lesson-7-2"></a>

### Example 2: Two ways to guess

<!--board cards {"cards":[["DerSimonian-Laird (DL)","Quick, one step. Old programs use it. Often guesses too low when there are few studies."],["REML","Tries again and again until it fits best. The usual choice today."]]}-->

> **On the board**
>
> - **DerSimonian-Laird (DL):** Quick, one step. Old programs use it. Often guesses too low when there are few studies.
> - **REML:** Tries again and again until it fits best. The usual choice today.

Two friends guess how many people are at the beach. One looks once and says a number. The other one counts, corrects, and counts again.

👉 **Tap both.**

If the guess is too low, you think the studies are more alike than they are. Then your diamond is too narrow, and you’re too sure.

<a id="lesson-7-3"></a>

### In short

- **What they tell you:** how much the true effects differ from study to study. This number is called tau².

| If | It means | So you |
|---|---|---|
| You can choose | REML is a good normal choice, but no method is always the best | Use it, and say so |
| An old paper used DL | That was normal then | Don’t panic, just know it |
| You have only 2 to 4 studies | Every method guesses badly | Be careful, whatever you use |
| REML and DL give different answers | Your result hangs on the guess | Tell the reader |

- **The names:** REML is short for “restricted maximum likelihood”. DerSimonian and Laird are two scientists.
- **You don’t calculate anything.** You pick one from a list and write down which one.

<a id="lesson-7-4"></a>

### In medicine

You open an old meta-analysis from 2005 with 6 trials. It says: “random effects, DerSimonian-Laird”. You put the same numbers into a program today, with REML. The diamond gets a bit wider, from 0.72–0.95 to 0.70–0.98. Same story, a bit less sure.

<a id="lesson-7-5"></a>

### Check yourself

**What do both methods guess?**
- [x] How different the true effects are — Right, tau².
- [ ] How many studies are missing — That’s on Uranus.

**Which one is the usual choice today?**
- [ ] DL — It was, for many years.
- [x] REML — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-8"></a>

## 8. Hartung-Knapp

<a id="lesson-8-1"></a>

### Example 1: Three friends are never sure

<!--board forest {"rows":[["Friend 1",2.4,1.2,3.6],["Friend 2",0.9,-0.2,2],["Friend 3",1.6,0.5,2.7]],"min":-3,"max":6,"ticks":[-2,0,2,4,6],"left":"stay home","right":"go there","show":["diamond"],"model":"random","d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Friend 1 | 2.4 | 1.2 | 3.6 |
> | Friend 2 | 0.9 | -0.2 | 2 |
> | Friend 3 | 1.6 | 0.5 | 2.7 |
>
> Left: stay home. Right: go there.

Three friends have been to the new pizzeria. You put them together, and **the diamond** says: clearly good! <!--diamond-->

But really, it’s only three friends. Can you be so sure? A careful person says: with so few, I make my range wider.

That’s Hartung-Knapp. It’s a more careful way to draw the diamond when there are few studies.

<a id="lesson-8-2"></a>

### Example 2: The same result, more honest

<!--board forest {"rows":[["Normal way",1.6,0.8,2.4],["Hartung-Knapp",1.6,-0.2,3.4]],"min":-3,"max":6,"ticks":[-2,0,2,4,6],"left":"stay home","right":"go there","show":[],"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Normal way | 1.6 | 0.8 | 2.4 |
> | Hartung-Knapp | 1.6 | -0.2 | 3.4 |
>
> Left: stay home. Right: go there.

Look at both answers. **The best guess** is the same. Only **the range** is wider. <!--squares ci-->

Now it even touches 0. So with three friends, you’d better try the place yourself first.

<a id="lesson-8-3"></a>

### In short

- **What it tells you:** a confidence interval for the diamond that’s more honest when there are few studies.

| If | It means | So you |
|---|---|---|
| Few studies that differ, random effects | The normal interval is often too narrow | Use Hartung-Knapp |
| The result is clear only without it | It’s not very stable | Say so |
| It gives a narrower interval than the normal way | This can happen when the studies agree very well | Don’t trust the narrow one. Report both, or use the modified version |
| Only 2 studies | It can get huge | Show the two studies, and don’t lean on the diamond |

- **The name:** two (sometimes four) scientists. In programs you’ll see HKSJ or “Knapp-Hartung”. Same thing.

<a id="lesson-8-4"></a>

### In medicine

Four small trials of a new drug: RR 0.75. Normal way: 0.60 to 0.94, clear. With Hartung-Knapp: 0.52 to 1.08, not clear any more. The honest sentence: “It may help, but four small trials aren’t enough to be sure.”

<a id="lesson-8-5"></a>

### Check yourself

**When does it matter most?**
- [x] When there are few studies — Right.
- [ ] When there are 200 studies — Then both are nearly the same.

**What changes with Hartung-Knapp?**
- [ ] The best guess moves a lot — It stays the same.
- [x] The interval, it’s usually wider — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-9"></a>

## 9. Rare events and zeros

<a id="lesson-9-1"></a>

### Example 1: Nobody choked

<!--board people {"groups":[{"name":"New pizza","n":50,"on":0},{"name":"Old pizza","n":50,"on":2}],"on":"found a stone","off":"fine","show":["rr","or"]}-->

> **On the board**
>
> - **New pizza:** 0 of 50 found a stone
> - **Old pizza:** 2 of 50 found a stone

With the new pizza, nobody of 50 found a stone. With the old one, **2 of 50** did. How many times less is that? <!--yes-->

0 divided by something is 0. So “never”? But with 50 more guests, it could happen. **The ratio** can’t deal with a zero. <!--rr or-->

👉 **Tap one dot** in the first group. One person changes everything! That’s how shaky it is with rare events.

<a id="lesson-9-2"></a>

### Example 2: Zero on both sides

Two airlines, 100 flights each, no suitcase lost. What does it tell you about which one is better? Nothing. But it tells you that both are pretty good!

So in the usual methods, a study with zero on both sides says nothing about the ratio, and the program leaves it out. It still tells you that the event is rare.

Could you pool the differences, just to keep it? Better not: with rare events, that method gives very wide, unsure answers. Some special models can use such studies. Ask a statistician for that.

<a id="lesson-9-3"></a>

### In short

- **What it tells you:** when hardly anybody has the event, one single person can turn the result around.

| If | It means | So you |
|---|---|---|
| Zero in one group | Many programs add 0.5 to each box. It’s a trick, and it can pull the result | Know it, and check another method |
| Zero in both groups | In the usual methods, it says nothing about the ratio | Report it anyway |
| Few events in all studies | The normal way isn’t good | Mantel-Haenszel without adding, Peto, or a model made for it (GLMM) |
| The result changes with the method | You don’t really know | Say so |

- **Remember:** 0 of 50 doesn’t mean “never”. As a quick rule, it could still be up to about 3 in 50. People call it the rule of three.

<a id="lesson-9-4"></a>

### In medicine

A new drug: 0 deaths of 120. Placebo: 3 of 118. The program adds half a person to each box and gives RR 0.14, with a gigantic interval, 0.01 to 2.7. The number looks wonderful, and the interval says: we have no idea.

<a id="lesson-9-5"></a>

### Check yourself

**“No serious side effects in 30 patients.” Is the drug safe?**
- [ ] Yes — If it happens to 1 in 20, about 1 in 5 such groups of 30 would still see nothing.
- [x] We can’t know yet — Right.

**What does a study with zero events in both groups tell you?**
- [x] Nothing about the ratio, but that events are rare — Yes.
- [ ] That both drugs are the same — Not really.

[↑ Back to the index](#index)

---

<a id="lesson-10"></a>

## 10. When you cannot pool

<a id="lesson-10-1"></a>

### Example 1: Pizza, soup and a song

<!--board sort {"bins":["Can go into one average","Better tell it in words"],"items":[["Three scores for pizza, 1 to 10",0],["A score for pizza and the length of a song",1],["“It was nice”, without any number",1],["Prices in euros and dollars",0,"Right, you can convert them."]]}-->

> **On the board**
>
> - **Can go into one average:** Three scores for pizza, 1 to 10; Prices in euros and dollars
> - **Better tell it in words:** A score for pizza and the length of a song; “It was nice”, without any number

👉 Which ones can become one number? **Sort them.**

If you can’t add things up, it doesn’t mean you have nothing to say. You just say it in another way.

<a id="lesson-10-2"></a>

### Example 2: Counting which way they point

<!--board table {"head":["Hotel","Result with music","Direction"],"rows":[["1","“guests stayed longer”","▲"],["2","+0.4 points","▲"],["3","“no change”","–"],["4","more money at the bar","▲"],["5","+1.1 points","▲"]]}-->

> **On the board**
>
> | Hotel | Result with music | Direction |
> | --- | --- | --- |
> | 1 | “guests stayed longer” | ▲ |
> | 2 | +0.4 points | ▲ |
> | 3 | “no change” | – |
> | 4 | more money at the bar | ▲ |
> | 5 | +1.1 points | ▲ |

Five hotels tried music, and everybody measured something else. No average possible. But look at **the arrows**: four of five point up. <!--c2-->

You can show that in a table. But count only **which way** they point. Don’t count how many were significant! A small study isn’t significant just because it’s small.

<a id="lesson-10-3"></a>

### In short

- **What it tells you:** there are honest ways to sum up studies without a diamond.

| If | It means | So you |
|---|---|---|
| Outcomes are too different | No common number | Describe them, sorted in groups |
| You know only the direction | Better or worse | Count directions, and test it (sign test) |
| You know only p-values | Is there an effect in at least one? | Combine the p-values |
| You count “significant” studies | This is wrong | Don’t do it |

- **How to report it:** there’s a guide called SWiM (Synthesis Without Meta-analysis). It tells you what to write.

<a id="lesson-10-4"></a>

### In medicine

Eight studies about music in intensive care. Three measure sleep, three fear, two the dose of calming drugs. You make three groups, show every study in a table with its effect, and write clearly why there’s no diamond. That’s a perfectly good review.

<a id="lesson-10-5"></a>

### Check yourself

**“3 of 8 studies were significant, so it doesn’t work.” What’s wrong?**
- [x] Small studies can miss a real effect — Right.
- [ ] Nothing — Counting stars like this is a classic mistake.

**You can’t pool. Is your review worthless?**
- [ ] Yes — No! Most of the work and the value is in it.
- [x] No, I describe the results in a clear way — Yes.

[↑ Back to the index](#index)

[← Pluto](08-pluto.md) · [All planets](README.md) · [Neptune →](10-neptune.md)
`;export{e as default};
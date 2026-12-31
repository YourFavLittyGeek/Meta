var e=`# Saturn: Chance and certainty

*There is no solid ground here. Statistics cannot make you certain, but it says how sure you can be.*

[← Mars](05-mars.md) · [All planets](README.md) · [Venus →](07-venus.md)

<a id="index"></a>

**Index: 10 lessons**

1. **[Probability](#lesson-1)**
   [Example 1: Will there be a free table?](#lesson-1-1) · [Example 2: 30% rain](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[Sample, population, standard error](#lesson-2)**
   [Example 1: Tasting the soup](#lesson-2-1) · [Example 2: How expensive is the island?](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[Confidence interval](#lesson-3)**
   [Example 1: When will you be here?](#lesson-3-1) · [Example 2: The hotel score](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[p-value](#lesson-4)**
   [Example 1: Is Tony’s coin fair?](#lesson-4-1) · [Example 2: The rainy island](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[Statistical or clinical importance](#lesson-5)**
   [Example 1: One minute faster](#lesson-5-1) · [Example 2: The cheaper hotel](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[False alarms and power](#lesson-6)**
   [Example 1: The smoke alarm in the kitchen](#lesson-6-1) · [Example 2: Finding your friend at the beach](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)
7. **[Testing too many things](#lesson-7)**
   [Example 1: The lucky pizza](#lesson-7-1) · [Example 2: The best day to fly](#lesson-7-2) · [In short](#lesson-7-3) · [In medicine](#lesson-7-4) · [Check yourself](#lesson-7-5)
8. **[z, t and chi² tests](#lesson-8)**
   [Example 1: Which tool for which question?](#lesson-8-1) · [Example 2: More sunny days?](#lesson-8-2) · [In short](#lesson-8-3) · [In medicine](#lesson-8-4) · [Check yourself](#lesson-8-5)
9. **[Correlation, cause, confounding](#lesson-9)**
   [Example 1: Ice cream and sunburn](#lesson-9-1) · [Example 2: Does expensive pizza make you older?](#lesson-9-2) · [In short](#lesson-9-3) · [In medicine](#lesson-9-4) · [Check yourself](#lesson-9-5)
10. **[The regression line](#lesson-10)**
   [Example 1: How long will the pizza take?](#lesson-10-1) · [Example 2: Two things at once](#lesson-10-2) · [In short](#lesson-10-3) · [In medicine](#lesson-10-4) · [Check yourself](#lesson-10-5)

---

<a id="lesson-1"></a>

## 1. Probability

<a id="lesson-1-1"></a>

### Example 1: Will there be a free table?

<!--board people {"groups":[{"name":"Fridays you tried Tony’s","n":20,"on":5}],"on":"free table","off":"full"}-->

> **On the board**
>
> - **Fridays you tried Tony’s:** 5 of 20 free table

You go to Tony’s on 20 Fridays. On **5 of them**, there was a free table. <!--yes-->

So your chance is 5 of 20. That’s **25%**. You can also say 1 in 4, or 0.25. All three are the same. <!--share-->

👉 **Tap the dots** to change how often there was a table, and watch the number.

Probability (how often something happens if you try many times) always lies between 0, never, and 1, always.

<a id="lesson-1-2"></a>

### Example 2: 30% rain

<!--board people {"groups":[{"name":"100 days with this forecast","n":100,"on":30}],"on":"rain","off":"dry","still":true}-->

> **On the board**
>
> - **100 days with this forecast:** 30 of 100 rain

The app says: 30% chance of rain tomorrow. It’s raining. Was the app wrong?

No! Look at 100 days with the same forecast. On **30 of them**, it rains. Today was just one of these. <!--yes-->

So a probability tells you about many days. It can’t tell you what happens on one.

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** a probability says how often something happens if you repeat it many times.

| If | It means | So you |
|---|---|---|
| Close to 0 | Hardly ever | Be surprised if it happens |
| 0.5 | Like tossing a coin | You can’t know |
| Close to 1 | Nearly always | Be surprised if it doesn’t |

- **Easier to feel:** say “3 of 10 people” instead of “0.3”. Everybody understands that.

<a id="lesson-1-4"></a>

### In medicine

<!--board people {"groups":[{"name":"100 people like you","n":100,"on":8}],"on":"side effect","off":"fine"}-->

> **On the board**
>
> - **100 people like you:** 8 of 100 side effect

“This drug causes headaches in 8%.” That means **8 of 100 people** like you. You don’t know if you’re one of them. Nobody does. <!--yes-->

<a id="lesson-1-5"></a>

### Check yourself

**The app says 10% rain, and it rains. Was the app wrong?**
- [ ] Yes — 10% isn’t zero.
- [x] No, that happens on 1 of 10 such days — Right.

**What’s the same as 0.05?**
- [x] 5 of 100 — Right.
- [ ] 5 of 10 — That would be 0.5.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. Sample, population, standard error

<a id="lesson-2-1"></a>

### Example 1: Tasting the soup

<!--board calc {"sum":"se","slides":[["How different the guests are (SD)",5,40,1,20],["How many guests you ask",4,400,4,16]]}-->

> **On the board**
>
> Sliders you can move:
>
> - How different the guests are (SD): 20
> - How many guests you ask: 16

A cook doesn’t drink the whole pot. One spoon is enough to know if it needs salt. The pot is the population (everybody). The spoon is the sample (the ones you ask).

But if you take another spoon, it tastes a tiny bit different. So how far can your spoon be from the pot?

👉 You want to know what guests spend. **Ask more people** and watch the standard error.

**The standard error** tells you how far your answer could be from the truth, just by luck. More people, smaller error. <!--se-->

<a id="lesson-2-2"></a>

### Example 2: How expensive is the island?

<!--board dots {"rows":[{"name":"10 groups of 4 tourists","v":[62,68,71,75,78,82,85,90,94,99]},{"name":"10 groups of 100 tourists","v":[77,78,79,79,80,80,81,81,82,83]}],"min":50,"max":110,"unit":"€","show":["sd"],"d":0}-->

> **On the board**
>
> - **10 groups of 4 tourists:** 62, 68, 71, 75, 78, 82, 85, 90, 94, 99 €
> - **10 groups of 100 tourists:** 77, 78, 79, 79, 80, 80, 81, 81, 82, 83 €

You ask 4 tourists what they spend a day, and take the average. Then 4 others. Every dot is such **an average of 4**. They jump around a lot. <!--g0-->

Now you ask 100 each time. **The averages** hardly move. <!--g1-->

How much they jump: that’s the standard error. So it’s an SD, but of the averages, not of the people.

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** the standard error says how much your result could change if you asked other people.

| If | It means | So you |
|---|---|---|
| Small standard error | Luck alone won’t move your average much | Can trust it more, if you asked the right people |
| Big standard error | It could be quite different | Need more people |
| Somebody shows SE instead of SD | It looks smaller and nicer | Check which one it is |

- **Don’t mix them up:** SD is about people. Standard error is about how sure you are of the average.
- **What you give it:** the SD and the number of people. The program does the rest.

<a id="lesson-2-4"></a>

### In medicine

<!--board table {"head":["Paper","Mean","± what?","People"],"rows":[["A","120","± 15 (SD)","100"],["B","120","± 1.5 (SE)","100"]]}-->

> **On the board**
>
> | Paper | Mean | ± what? | People |
> | --- | --- | --- | --- |
> | A | 120 | ± 15 (SD) | 100 |
> | B | 120 | ± 1.5 (SE) | 100 |

Which paper has more precise data? Trick question: **they’re the same**! Paper B only wrote the SE. <!--c2-->

In a meta-analysis, this is a famous mistake. If you type an SE as an SD, that study suddenly looks ten times better than it is.

<a id="lesson-2-5"></a>

### Check yourself

**You ask four times as many people. What happens to the standard error?**
- [x] It gets smaller — Right. Half as big, to be exact.
- [ ] It gets bigger — More people make you surer.
- [ ] Nothing — That’s true for the SD, not for the SE.

**A blood pressure study writes “SD 1.2”. What do you think?**
- [ ] Very similar people — Nobody’s blood pressure is that similar.
- [x] It may be a standard error — Yes. Check it.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. Confidence interval

<a id="lesson-3-1"></a>

### Example 1: When will you be here?

<!--board scale {"name":"You say “in 30 minutes, give or take”","unit":" min","d":0,"min":1,"max":40,"step":1,"v":5,"zones":[[3,"too narrow","Wow, precise! But you’ll often be wrong."],[12,"useful","“Between 25 and 35 minutes.” Your friend can plan."],[40,"too wide","“Between now and in an hour.” True, but it doesn’t help."]]}-->

> **On the board**
>
> | You say “in 30 minutes, give or take” |  | What it means |
> | --- | --- | --- |
> | 1 to 3 min | too narrow | Wow, precise! But you’ll often be wrong. |
> | 3 to 12 min | useful | “Between 25 and 35 minutes.” Your friend can plan. |
> | 12 to 40 min | too wide | “Between now and in an hour.” True, but it doesn’t help. |

Your friend waits at Tony’s and asks: “When will you be here?” You say: “In 30 minutes.” But you both know it won’t be exactly 30.

👉 So give a range. **Move it**, and see what’s useful.

A confidence interval, short CI, is this honest answer: one best guess, and a range around it.

<a id="lesson-3-2"></a>

### Example 2: The hotel score

<!--board forest {"rows":[["Hotel A, 10 guests",8.2,6.6,9.8],["Hotel B, 2,000 guests",8.0,7.9,8.1]],"min":5,"max":10,"ticks":[5,6,7,8,9,10],"left":"","right":"better","show":[]}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Hotel A, 10 guests | 8.2 | 6.6 | 9.8 |
> | Hotel B, 2,000 guests | 8.0 | 7.9 | 8.1 |
>
> Right: better.

**Hotel A** has 8.2 from 10 guests. **Hotel B** has 8.0 from 2,000 guests. Which one do you book? <!--squares-->

Look at **the lines**. For A, the true score could be anything from 6.6 to 9.8. For B, you nearly know it. <!--ci-->

Few people, long line. Many people, short line. That’s all you need to see.

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** the confidence interval shows the values that fit well with your data.

| If | It means | So you |
|---|---|---|
| Narrow interval | You know it quite well | Can use the number |
| Wide interval | It could be very different | Need more people, and be careful |
| “No difference” is inside the interval | It’s possible that nothing changed | Don’t say that it works |
| The whole interval is on one side | “No difference” doesn’t fit well with the data | Ask if the difference is big enough to matter |

- **Why 95%?** If you did 100 such studies, about 95 of their intervals would hold the truth. It’s a habit, not a law.
- **Careful:** the 95% belongs to the method, not to this one interval. So don’t say “the truth is in here with 95%”. And no interval knows about bias.

<a id="lesson-3-4"></a>

### In medicine

<!--board forest {"rows":[["Drug A",-2,-2.6,-1.4],["Drug B",-2,-5,1],["Drug C",-0.2,-0.3,-0.1]],"min":-6,"max":2,"ticks":[-6,-4,-2,0,2],"left":"less pain","right":"more pain","show":[]}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Drug A | -2 | -2.6 | -1.4 |
> | Drug B | -2 | -5 | 1 |
> | Drug C | -0.2 | -0.3 | -0.1 |
>
> Left: less pain. Right: more pain.

Three drugs against pain. 0 means no difference.

**Drug A**: less pain, and its line is short and far from 0. **Drug B** has the same best guess, but **0 is inside** its line. We don’t know yet. <!--r0 r1 null-->

**Drug C** is on the good side, too, but the effect is so small that nobody would feel it. So read both: where the line is, and how big the effect is. <!--r2-->

<a id="lesson-3-5"></a>

### Check yourself

**The difference is 3 days, 95% CI −1 to 7. What do you say?**
- [ ] It works — 0 is inside, so maybe it does nothing.
- [ ] It doesn’t work — You can’t say that either. 7 is possible, too.
- [x] We don’t know yet — Right.

**What makes an interval narrower?**
- [x] More people — Yes.
- [ ] A nicer result — Sadly, no.

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. p-value

<a id="lesson-4-1"></a>

### Example 1: Is Tony’s coin fair?

<!--board bell {"curves":[{"name":"A fair coin, tossed 20 times","m":10,"sd":2.236}],"min":0,"max":20,"unit":"heads","line":12,"d":0,"step":1,"tail":"two","read":"p","count":[20,0.5],"name":"you got","slide":"How many heads?"}-->

> **On the board**
>
> - **A fair coin, tossed 20 times:** mean 10, SD 2.236 heads

Tony says: “Heads, you pay. Tails, I pay.” You toss 20 times, and you get 12 heads. Is he cheating?

Let’s say the coin is fair. Then you’d expect about 10 heads. But 12 happens easily, just by luck. Look at **the orange part**: that’s how often a fair coin gives you something this strange, or stranger. <!--tail-->

👉 Now **move it to 17 heads.** What happens to the orange part?

It gets tiny. Now you’d say: “Tony, that’s hard to believe.”

**This number** is the p-value. p stands for probability. It answers: **if** the coin is fair, how often would you get a result at least as strange as this one? <!--p-->

So it starts with “if the coin is fair”. That’s why it can never tell you how likely it is that the coin is fair.

<a id="lesson-4-2"></a>

### Example 2: The rainy island

<!--board bell {"curves":[{"name":"What you’d expect if the forecast was right","m":3,"sd":1.54}],"min":-1,"max":12,"unit":"rainy days","line":4,"d":0,"step":1,"tail":"right","read":"p","count":[14,0.2142857],"name":"you got","slide":"How many rainy days?"}-->

> **On the board**
>
> - **What you’d expect if the forecast was right:** mean 3, SD 1.54 rainy days

The website promises: “About 3 rainy days in two weeks.” You get 4. Bad luck, that’s all.

👉 **Move it to 8 rainy days.** Would you still believe the website?

With 8, you’d write an angry email. You just did a test in your head: how strange is this, if the promise is true?

<a id="lesson-4-3"></a>

### In short

- **What it tells you:** if there’s really no difference, and the study was done as planned, how often would you get a result at least this extreme?

| If | It means | So you |
|---|---|---|
| Small, below 0.05 | The data don’t fit well with “no difference” | Look how big the difference is |
| Large, above 0.05 | The data fit with “no difference”, but maybe with others, too | Say: we can’t show a difference |
| 0.04 or 0.06 | Nearly the same thing | Don’t make a big story out of it |

- **What it does NOT tell you:** how big the effect is, how likely it is that it was “just luck”, how likely you are to be right, or if a new study would find it again. For the size, look at the confidence interval.
- **One side or both sides?** With the coin, very few heads would be strange, too. So the board counts both sides. With the rain, you’d only complain about too much, so it counts one side. In studies, both sides is the normal way. One side must be in the plan, never chosen afterwards to get a smaller p.
- **Very common mistake:** a large p-value doesn’t mean “it’s the same”. It means “we don’t know”.

<a id="lesson-4-4"></a>

### In medicine

<!--board table {"head":["Trial","Pain, difference","p"],"rows":[["A, 20,000 people","0.1 points less","<0.001"],["B, 30 people","1.6 points less","0.09"]]}-->

> **On the board**
>
> | Trial | Pain, difference | p |
> | --- | --- | --- |
> | A, 20,000 people | 0.1 points less | <0.001 |
> | B, 30 people | 1.6 points less | 0.09 |

Which drug would you want? **Trial A** has the nicer p-value, but nobody can feel 0.1 points. <!--r0-->

**Trial B** could be great, but 30 people are too few to be sure. It needs a bigger study, not the bin. <!--r1-->

<a id="lesson-4-5"></a>

### Check yourself

**p = 0.03. What does it mean?**
- [ ] There’s a 97% chance that the drug works — Many people think so, but no.
- [x] If there was no difference, about 3 of 100 such studies would give a result at least this extreme — Right.
- [ ] The effect is big — p says nothing about the size.

**p = 0.40. What do you write?**
- [ ] The two drugs are the same — We didn’t show that.
- [x] We found no clear difference — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. Statistical or clinical importance

<a id="lesson-5-1"></a>

### Example 1: One minute faster

<!--board scale {"name":"The new pizza place is faster by","unit":" min","d":0,"min":0,"max":30,"step":1,"v":1,"zones":[[4,"you won’t notice","Clear, but who cares?"],[12,"nice","Some people would change."],[30,"wow","Now that’s a reason to change."]]}-->

> **On the board**
>
> | The new pizza place is faster by |  | What it means |
> | --- | --- | --- |
> | 0 to 4 min | you won’t notice | Clear, but who cares? |
> | 4 to 12 min | nice | Some people would change. |
> | 12 to 30 min | wow | Now that’s a reason to change. |

Somebody measured 100,000 deliveries. The new place is faster, and p is below 0.001! It’s faster by… one minute.

👉 **Move the slider.** From where would you change to the new place?

The p-value says: this doesn’t fit well with “no difference”. Only you can say if one minute is big enough to matter.

<a id="lesson-5-2"></a>

### Example 2: The cheaper hotel

<!--board sort {"bins":["Clear, but too small","Clear and important","We don’t know"],"items":[["2 € cheaper, tested in 10,000 hotels",0],["60 € cheaper, tested in 5,000 hotels",1],["60 € cheaper, but only 3 hotels were tested",2,"Right. Big, but it could be luck."]]}-->

> **On the board**
>
> - **Clear, but too small:** 2 € cheaper, tested in 10,000 hotels
> - **Clear and important:** 60 € cheaper, tested in 5,000 hotels
> - **We don’t know:** 60 € cheaper, but only 3 hotels were tested

👉 **Sort these offers.**

You need both: it should be hard to explain by luck, and it should be worth it.

<a id="lesson-5-3"></a>

### In short

- **What it tells you:** “significant” only means that the data don’t fit well with “no difference”. It doesn’t mean important.

| If | It means | So you |
|---|---|---|
| Significant and big | Hard to explain by luck, and people feel it | Think about using it |
| Significant and tiny | Hard to explain by luck, but nobody feels it | Don’t change anything for it |
| Not significant, but looks big | Maybe important, we don’t know | Wait for more studies |

- **The key word:** the smallest difference that patients care about is called the MCID (minimal clinically important difference). Look for it before you judge a result.

<a id="lesson-5-4"></a>

### In medicine

<!--board forest {"rows":[["Drug A",-0.3,-0.4,-0.2],["Drug B",-2,-2.6,-1.4]],"min":-3,"max":1,"ticks":[-3,-2,-1,0,1],"left":"less pain","right":"more pain","show":[]}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Drug A | -0.3 | -0.4 | -0.2 |
> | Drug B | -2 | -2.6 | -1.4 |
>
> Left: less pain. Right: more pain.

Pain from 0 to 10. Say that people in this study feel a change from about 1 point. (In real life it depends on the illness and on how you ask, so look it up.)

**Drug A** is significant, but it’s far from 1. Nobody will thank you for it. **Drug B** is beyond 1, with its whole line. That’s one to talk about. <!--r0 r1-->

<a id="lesson-5-5"></a>

### Check yourself

**A diet drug: 0.4 kg less in a year, p < 0.001. What do you think?**
- [ ] Great, very significant! — Would you take a drug every day for 0.4 kg?
- [x] Clear, but too small to matter — Right.

**Who decides if a difference is big enough?**
- [ ] The p-value — It doesn’t know what people feel.
- [x] What patients can feel and care about — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. False alarms and power

<a id="lesson-6-1"></a>

### Example 1: The smoke alarm in the kitchen

<!--board cards {"cards":[["Alarm, and there’s no fire","A false alarm. Annoying. This is a type 1 error.","bad"],["No alarm, but there IS a fire","It missed it. Dangerous! This is a type 2 error.","bad"],["Alarm, and there’s a fire","It works. How often it does is the power.","good"],["No alarm, no fire","A quiet evening.","good"]]}-->

> **On the board**
>
> - **Alarm, and there’s no fire:** A false alarm. Annoying. This is a type 1 error.
> - **No alarm, but there IS a fire:** It missed it. Dangerous! This is a type 2 error.
> - **Alarm, and there’s a fire:** It works. How often it does is the power.
> - **No alarm, no fire:** A quiet evening.

Tony’s kitchen has a smoke alarm. Four things can happen.

👉 **Tap all four.**

A study is the same. It can shout “it works!” when it doesn’t. Or it can stay quiet when something really works.

Why would it stay quiet? Often, because it’s **too small**. <!--c1-->

<a id="lesson-6-2"></a>

### Example 2: Finding your friend at the beach

<!--board calc {"sum":"power","slides":[["People in each group",5,400,5,20],["How big the real effect is (SMD)",0.1,1.2,0.1,0.5]]}-->

> **On the board**
>
> Sliders you can move:
>
> - People in each group: 20
> - How big the real effect is (SMD): 0.5

If your friend wears a bright red hat, you find them at once. In a grey shirt, you need much longer.

Power is the chance to find something that’s really there. A big effect is a red hat. A small effect is a grey shirt.

👉 **Make the study bigger** until the power is 80% or more. Then make the effect smaller. What happens?

**Small effects** need many, many people. <!--power-->

<a id="lesson-6-3"></a>

### In short

- **What it tells you:** power says how good a study is at finding a real difference.

| If | It means | So you |
|---|---|---|
| Power 80% or more | It would probably see an effect of the planned size | Take a “no” more seriously, and look at the interval |
| Low power, and nothing found | It may have missed it | Don’t say “it doesn’t work” |
| Low power, but a big effect found | Often too big to be true | Wait for a bigger study |

- **What you give it:** the difference you want to find, how different people are, and how sure you want to be. The program tells you how many people you need.
- **When to use it:** before a study starts. Not afterwards, as an excuse.

<a id="lesson-6-4"></a>

### In medicine

Ten small trials each say: “no significant difference”. So the drug doesn’t work? Maybe each one was just too small to see it. Put together, they can show it clearly. That’s one big reason why meta-analysis exists!

<a id="lesson-6-5"></a>

### Check yourself

**A trial with 20 people finds no difference. What do you say?**
- [ ] The drug doesn’t work — The trial was perhaps too small to see it.
- [x] The trial may have missed it — Right.

**A false alarm in a study means…**
- [x] It says there’s a difference, but there’s none — Yes, a type 1 error.
- [ ] It misses a real difference — That’s the other one, type 2.

[↑ Back to the index](#index)

---

<a id="lesson-7"></a>

## 7. Testing too many things

<a id="lesson-7-1"></a>

### Example 1: The lucky pizza

<!--board calc {"sum":"many","slides":[["How many things you test",1,40,1,1]]}-->

> **On the board**
>
> Sliders you can move:
>
> - How many things you test: 1

You ask: does pizza make you win at cards? You test Margherita: no. Calzone: no. Funghi: no. You go on. At number 14, you shout: “Yes! Pizza with tuna!”

But if nothing is going on, every test still has a chance of 5 in 100 to be a false alarm. **Test more things**, and one will ring just by luck. <!--any-->

👉 **Move the slider to 20.** What’s the chance that at least one is a false alarm?

About 64%! So don’t believe the tuna yet. (The board assumes that the tests have nothing to do with each other.)

<a id="lesson-7-2"></a>

### Example 2: The best day to fly

<!--board cards {"cards":[["Monday","p = 0.55"],["Tuesday","p = 0.03  hurray?","bad"],["Wednesday","p = 0.71"],["Thursday","p = 0.24"],["Friday","p = 0.88"],["Saturday","p = 0.46"]]}-->

> **On the board**
>
> - **Monday:** p = 0.55
> - **Tuesday:** p = 0.03  hurray?
> - **Wednesday:** p = 0.71
> - **Thursday:** p = 0.24
> - **Friday:** p = 0.88
> - **Saturday:** p = 0.46

A website shouts: “Flights are cheaper on Tuesdays! p = 0.03.” Sounds good.

👉 Now **tap all days** and see what else they tested.

They tried six days and told you about one. That’s called p-hacking (trying until something looks good), and it’s often not even meant badly.

<a id="lesson-7-3"></a>

### In short

- **What it tells you:** the more you test, the more false alarms you get.

| If | It means | So you |
|---|---|---|
| One main outcome, chosen before | One fair test | Take it seriously |
| 20 tests, and one is significant | That’s what luck gives you | Don’t believe it yet |
| The paper only shows the good ones | You can’t see how many they tried | Look at the plan |

- **What helps:** choose one main outcome in the plan. If you need many tests, a program can make the limit stricter (for example Bonferroni or Holm).

<a id="lesson-7-4"></a>

### In medicine

“The drug didn’t work overall, but it worked in women over 60 born in spring!” They looked at 30 small groups. Even if nothing works anywhere, the chance that one looks good is about 79%. You’ll see this again on Neptune, with subgroups.

<a id="lesson-7-5"></a>

### Check yourself

**Someone tests 20 foods, and one is linked to cancer with p = 0.04. What do you think?**
- [ ] Never eat it again — One in 20 is just what luck gives.
- [x] It may be a false alarm — Right.

**What protects you best?**
- [x] Choosing the main outcome before — Yes.
- [ ] Testing even more things — That makes it worse.

[↑ Back to the index](#index)

---

<a id="lesson-8"></a>

## 8. z, t and chi² tests

<a id="lesson-8-1"></a>

### Example 1: Which tool for which question?

<!--board cards {"cards":[["Two averages","Is Tony faster than Mario, in minutes? That’s a t-test."],["Two shares","Do more people like Tony’s? 40 of 50 against 30 of 50. That’s a chi² test."],["Three or more averages","Tony, Mario and Luigi at once? That’s ANOVA."],["The same people twice","The same guests, before and after? A paired t-test."]]}-->

> **On the board**
>
> - **Two averages:** Is Tony faster than Mario, in minutes? That’s a t-test.
> - **Two shares:** Do more people like Tony’s? 40 of 50 against 30 of 50. That’s a chi² test.
> - **Three or more averages:** Tony, Mario and Luigi at once? That’s ANOVA.
> - **The same people twice:** The same guests, before and after? A paired t-test.

You don’t cut bread with a spoon. Tests are the same: each one is for a certain question.

👉 **Tap the cards** and see which tool fits.

All of them end with the same thing: a p-value. And you already know how to read that!

<a id="lesson-8-2"></a>

### Example 2: More sunny days?

<!--board people {"groups":[{"name":"Island A","n":40,"on":28},{"name":"Island B","n":40,"on":18}],"on":"sunny day","off":"rainy day","show":["p"]}-->

> **On the board**
>
> - **Island A:** 28 of 40 sunny day
> - **Island B:** 18 of 40 sunny day

Island A had 28 sunny days of 40. Island B had 18. Is A really sunnier, or was it luck?

This is about yes or no, sunny or not. So it’s a **chi² test** (you say “kai square”, chi is a Greek letter). <!--p-->

👉 **Tap some days** to change the weather. When does the p-value get small?

<a id="lesson-8-3"></a>

### In short

- **What they tell you:** every test asks the same thing. If there was no difference, how strange would this result be?

| If | It means | So you |
|---|---|---|
| You compare averages | Numbers like weight or time | t-test |
| You compare shares | Yes or no | Chi² test, or Fisher’s test if there are few people |
| You compare three or more averages | More than two groups | ANOVA |
| The data are very skewed | Averages can fool you | Tests with ranks, like Mann-Whitney |

- **They all expect something:** mostly that people don’t influence each other, and for the t-test that the averages behave like a bell. With few people and very skewed data, that can fail.
- **The names:** z and t are only letters. Fisher, Mann and Whitney were scientists, and you don’t need to know more.
- **In a meta-analysis:** the program tests the diamond with a z or t test. You only read the p-value and the interval.

<a id="lesson-8-4"></a>

### In medicine

<!--board sort {"bins":["t-test","Chi² test","ANOVA"],"items":[["Mean blood pressure, drug or placebo",0],["Healed: 30 of 40 or 20 of 40",1],["Mean weight in four diet groups",2]]}-->

> **On the board**
>
> - **t-test:** Mean blood pressure, drug or placebo
> - **Chi² test:** Healed: 30 of 40 or 20 of 40
> - **ANOVA:** Mean weight in four diet groups

👉 Which test would you expect in these papers?

<a id="lesson-8-5"></a>

### Check yourself

**You compare how many people had a heart attack in two groups. Which test?**
- [ ] t-test — That’s for averages.
- [x] Chi² test — Right, it’s yes or no.

**Do you need to calculate a test by hand?**
- [x] No, but I must choose the right one and read the result — Exactly.
- [ ] Yes, always — Nobody does that any more.

[↑ Back to the index](#index)

---

<a id="lesson-9"></a>

## 9. Correlation, cause, confounding

<a id="lesson-9-1"></a>

### Example 1: Ice cream and sunburn

<!--board plot {"x":[0,10],"y":[0,10],"xn":"ice creams sold","yn":"sunburns","pts":[[1,1.5],[2,2],[3,3.6],[4,3.8],[5,5.4],[6,5.8],[7,7.5],[8,7.6],[9,8.9]],"fit":true,"r":"r","drag":true}-->

> **On the board**
>
> A picture. Across: ice creams sold. Up: sunburns.
>
> - **Dots:** (1, 1.5), (2, 2), (3, 3.6), (4, 3.8), (5, 5.4), (6, 5.8), (7, 7.5), (8, 7.6), (9, 8.9)

At the beach, on days with more ice cream, there are **more sunburns**. So does ice cream burn your skin? <!--pts-->

Of course not. It’s the sun! On hot days, people eat more ice cream **and** get burned.

**This number**, r, only says how well two things go together. −1 or 1 is a perfect line, 0 is no line at all. <!--r-->

👉 **Drag the dots** around until r is close to 0.

A thing like the sun, which stands behind both, is called a confounder (a hidden third reason).

<a id="lesson-9-2"></a>

### Example 2: Does expensive pizza make you older?

<!--board cards {"cards":[["What you see","Older guests order more expensive pizza"],["First idea","Expensive pizza makes you old?!","bad"],["Turn it around","Older people have more money, so they order it","good"]]}-->

> **On the board**
>
> - **What you see:** Older guests order more expensive pizza
> - **First idea:** Expensive pizza makes you old?!
> - **Turn it around:** Older people have more money, so they order it

👉 **Tap the cards** from left to right.

So when two things go together, ask three questions. Could it be luck? Could it be the other way round? Could something else be behind both?

<a id="lesson-9-3"></a>

### In short

- **What it tells you:** correlation says that two things move together. It doesn’t say why.

| If | It means | So you |
|---|---|---|
| r close to 1 or −1 | They move closely together | Still ask why |
| r close to 0 | No straight line between them | Look at the picture, it could be a curve |
| They go together in an observational study | Something else could be behind it | Look for confounders |
| They go together in a good randomised trial | Chance made the groups similar | Can speak about cause |

- **The name:** confounding comes from a word for “mixing up”.

<a id="lesson-9-4"></a>

### In medicine

“People who drink a glass of wine live longer.” Maybe. But they may also be richer, eat better, and have more friends. And some people who drink nothing stopped because they were already ill.

That’s why one randomised trial can say more than ten pretty curves.

<a id="lesson-9-5"></a>

### Check yourself

**Towns with more doctors have more ill people. Do doctors make people ill?**
- [ ] Yes, look at the numbers — Ha! Think of a third thing.
- [x] No. Bigger towns have more of both — Right.

**What’s a confounder?**
- [x] Something that’s linked to both and mixes them up — Yes.
- [ ] A mistake in the computer — No.

[↑ Back to the index](#index)

---

<a id="lesson-10"></a>

## 10. The regression line

<a id="lesson-10-1"></a>

### Example 1: How long will the pizza take?

<!--board plot {"x":[0,10],"y":[0,60],"xn":"km from Tony’s","yn":"minutes","pts":[[1,16],[2,18],[3,25],[4,27],[5,33],[6,34],[7,42],[8,44],[9,50]],"fit":true,"r":"slope","drag":true}-->

> **On the board**
>
> A picture. Across: km from Tony’s. Up: minutes.
>
> - **Dots:** (1, 16), (2, 18), (3, 25), (4, 27), (5, 33), (6, 34), (7, 42), (8, 44), (9, 50)

You live 5 km from Tony’s. Will the pizza take long? You ask nine neighbours how far away they live and how long they waited.

**Every dot** is a neighbour. You can nearly see a line in it. <!--pts-->

**The line** that comes closest to all dots is the regression line. Now you can read it: at 5 km, about 32 minutes. <!--fit-->

👉 **Drag one dot** far away and see how the line follows it.

And **the slope** (how steep it is) says: every km more costs you about 4 minutes. That’s the useful number. <!--r-->

<a id="lesson-10-2"></a>

### Example 2: Two things at once

<!--board cards {"cards":[["Only the distance","“Near the beach is more expensive”"],["Distance and stars together","“With the same stars, 1 km closer costs 10 € more”"]]}-->

> **On the board**
>
> - **Only the distance:** “Near the beach is more expensive”
> - **Distance and stars together:** “With the same stars, 1 km closer costs 10 € more”

You look at hotel prices. Hotels near the beach cost more. But they also have more stars! Which of the two makes the price?

👉 **Tap both cards.**

Regression can look at both at the same time. That’s called adjusting: you compare hotels with the same stars. It’s how studies try to remove a confounder.

<a id="lesson-10-3"></a>

### In short

- **What it tells you:** the line says how much one thing changes when the other one goes up by one step.

| If | It means | So you |
|---|---|---|
| The line goes up | More of one, more of the other | Read how much for each step |
| The line is flat | No link that you can see | Say so |
| One dot far away pulls the line | The result hangs on one point | Look at it without that dot |
| You go beyond the dots | Nobody measured there | Don’t trust the line there |

- **When you’ll meet it:** Egger’s test and meta-regression are regression lines, too. Now you know what they do.

<a id="lesson-10-4"></a>

### In medicine

A study says: “For each year of age, blood pressure goes up by 0.6, adjusted for weight.” That means: if you compare people of the same weight, a person who’s 10 years older has about 6 points more.

<a id="lesson-10-5"></a>

### Check yourself

**The slope is 4 minutes per km. You move 2 km further away. What changes?**
- [x] About 8 minutes more — Right.
- [ ] 4 minutes more — That’s for one km.
- [ ] Nothing — Then the slope would be 0.

**The neighbours live 1 to 9 km away. Can you use the line for 50 km?**
- [ ] Yes, just make it longer — Tony doesn’t even drive that far!
- [x] Better not, nobody measured there — Right.

[↑ Back to the index](#index)

[← Mars](05-mars.md) · [All planets](README.md) · [Venus →](07-venus.md)
`;export{e as default};
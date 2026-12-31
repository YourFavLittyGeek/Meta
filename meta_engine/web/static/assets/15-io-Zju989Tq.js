var e=`# Io: Bayesian thinking

*Volcanoes change its face all the time. Let new data change your mind.*

[← Ganymede](14-ganymede.md) · [All planets](README.md) · [Ceres →](16-ceres.md)

<a id="index"></a>

**Index: 8 lessons**

1. **[Learning from new data](#lesson-1)**
   [Example 1: Is Tony at home?](#lesson-1-1) · [Example 2: Clouds in the morning](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[Prior](#lesson-2)**
   [Example 1: Before the first bite](#lesson-2-1) · [Example 2: Three friends, three priors](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[Likelihood](#lesson-3)**
   [Example 1: What do the pizzas say?](#lesson-3-1) · [Example 2: The wet umbrella](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[Posterior](#lesson-4)**
   [Example 1: Two voices, one answer](#lesson-4-1) · [Example 2: Now you can answer real questions](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[Credible or confidence interval](#lesson-5)**
   [Example 1: Two sentences that sound the same](#lesson-5-1) · [Example 2: Fishing with a net](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[Bayesian meta-analysis](#lesson-6)**
   [Example 1: Three pizzerias and your experience](#lesson-6-1) · [Example 2: Every hotel learns from the others](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)
7. **[Reading Bayesian plots](#lesson-7)**
   [Example 1: The hill of beliefs](#lesson-7-1) · [Example 2: What should not surprise you](#lesson-7-2) · [In short](#lesson-7-3) · [In medicine](#lesson-7-4) · [Check yourself](#lesson-7-5)
8. **[How the computer finds it](#lesson-8)**
   [Example 1: Walking on a hill in the fog](#lesson-8-1) · [Example 2: When it went wrong](#lesson-8-2) · [In short](#lesson-8-3) · [In medicine](#lesson-8-4) · [Check yourself](#lesson-8-5)

---

<a id="lesson-1"></a>

## 1. Learning from new data

<a id="lesson-1-1"></a>

### Example 1: Is Tony at home?

<!--board bayes {"prior":[5,2],"data":[8,1.2],"min":0,"max":12,"unit":"points","names":["What you thought before","The new pizza","What you think now"],"show":["prior"],"slides":[]}-->

> **On the board**
>
> - **What you thought before:** about 5 points, give or take 2

You’ve eaten at Tony’s for years. You think: about 5 points, sometimes 3, sometimes 7. That’s **what you believe before**. <!--prior-->

<!--board bayes {"prior":[5,2],"data":[8,1.2],"min":0,"max":12,"unit":"points","names":["What you thought before","The new pizza","What you think now"],"show":["prior","data","post"],"slides":["data"],"step":0.5}-->

> **On the board**
>
> - **What you thought before:** about 5 points, give or take 2
> - **The new pizza:** about 8 points, give or take 1.2

Now there’s a new cook, and tonight’s pizza is great: **8 points**. What do you think now? 8? No. 5? No. Somewhere **in between**. <!--data post-->

👉 **Move the new pizza** to 3 points. Where does your opinion go?

You do this every day: old belief, new facts, new belief. That’s Bayesian thinking. The name comes from Bayes, a man who had the idea more than 250 years ago.

<a id="lesson-1-2"></a>

### Example 2: Clouds in the morning

<!--board flow {"steps":[["Before you look","It’s July on the island. Rain? 5%."],["You open the window","Dark clouds!"],["Now you think","Rain? Maybe 40%."],["You see people with umbrellas","70%. You take a jacket."]]}-->

> **On the board**
>
> - **Before you look** It’s July on the island. Rain? 5%.
> - **You open the window** Dark clouds!
> - **Now you think** Rain? Maybe 40%.
> - **You see people with umbrellas** 70%. You take a jacket.

👉 **Tap through your morning.**

Every new fact moves your belief a bit. And today’s new belief is tomorrow’s old one.

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** Bayesian statistics starts with what you knew before, adds the data, and tells you what to believe now.

| If | It means | So you |
|---|---|---|
| Lots of new data | They decide nearly everything | What you believed before hardly matters |
| Little new data | The old belief still counts a lot | Say where it came from |
| Old belief and data disagree | With these simple hills, the answer is in between. With other shapes, it can be different | Ask why they disagree |

- **The difference from p-values:** p asks “how strange are the data if there’s no effect?”. Bayes asks “how likely is it that there’s an effect?”. That’s what you really want to know.

<a id="lesson-1-4"></a>

### In medicine

Ten trials say a drug lowers blood pressure by about 5. A new, tiny trial says 20. Do you believe 20? No. You move from 5 to maybe 6. You thought like Bayes before you even knew his name.

<a id="lesson-1-5"></a>

### Check yourself

**You believed 5, and one small new study says 9. What now?**
- [ ] 9, new is better — You’d forget all you knew.
- [x] Something between, closer to what you’re surer of — Right.

**What does a Bayesian answer give you?**
- [x] How likely it is, after seeing the data — Yes.
- [ ] A proof — Nobody can give you that.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. Prior

<a id="lesson-2-1"></a>

### Example 1: Before the first bite

<!--board bayes {"prior":[5,1.5],"data":[8,1.2],"min":0,"max":12,"unit":"points","names":["Before","Data","Now"],"show":["prior"],"slides":["prior","priorsd"],"sds":[0.5,4],"step":0.5}-->

> **On the board**
>
> - **Before:** about 5 points, give or take 1.5

The prior is what you believe **before** you see the data. That’s the name: prior means earlier.

👉 **Move the second slider** to the left and to the right. What does the hill do?

**A thin hill**: “I’m very sure it’s 5!” **A flat hill**: “It could be anything, I’ve never been there.” <!--prior-->

<a id="lesson-2-2"></a>

### Example 2: Three friends, three priors

<!--board cards {"cards":[["The stubborn one","“This island is always sunny. Always!” A very strong prior. Facts hardly change his mind.","bad"],["The one who knows nothing","“Could be minus 50 or plus 200 degrees.” Too vague, not even possible.","bad"],["The sensible one","“Somewhere between 15 and 40.” Leaves room, but stays real.","good"]]}-->

> **On the board**
>
> - **The stubborn one:** “This island is always sunny. Always!” A very strong prior. Facts hardly change his mind.
> - **The one who knows nothing:** “Could be minus 50 or plus 200 degrees.” Too vague, not even possible.
> - **The sensible one:** “Somewhere between 15 and 40.” Leaves room, but stays real.

👉 **Tap the friends.** Whose prior would you use?

**The sensible one** is called weakly informative: it only rules out what can’t be. That’s a good normal choice. <!--c2-->

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** the prior says what you thought possible before the data.

| If | It means | So you |
|---|---|---|
| Vague (very flat) | “I know nothing” | The data decide. Careful with few studies |
| Weakly informative | “Nothing crazy, please” | A good normal choice |
| Informative | “Earlier studies say so” | Say which studies |
| The result changes with another prior | You have too few data | Show both results |

- **When to choose it:** before you see the data, and write it in the plan.
- **In meta-analysis** you need two: one for the effect, and one for tau (how different the studies are). With few studies, the one for tau is really important.

<a id="lesson-2-4"></a>

### In medicine

For a new blood pressure drug, a sensible prior says: the effect is probably between −20 and +20 mmHg. Nobody believes in −100. That’s not cheating, that’s knowing something about people.

<a id="lesson-2-5"></a>

### Check yourself

**When do you choose the prior?**
- [x] Before the data — Right, that’s its name.
- [ ] When I see which one gives the best result — No!

**Your result changes a lot with another prior. What does it tell you?**
- [x] The data alone are too weak — Yes, show both.
- [ ] Bayes doesn’t work — It’s just honest about it.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. Likelihood

<a id="lesson-3-1"></a>

### Example 1: What do the pizzas say?

<!--board bayes {"prior":[5,2],"data":[8,1.5],"min":0,"max":12,"unit":"points","names":["Before","What the data say","Now"],"show":["data"],"slides":["datasd"],"sds":[0.3,3],"step":0.1}-->

> **On the board**
>
> - **What the data say:** about 8 points, give or take 1.5

Now forget what you believed. Look only at the new pizzas. Which true scores would fit to them? 8 fits very well. 6 is possible. 2 doesn’t fit at all.

This hill is called the likelihood: how well does each possible truth **fit to what you saw**? <!--data-->

👉 You eat more pizzas, so you’re surer. **Make the hill thinner.**

<a id="lesson-3-2"></a>

### Example 2: The wet umbrella

<!--board bars {"bars":[["If it rained: wet umbrella",90],["If it was sunny: wet umbrella",3]],"unit":"%","max":100}-->

> **On the board**
>
> |  | % |
> | --- | --- |
> | If it rained: wet umbrella | 90 |
> | If it was sunny: wet umbrella | 3 |

Your friend comes in with a wet umbrella. If it had rained, you’d **often** see that. If it was sunny, **hardly ever**. So the wet umbrella speaks for rain. <!--b0 b1-->

You didn’t say how likely rain is. You only said how well each story fits with what you see. That’s the likelihood.

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** the likelihood is the voice of the data: how well does each possible answer fit to them?

| If | It means | So you |
|---|---|---|
| A thin hill | Many data, a clear voice | It will lead the answer |
| A wide hill | Few data, a quiet voice | The prior will count more |

- **Careful:** in everyday life, “likelihood” and “probability” are the same. Here they’re not. The likelihood is about how the data fit, not about how likely the answer is.
- **You don’t do anything here.** The program gets it from your studies: effects and standard errors, as always.

<a id="lesson-3-4"></a>

### In medicine

A trial with 5,000 patients is a thin hill: only a few answers fit. A trial with 20 patients is wide: from “very good” to “harmful”, nearly everything fits. You know this already. It’s the same as a short and a long line in a forest plot.

<a id="lesson-3-5"></a>

### Check yourself

**What makes the likelihood thinner?**
- [x] More data — Right.
- [ ] A stronger opinion — That changes the prior.

**Whose voice is the likelihood?**
- [x] The data’s — Yes.
- [ ] Yours — That’s the prior.

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. Posterior

<a id="lesson-4-1"></a>

### Example 1: Two voices, one answer

<!--board bayes {"prior":[5,2],"data":[8,1.2],"min":0,"max":12,"unit":"points","names":["Before","Data","Now"],"slides":["priorsd","datasd"],"sds":[0.3,4],"step":0.1,"null":6}-->

> **On the board**
>
> - **Before:** about 5 points, give or take 2
> - **Data:** about 8 points, give or take 1.2

Put **the prior** and **the data** together, and you get **the posterior**: what you believe afterwards. Posterior means later. <!--prior data post-->

👉 Make the data very sure (**last slider to the left**). Then make them very unsure. Who wins?

**The posterior** moves to the one who’s surer. And here it’s thinner than both, because two voices know more than one. <!--post-->

This is so with hills like these (bells). With other shapes, the answer isn’t always in between. The rule behind it is always the same: before times data, and then make the hill add up to 100%.

<a id="lesson-4-2"></a>

### Example 2: Now you can answer real questions

<!--board bayes {"prior":[24,4],"data":[27,1.5],"min":10,"max":40,"unit":"°C","names":["What you thought","This week’s weather","What to expect"],"slides":["data"],"step":0.5,"null":25,"d":0}-->

> **On the board**
>
> - **What you thought:** about 24 °C, give or take 4
> - **This week’s weather:** about 27 °C, give or take 1.5

You want to know: will it be **above 25 degrees**? The posterior can tell you directly, look **below the picture**. <!--null chance-->

👉 **Change the weather of this week**, and watch the chance.

A p-value could never tell you that. And it’s the question you really have!

<a id="lesson-4-3"></a>

### In short

- **What it tells you:** the posterior is your answer. It shows how likely each possible effect is, now that you’ve seen the data.

| If | It means | So you |
|---|---|---|
| Nearly all of the hill is on the good side | Very likely that it helps | Say “98% chance that it helps” |
| The hill is on both sides | We don’t know | Say that |
| 95% chance that it helps, but only a little | Real, but small | Ask for the chance of an effect that matters |

- **Always remember:** the chance is only as good as the prior and the model. Bias in the studies is still in there.
- **The best thing about it:** you can ask your own question. How likely is it that the drug helps **by at least 1 point**?

<a id="lesson-4-4"></a>

### In medicine

<!--board bayes {"prior":[0,3],"data":[1.4,0.6],"min":-4,"max":5,"unit":"points","names":["Before","The trials","Now"],"slides":["data","datasd"],"sds":[0.2,2],"step":0.1,"null":1}-->

> **On the board**
>
> - **Before:** about 0 points, give or take 3
> - **The trials:** about 1.4 points, give or take 0.6

A painkiller. 1 point less pain is what patients feel. **The chance of at least 1 point** is written below. <!--chance null-->

👉 Try it with **weaker data**. When would you still give the drug?

<a id="lesson-4-5"></a>

### Check yourself

**The data are very strong, the prior is weak. Where’s the posterior?**
- [x] Close to the data — Right.
- [ ] Close to the prior — Only if the prior was stronger.

**“97% chance that it helps.” Which method can say this sentence?**
- [ ] A p-value of 0.03 — No! That’s the famous mistake from Saturn.
- [x] The posterior — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. Credible or confidence interval

<a id="lesson-5-1"></a>

### Example 1: Two sentences that sound the same

<!--board cards {"cards":[["Confidence interval","“If I did this 100 times, about 95 of my intervals would hold the truth.”"],["Credible interval","“The truth is in here with 95% probability.”"]]}-->

> **On the board**
>
> - **Confidence interval:** “If I did this 100 times, about 95 of my intervals would hold the truth.”
> - **Credible interval:** “The truth is in here with 95% probability.”

“The wait at Tony’s is 20 to 30 minutes.” Two statisticians say it, and mean different things.

👉 **Tap both cards.** Which one is what you thought all the time?

Nearly everybody reads a confidence interval as if it was the second one. With **a credible interval**, you’re allowed to! <!--c1-->

<a id="lesson-5-2"></a>

### Example 2: Fishing with a net

A confidence interval is about the net: “My net catches the fish in 95 of 100 throws.” About this one throw, you can’t give a chance. The fish is in there, or it isn’t. But the net is still useful: it shows you which places fit with what you saw.

A credible interval is about the fish: “The fish is in this part of the lake with 95%.” For that, you must say first where you thought it was. That’s the prior.

<a id="lesson-5-3"></a>

### In short

- **What it tells you:** the credible interval is the range that holds the truth with 95% probability, if your prior is fine.

| If | It means | So you |
|---|---|---|
| “No difference” isn’t inside | Very likely a real effect | Look at how big it is |
| “No difference” is inside | Not clear | Look at the chance on each side |
| Both intervals are nearly the same | A lot of data, a weak prior | That’s normal |
| They’re very different | The prior has a lot of power | Look at the prior |

- **Short forms:** CI is usually the confidence interval, CrI the credible interval.

<a id="lesson-5-4"></a>

### In medicine

“RR 0.82, 95% CrI 0.68 to 0.98.” You may say to a patient: “With 95% probability, the true number is between 0.68 and 0.98.” With a normal CI, that sentence isn’t quite right, although everybody says it.

<a id="lesson-5-5"></a>

### Check yourself

**Which one says “the truth is in here with 95%”?**
- [x] The credible interval — Right.
- [ ] The confidence interval — It’s about the method, not about this one interval.

**Why does the credible interval need a prior?**
- [x] It says what you believe after the data, so you need a “before” — Yes.
- [ ] To look nicer — No.

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. Bayesian meta-analysis

<a id="lesson-6-1"></a>

### Example 1: Three pizzerias and your experience

<!--board forest {"rows":[["Tony’s",2.2,0.6,3.8],["Mario’s",0.6,-0.9,2.1],["Luigi’s",1.9,0.3,3.5]],"min":-3,"max":6,"ticks":[-2,0,2,4],"left":"old oven","right":"new oven","show":["diamond"],"model":"random","d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Tony’s | 2.2 | 0.6 | 3.8 |
> | Mario’s | 0.6 | -0.9 | 2.1 |
> | Luigi’s | 1.9 | 0.3 | 3.5 |
>
> Left: old oven. Right: new oven.

Only **three pizzerias** tested the new oven. The big problem: how different are pizzerias really? With three, you can hardly tell. <!--studies-->

But you have experience: ovens in 50 other towns differ by about 1 point, hardly ever by 5. You give that to the program, as a prior for tau.

So a Bayesian meta-analysis is the same thing you know, **plus** what you knew before. That’s why it’s so useful when there are few studies.

<a id="lesson-6-2"></a>

### Example 2: Every hotel learns from the others

<!--board forest {"rows":[["Hotel A, by itself",3.4,0.8,6],["Hotel A, with the others",2,0.5,3.5],["Hotel B, by itself",1.2,0.6,1.8],["Hotel B, with the others",1.25,0.7,1.8]],"min":-2,"max":7,"ticks":[-2,0,2,4,6],"left":"worse","right":"better","show":[],"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Hotel A, by itself | 3.4 | 0.8 | 6 |
> | Hotel A, with the others | 2 | 0.5 | 3.5 |
> | Hotel B, by itself | 1.2 | 0.6 | 1.8 |
> | Hotel B, with the others | 1.25 | 0.7 | 1.8 |
>
> Left: worse. Right: better.

**Hotel A** has only a few guests, and a crazy good score. The model says: hotels are usually around 1.3, so it’s probably less than 3.4. It pulls A **towards the others**. <!--r0 r1-->

**Hotel B** has many guests, so it hardly moves. This is called shrinkage: shaky results shrink towards the average. <!--r2 r3-->

<a id="lesson-6-3"></a>

### In short

- **What it tells you:** the same as a normal random effects meta-analysis, but as probabilities, and with earlier knowledge in it.

| If | It means | So you |
|---|---|---|
| Few studies | Bayes can help a lot with tau | Choose a sensible prior for tau |
| Many studies | It gives nearly the same as the normal way | Take either one |
| You want “how likely is a useful effect?” | Only Bayes answers that | Use it |
| Another prior changes the result | Little data | Show it |

- **What you give it:** the effects and standard errors as always, plus the priors.

<a id="lesson-6-4"></a>

### In medicine

Four trials of a drug for a rare illness. The normal way says: RR 0.75 (0.45 to 1.25), so nobody knows. With a prior from 300 other meta-analyses about how much such trials differ, you get 0.75 (0.55 to 1.02), and a 97% chance that it helps. You still need more trials, but now you know where you stand.

<a id="lesson-6-5"></a>

### Check yourself

**When does it help most?**
- [x] When there are few studies — Right.
- [ ] When there are 200 studies — Then both ways agree.

**What’s shrinkage?**
- [x] Shaky results are pulled towards the average — Yes.
- [ ] Studies get lost — No, all stay in.

[↑ Back to the index](#index)

---

<a id="lesson-7"></a>

## 7. Reading Bayesian plots

<a id="lesson-7-1"></a>

### Example 1: The hill of beliefs

<!--board bell {"curves":[{"name":"How much better is the new oven?","m":1.3,"sd":0.7}],"min":-2,"max":5,"unit":"points","line":0,"tail":"right","read":"chance","slide":"Better by at least","name":"at least","step":0.1}-->

> **On the board**
>
> - **How much better is the new oven?:** mean 1.3, SD 0.7 points

In Bayesian papers, you see hills instead of diamonds. **The top** is the best guess. **A wide hill** means unsure. That’s all! <!--c0-->

👉 **Move the line** and ask: how likely is it that the oven is at least 1 point better? The orange part is your answer. This is a real chance, not a p-value.

<a id="lesson-7-2"></a>

### Example 2: What should not surprise you

<!--board plot {"x":[0,100],"y":[0,100],"xn":"at least this much better, in tenths of a point","yn":"chance, %","at":0,"step":10,"unit":"%","d":0,"lines":[{"name":"hotel with music","pts":[[0,96],[10,85],[20,62],[30,36],[40,16],[50,6],[60,2],[80,0],[100,0]]}]}-->

> **On the board**
>
> A picture. Across: at least this much better, in tenths of a point. Up: chance, %.
>
> - **hotel with music:** (0, 96), (10, 85), (20, 62), (30, 36), (40, 16), (50, 6), (60, 2), (80, 0), (100, 0)

And this one shows the chance for every size of effect. At the left: a tiny bit better, very likely. Further right: a lot better, less and less likely. <!--l0-->

👉 **Move the slider** to what would matter to you, and read the chance.

<a id="lesson-7-3"></a>

### In short

- **What they tell you:** the plots show how likely each size of the effect is.

| If | It means | So you |
|---|---|---|
| A tall, thin hill away from 0 | Clear effect | Look at its size |
| A flat, wide hill | Unsure | Don’t decide yet |
| The hill of the prior and the posterior look the same | The data told you nothing new | You need more studies |
| Posterior far away from the prior | The data surprised you | Check both |

- **Names you’ll see:** density plot (the hill), half-eye plot (a hill with a dot and a line), rank plot or rankogram (how likely is first, second, third place?).

<a id="lesson-7-4"></a>

### In medicine

A forest plot in a Bayesian paper looks like the ones from Jupiter. But each study has a small hill instead of a square, and next to it you read “CrI”. You read it in the same way: which side, how wide, how far away from the middle.

<a id="lesson-7-5"></a>

### Check yourself

**The posterior looks just like the prior. What does it tell you?**
- [x] The data didn’t add much — Right.
- [ ] Perfect, I was right — Maybe, but you’ve learned nothing new.

**What does a wide hill mean?**
- [ ] A big effect — Width isn’t size.
- [x] We’re unsure — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-8"></a>

## 8. How the computer finds it

<a id="lesson-8-1"></a>

### Example 1: Walking on a hill in the fog

<!--board plot {"x":[0,60],"y":[-1,4],"xn":"step","yn":"where the walker is","lines":[{"name":"walker 1","pts":[[0,3.8],[3,3],[6,2.4],[9,1.4],[12,1.8],[15,1.1],[18,1.6],[21,1],[24,1.7],[27,1.3],[30,0.9],[33,1.5],[36,1.2],[39,1.8],[42,1.1],[45,1.4],[48,0.9],[51,1.6],[54,1.2],[57,1.5],[60,1.1]]},{"name":"walker 2","pts":[[0,-0.8],[3,-0.1],[6,0.5],[9,0.8],[12,1.3],[15,1.7],[18,1],[21,1.5],[24,1.1],[27,1.8],[30,1.3],[33,1],[36,1.6],[39,1.1],[42,1.5],[45,1],[48,1.7],[51,1.2],[54,1.6],[57,1],[60,1.4]]}],"d":1}-->

> **On the board**
>
> A picture. Across: step. Up: where the walker is.
>
> - **walker 1:** (0, 3.8), (3, 3), (6, 2.4), (9, 1.4), (12, 1.8), (15, 1.1), (18, 1.6), (21, 1), (24, 1.7) …
> - **walker 2:** (0, -0.8), (3, -0.1), (6, 0.5), (9, 0.8), (12, 1.3), (15, 1.7), (18, 1), (21, 1.5), (24, 1.1) …

The computer can’t see the hill of the posterior. So it sends walkers. They take thousands of small steps, and they stay longer where the hill is high. In the end, you count where they’ve been.

This is called MCMC. You don’t need to know what the letters mean. But you must be able to see if it worked!

**Walker 1** started high, **walker 2** started low. After a while, they walk in the same place, all mixed up. That’s good! <!--l0 l1-->

People call this picture a trace plot, and a good one looks like a hairy caterpillar.

<a id="lesson-8-2"></a>

### Example 2: When it went wrong

<!--board plot {"x":[0,60],"y":[-1,4],"xn":"step","yn":"where the walker is","lines":[{"name":"walker 1","pts":[[0,3.5],[6,3.2],[12,3.4],[18,3],[24,3.3],[30,2.9],[36,3.2],[42,3],[48,3.3],[54,3.1],[60,3.2]]},{"name":"walker 2","pts":[[0,-0.5],[6,0],[12,-0.3],[18,0.2],[24,-0.1],[30,0.3],[36,0],[42,0.4],[48,0.1],[54,0.3],[60,0.2]]}],"d":1}-->

> **On the board**
>
> A picture. Across: step. Up: where the walker is.
>
> - **walker 1:** (0, 3.5), (6, 3.2), (12, 3.4), (18, 3), (24, 3.3), (30, 2.9), (36, 3.2), (42, 3), (48, 3.3) …
> - **walker 2:** (0, -0.5), (6, 0), (12, -0.3), (18, 0.2), (24, -0.1), (30, 0.3), (36, 0), (42, 0.4), (48, 0.1) …

And here? **The two walkers** never meet. Each one thinks it has found the hill. Don’t believe any number from this computer run. <!--l0 l1-->

Then you let them walk longer, or you look for a mistake in the model.

<a id="lesson-8-3"></a>

### In short

- **What it tells you:** before you read a Bayesian result, check if the walkers found the same place.

| If | It means | So you |
|---|---|---|
| The lines are mixed, like a caterpillar | It worked | Read the result |
| The lines are apart or drifting | It didn’t work | Don’t use the result, run it longer |
| R-hat close to 1 (below 1.01) | The walkers agree | Good |
| R-hat above 1.05 | They don’t agree | Not finished |
| ESS (effective sample size) under about 400 | Too few useful steps | Run it longer |
| “Divergent transitions” in the output | The walkers fell off a cliff | Change the model or its settings. Longer isn’t enough |

- **The first steps** are thrown away, because the walkers are still looking for the hill. That’s called burn-in or warm-up.

<a id="lesson-8-4"></a>

### In medicine

A paper says: “4 chains, 10,000 iterations, 5,000 burn-in, all R-hat < 1.01.” Now you can read this! Four walkers, 10,000 steps each, the first half thrown away, and all four agree. Fine, go on to the results.

<a id="lesson-8-5"></a>

### Check yourself

**R-hat is 1.4. What do you do?**
- [ ] Report the result quickly — The walkers don’t agree!
- [x] Don’t use it, run it longer or check the model — Right.

**What does a good trace plot look like?**
- [x] Mixed lines, like a hairy caterpillar — Yes.
- [ ] Two lines far apart — That’s the bad one.

[↑ Back to the index](#index)

[← Ganymede](14-ganymede.md) · [All planets](README.md) · [Ceres →](16-ceres.md)
`;export{e as default};
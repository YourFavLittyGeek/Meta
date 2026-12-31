var e=`# Rimal: Special designs

*A desert world that we made up. Every dune is different, and so is every special design.*

[← Uranus](11-uranus.md) · [All planets](README.md) · [Callisto →](13-callisto.md)

<a id="index"></a>

**Index: 8 lessons**

1. **[Crossover and cluster trials](#lesson-1)**
   [Example 1: The same guests eat both](#lesson-1-1) · [Example 2: Whole buses, not single people](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[Three or more groups](#lesson-2)**
   [Example 1: Two new pizzas, one old one](#lesson-2-1) · [Example 2: Three ways out](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[Several results, one study](#lesson-3)**
   [Example 1: One friend talks three times](#lesson-3-1) · [Example 2: One hotel, four websites](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[Cumulative meta-analysis](#lesson-4)**
   [Example 1: Opinions, one after the other](#lesson-4-1) · [Example 2: Is the island still that sunny?](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[Trial sequential analysis](#lesson-5)**
   [Example 1: Looking into the oven too often](#lesson-5-1) · [Example 2: How many travellers do you need?](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[Fragility index](#lesson-6)**
   [Example 1: One person changes their mind](#lesson-6-1) · [Example 2: A result like a rock](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)
7. **[Dose-response](#lesson-7)**
   [Example 1: How much cheese is best?](#lesson-7-1) · [Example 2: Sun and sleep](#lesson-7-2) · [In short](#lesson-7-3) · [In medicine](#lesson-7-4) · [Check yourself](#lesson-7-5)
8. **[Individual patient data](#lesson-8)**
   [Example 1: The bill of every guest](#lesson-8-1) · [Example 2: Who should go to this hotel?](#lesson-8-2) · [In short](#lesson-8-3) · [In medicine](#lesson-8-4) · [Check yourself](#lesson-8-5)

---

<a id="lesson-1"></a>

## 1. Crossover and cluster trials

<a id="lesson-1-1"></a>

### Example 1: The same guests eat both

<!--board flow {"steps":[["Group 1: Tony’s pizza first","Week 1"],["A break","So that the taste is gone. This is called washout."],["Group 1: now Mario’s","Week 2. And group 2 did it the other way round."],["Compare inside each person","Did Ben like Tony’s or Mario’s more?"]]}-->

> **On the board**
>
> - **Group 1: Tony’s pizza first** Week 1
> - **A break** So that the taste is gone. This is called washout.
> - **Group 1: now Mario’s** Week 2. And group 2 did it the other way round.
> - **Compare inside each person** Did Ben like Tony’s or Mario’s more?

In a normal test, Ben eats at Tony’s and Lea eats at Mario’s. But Ben loves everything, and Lea is never happy!

So let everybody eat **both**, one after the other. Then you compare Ben with Ben. That’s a crossover trial (people cross over to the other group).

👉 **Go through the steps.** Why is there a break?

If week 1 still has an effect in week 2, everything gets mixed up. That’s called carry-over. **The break** is there to stop it. <!--s1-->

<a id="lesson-1-2"></a>

### Example 2: Whole buses, not single people

<!--board calc {"sum":"deff","slides":[["People in each bus",1,50,1,40],["How alike people in one bus are (ICC)",0,0.3,0.01,0.05],["All people",100,1000,10,400]]}-->

> **On the board**
>
> Sliders you can move:
>
> - People in each bus: 40
> - How alike people in one bus are (ICC): 0.05
> - All people: 400

You test two travel guides. But a guide talks to a whole bus! So you don’t toss a coin for each person, you toss it for each bus. That’s a cluster trial (a cluster is a group).

But people in one bus are alike: same weather, same lunch, same jokes. So 40 people in one bus don’t count like 40 separate people.

👉 **Make the buses bigger**, and watch how many people **really count**. <!--n deff-->

400 people in 10 buses count like only about 136. If you forget that, you’re much too sure.

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** some trials aren’t one person, one group, one time. You need to correct for that before you pool.

| If | It means | So you |
|---|---|---|
| Crossover | Each person is compared with themselves | Use the paired result, or only the first period |
| Crossover without a break | The first treatment may still work | Be careful, take the first period |
| Cluster, and the paper corrected for it | Fine | Use its corrected result |
| Cluster, not corrected | They act as if they had more people | Divide by the design effect (the program does it) |

- **What you need for clusters:** how big the groups are and the ICC (how alike people in one group are). If the paper doesn’t give the ICC, take one from a similar study, and say so.

<a id="lesson-1-4"></a>

### In medicine

A trial gives hand soap to 20 schools and nothing to 20 others. If one child gets the flu, the whole class gets it. So it’s a cluster trial. The paper says 4,000 children, but they count like maybe 600.

<a id="lesson-1-5"></a>

### Check yourself

**Why do you need a break in a crossover trial?**
- [x] So that the first treatment has stopped working — Right.
- [ ] So that people can go on holiday — Nice, but no.

**30 classes were randomised, 900 children. Can you count 900 single children?**
- [ ] Yes — Children in one class are alike.
- [x] No, they count like fewer — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. Three or more groups

<a id="lesson-2-1"></a>

### Example 1: Two new pizzas, one old one

<!--board table {"head":["Group","People","Happy"],"rows":[["New pizza A","30","24"],["New pizza B","30","21"],["Old pizza","30","16"]]}-->

> **On the board**
>
> | Group | People | Happy |
> | --- | --- | --- |
> | New pizza A | 30 | 24 |
> | New pizza B | 30 | 21 |
> | Old pizza | 30 | 16 |

Tony tests two new pizzas against the old one. Three groups, 90 people.

You want to know: are the new ones better? So you compare A with the old one, and B with the old one. Two rows in your forest plot!

But wait: **the 30 people with the old pizza** are in both rows. You’ve counted them twice. <!--r2-->

<a id="lesson-2-2"></a>

### Example 2: Three ways out

<!--board cards {"cards":[["Put the new ones together","A and B become one group: 45 of 60 happy. Then compare with 16 of 30."],["Share the old group","8 of 15 for A, 8 of 15 for B. Two rows, nobody counted twice. But the two rows are still a bit alike."],["Take only one","You only care about A? Then leave out B, and say so."]]}-->

> **On the board**
>
> - **Put the new ones together:** A and B become one group: 45 of 60 happy. Then compare with 16 of 30.
> - **Share the old group:** 8 of 15 for A, 8 of 15 for B. Two rows, nobody counted twice. But the two rows are still a bit alike.
> - **Take only one:** You only care about A? Then leave out B, and say so.

👉 **Tap the three ways.**

Which one is best? If A and B are nearly the same thing, **put them together**. It’s simple, and nobody is lost. <!--c0-->

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** in a trial with three groups, the same comparison group must not be counted twice.

| If | It means | So you |
|---|---|---|
| The new groups are alike (10 mg and 20 mg) | They answer the same question | Put them together |
| They’re different, and you want both | Two rows | Share the comparison group between them |
| Only one of them fits your question | The rest isn’t about you | Use only that one |
| You want to compare all of them | That’s a bigger question | Do a network meta-analysis (Ganymede) |

- **What you need:** the numbers of every group. For averages, the program can combine two groups into one mean and SD.

<a id="lesson-2-4"></a>

### In medicine

A trial has: drug 10 mg (100 people), drug 20 mg (100), placebo (100). If you put in both doses with the full placebo group, your meta-analysis has 400 people. But only 300 exist! So either 200 against 100, or two rows with 50 placebo people each.

<a id="lesson-2-5"></a>

### Check yourself

**You enter two rows from one trial, each with the full placebo group. What’s wrong?**
- [x] The placebo people are counted twice — Right.
- [ ] Nothing — Count the people again.

**The two doses are nearly the same. What’s easiest?**
- [x] Put them together into one group — Yes.
- [ ] Throw out the trial — No need for that.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. Several results, one study

<a id="lesson-3-1"></a>

### Example 1: One friend talks three times

<!--board forest {"rows":[["Ben, the pizza",2.6,1.6,3.6],["Ben, the dessert",2.4,1.4,3.4],["Ben, the music",2.8,1.8,3.8],["Lea",0.4,-0.6,1.4],["Tom",0.2,-0.8,1.2]],"min":-3,"max":5,"ticks":[-2,0,2,4],"left":"stay home","right":"go there","show":["diamond"],"model":"random","d":1,"tap":true}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Ben, the pizza | 2.6 | 1.6 | 3.6 |
> | Ben, the dessert | 2.4 | 1.4 | 3.4 |
> | Ben, the music | 2.8 | 1.8 | 3.8 |
> | Lea | 0.4 | -0.6 | 1.4 |
> | Tom | 0.2 | -0.8 | 1.2 |
>
> Left: stay home. Right: go there.

Is Tony’s good? **Ben** gives you three answers: pizza, dessert, music. **Lea and Tom** give one each. <!--r0 r1 r2 r3 r4-->

If you put all five in, Ben has three votes! And he’s in love with the place.

👉 **Take out two of Ben’s answers.** What happens to the diamond?

<a id="lesson-3-2"></a>

### Example 2: One hotel, four websites

You collect scores for a hotel in summer, autumn, winter and spring. And for five other hotels only one score each. The four scores of the first hotel are like brothers: they look alike. They don’t tell you four new things.

So either you choose one of them, or you use a method that knows they belong together.

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** results from the same people are alike, so they don’t count as separate studies.

| If | It means | So you |
|---|---|---|
| You need only one of them | The simplest way | Choose it by a rule in your plan |
| They’re about the same thing | You can make one of them | Take the average within the study first |
| You want to keep all | They belong together | Use a three-level model, or robust variance (RVE) |
| You ignore it | You’re too sure | Don’t |

- **Three levels** means: people, results inside a study, and studies. The program needs a column that says which results belong to which study.

<a id="lesson-3-4"></a>

### In medicine

A trial on depression reports three questionnaires, at two times. That’s six results from the same 80 patients. In your plan you wrote: “We take the Hamilton scale at 8 weeks.” So you take one, and nobody can say you picked the nicest.

<a id="lesson-3-5"></a>

### Check yourself

**One study gives you 5 results, the others give 1 each. What’s the danger?**
- [x] This study gets too many votes — Right.
- [ ] None, more is better — They’re all from the same people.

**What does a three-level model know?**
- [x] Which results come from the same study — Yes.
- [ ] Which study is the best — No.

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. Cumulative meta-analysis

<a id="lesson-4-1"></a>

### Example 1: Opinions, one after the other

<!--board forest {"rows":[["Monday",2.8,0.4,5.2],["Tuesday",1.2,-0.8,3.2],["Wednesday",1.6,0,3.2],["Thursday",1.3,0.1,2.5],["Friday",1.5,0.5,2.5],["Saturday",1.4,0.5,2.3]],"min":-3,"max":6,"ticks":[-2,0,2,4,6],"left":"worse","right":"better","show":["diamond"],"model":"fixed","cum":true,"d":1}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Monday | 2.8 | 0.4 | 5.2 |
> | Tuesday | 1.2 | -0.8 | 3.2 |
> | Wednesday | 1.6 | 0 | 3.2 |
> | Thursday | 1.3 | 0.1 | 2.5 |
> | Friday | 1.5 | 0.5 | 2.5 |
> | Saturday | 1.4 | 0.5 | 2.3 |
>
> Left: worse. Right: better.
>
> The app shows each row together with all rows before it.

Every day, one more friend tells you about the new pizzeria. After each day, you make up your mind again, with everything you’ve heard so far.

So every row is an average of **all days until then**. On **Monday**, you’re not sure at all. On **Saturday**, your line is short, and it hardly moves any more. <!--r0 r5-->

When did it get calm? From about **Thursday**, it hardly moves. That’s a good sign, but no proof: if all friends have the same blind spot, the answer is calm and wrong. <!--r3 r4 r5-->

<a id="lesson-4-2"></a>

### Example 2: Is the island still that sunny?

You do the same with travellers, sorted by year. In 2010 the average was 8 hours of sun. Each year, it goes down a bit. Now it’s 6.

So something changed over time! Maybe the weather. Or maybe the first ones to write were just the happiest.

<a id="lesson-4-3"></a>

### In short

- **What it tells you:** how the answer changed as more and more studies came in.

| If | It means | So you |
|---|---|---|
| The line gets short and stops moving | We’ve known the answer for a while | Ask if new trials are still needed |
| It keeps moving to one side | The effect changes with time | Find out why |
| The first studies were great, later ones weak | Very common | Don’t trust early wonders |

- **What you give it:** the same as always, plus an order. Usually the year.
- **How to read it:** each row isn’t a study. It’s the average up to that point!

<a id="lesson-4-4"></a>

### In medicine

A famous example: a drug that dissolves blood clots after a heart attack. Later, people put the trials in order and saw: it had been clear years before doctors started to use it. During that time, patients were still getting placebo in new trials.

<a id="lesson-4-5"></a>

### Check yourself

**What’s the third row in a cumulative plot?**
- [ ] The third study — That’s how it works in a normal forest plot.
- [x] The average of the first three studies — Right.

**After 8 studies, the line doesn’t change any more. What does it mean?**
- [x] More of the same trials will probably not change much — Yes. Other kinds of trials still could.
- [ ] The computer has stopped — No.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. Trial sequential analysis

<a id="lesson-5-1"></a>

### Example 1: Looking into the oven too often

<!--board plot {"x":[0,100],"y":[-4,4],"xn":"people asked so far, % of what you need","yn":"how clear it is (z)","at":20,"step":5,"lines":[{"name":"your result","pts":[[10,0.8],[20,2.2],[35,1.4],[50,2],[65,2.6],[80,2.9]]},{"name":"strict line","dash":true,"pts":[[10,4],[20,4],[35,3.5],[50,2.9],[65,2.5],[80,2.2],[100,2]]},{"name":"normal line","dash":true,"pts":[[0,1.96],[100,1.96]]}],"d":1}-->

> **On the board**
>
> A picture. Across: people asked so far, % of what you need. Up: how clear it is (z).
>
> - **your result:** (10, 0.8), (20, 2.2), (35, 1.4), (50, 2), (65, 2.6), (80, 2.9)
> - **strict line:** (10, 4), (20, 4), (35, 3.5), (50, 2.9), (65, 2.5), (80, 2.2), (100, 2)
> - **normal line:** (0, 1.96), (100, 1.96)

Every time you open the oven and shout “ready!”, you could be wrong. If you look ten times, you’ll shout too early at some point.

The same happens when you update a meta-analysis again and again. **The normal line** is the usual limit, p = 0.05. At 20%, your result jumps over it. Hurray? <!--l2 l0-->

👉 **Move on.** What happens at 35%?

It falls back. It was a false alarm! So at the beginning you need **a stricter line**. Later, when you have enough people, it comes down. <!--l1-->

<a id="lesson-5-2"></a>

### Example 2: How many travellers do you need?

Before you ask people about the island, you decide: I need 200 answers to be sure. After 40, all look happy. Do you book for your whole family?

No, 40 of 200 is only 20%. You’d need a really huge result to stop this early. That number, 200, has a name in this method: the required information size.

<a id="lesson-5-3"></a>

### In short

- **What it tells you:** if you have enough people to stop, or if it could still be a false alarm.

| If | It means | So you |
|---|---|---|
| The line crosses the strict limit | Clear, even with all the looking | The evidence is probably enough |
| It crosses only the normal limit | Could be a false alarm | Wait for more studies |
| It reaches the needed number of people without crossing | An effect as big as you hoped for is unlikely | More of the same trials may not help |
| Neither | We don’t know yet | More research is needed |

- **What you give it:** the smallest effect that matters, how sure you want to be, and how different the studies are.
- **When to use it:** as an extra, never as the main result. Experts disagree if it’s needed at all, and the result depends on what you put in. So decide that before.

<a id="lesson-5-4"></a>

### In medicine

Six small trials of a drug in intensive care: RR 0.80, p = 0.03. But together they have only 900 patients, and you’d need 4,000. The curve is over the normal line and under the strict one. So: a promising start, not a reason to change what every hospital does.

<a id="lesson-5-5"></a>

### Check yourself

**p = 0.04, but you have only 15% of the people you need. What do you say?**
- [ ] Proven — It could easily be a false alarm.
- [x] Promising, wait for more — Right.

**Why is the line stricter at the beginning?**
- [x] Early results jump a lot — Yes.
- [ ] Because old trials are worse — No, it’s about having few people.

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. Fragility index

<a id="lesson-6-1"></a>

### Example 1: One person changes their mind

<!--board people {"groups":[{"name":"Tony’s","n":30,"on":3},{"name":"Mario’s","n":30,"on":11}],"on":"stomach ache","off":"fine","show":["fisher"]}-->

> **On the board**
>
> - **Tony’s:** 3 of 30 stomach ache
> - **Mario’s:** 11 of 30 stomach ache

30 people ate at Tony’s, and 3 had a stomach ache. 30 ate at Mario’s, and 11 did. **p is below 0.05.** So Tony’s is safer? <!--fisher-->

But how solid is that?

👉 At Tony’s, **turn healthy guests into ill ones**, one by one. How many do you need until p goes above 0.05?

Just **one**! That’s the fragility index: how many people would have to change until the result is no longer significant. <!--g0 fisher-->

The rule is: you change people in the group with fewer events, and you use Fisher’s test (a test for yes or no that also works with few people). With another test you can get another number. The chi² test from Saturn would need two people here.

Fragile means easy to break, like a glass. That’s the name.

<a id="lesson-6-2"></a>

### Example 2: A result like a rock

<!--board people {"groups":[{"name":"Hotel with nets","n":100,"on":8},{"name":"Hotel without","n":100,"on":45}],"on":"mosquito bites","off":"fine","show":["fisher"]}-->

> **On the board**
>
> - **Hotel with nets:** 8 of 100 mosquito bites
> - **Hotel without:** 45 of 100 mosquito bites

100 guests in each hotel. 8 against 45 with bites.

👉 Try to break this one. **Change the guests** in the first hotel, until p is above 0.05.

That takes more than 20 people. This result is a rock.

<a id="lesson-6-3"></a>

### In short

- **What it tells you:** how many people would have to get another result until “significant” becomes “not significant”.

| If | It means | So you |
|---|---|---|
| 0 to 3 | Like a glass: a few people decide | Don’t build on it alone |
| A big number | Like a rock | Can trust it more |
| Smaller than the number of people who left the study | Those who left could change everything | Be very careful |

- **What you give it:** events and total for both groups. So it only works for yes or no outcomes.
- **Careful:** it says nothing about how big or important the effect is. And small trials are nearly always fragile. It’s mostly another way to say “p is close to 0.05”, so never judge a trial by it alone.

<a id="lesson-6-4"></a>

### In medicine

A trial of 400 patients: fewer deaths with the drug, p = 0.04. The fragility index is 2. And 15 patients were lost, nobody knows what happened to them. If just two of those died in the drug group, the headline is gone.

<a id="lesson-6-5"></a>

### Check yourself

**The fragility index is 1. What does it mean?**
- [x] One person with another result, and it’s no longer significant — Right.
- [ ] One person got better — No, it’s about how solid the result is.

**Index 3, but 20 people left the study. Good?**
- [ ] Yes, 3 is enough — Look at the 20!
- [x] No, those 20 could easily change it — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-7"></a>

## 7. Dose-response

<a id="lesson-7-1"></a>

### Example 1: How much cheese is best?

<!--board plot {"x":[0,400],"y":[0,10],"xn":"grams of cheese","yn":"how good it tastes","at":50,"step":10,"lines":[{"name":"taste","pts":[[0,2],[50,4.6],[100,6.8],[150,8.2],[200,8.9],[250,8.6],[300,7.2],[350,5.2],[400,3]]}],"unit":"","d":1}-->

> **On the board**
>
> A picture. Across: grams of cheese. Up: how good it tastes.
>
> - **taste:** (0, 2), (50, 4.6), (100, 6.8), (150, 8.2), (200, 8.9), (250, 8.6), (300, 7.2), (350, 5.2), (400, 3)

“Is cheese good on pizza?” is a boring question. Better: **how much** cheese?

👉 **Move the slider** and find the best amount.

First it gets better and better. Around 200 g it’s best. After that, it’s too much. So **the curve** tells you much more than “yes, cheese is good”. <!--l0-->

<a id="lesson-7-2"></a>

### Example 2: Sun and sleep

<!--board plot {"x":[0,8],"y":[0,60],"xn":"hours at the beach per day","yn":"sunburns in 100 people","at":1,"step":1,"lines":[{"name":"sunburns","pts":[[0,0],[1,1],[2,3],[3,7],[4,13],[5,21],[6,31],[7,43],[8,57]]}],"d":0}-->

> **On the board**
>
> A picture. Across: hours at the beach per day. Up: sunburns in 100 people.
>
> - **sunburns:** (0, 0), (1, 1), (2, 3), (3, 7), (4, 13), (5, 21), (6, 31), (7, 43), (8, 57)

One hour at the beach hardly matters. Every further hour makes it worse, and faster and faster.

👉 Where would **you** stop?

A line that isn’t straight says: the step from 1 to 2 hours isn’t the same as the step from 5 to 6.

<a id="lesson-7-3"></a>

### In short

- **What it tells you:** how the effect changes when the amount goes up.

| If | It means | So you |
|---|---|---|
| A straight line | Every step does the same | Say “for each extra cup…” |
| It rises and then gets flat | More doesn’t help any more | Stop there |
| U-shape or J-shape | Too little and too much are both bad | Look for the best amount |
| The ends of the curve are very wide | Few people took so much | Don’t trust the ends |

- **What you give it:** for each study at least three amounts, with people and events for each.
- **When to use it:** when many studies have several doses, for food, alcohol, exercise or drugs.

<a id="lesson-7-4"></a>

### In medicine

<!--board plot {"x":[0,8],"y":[0.6,1.3],"xn":"cups of coffee per day","yn":"risk compared with none","at":0,"step":1,"h":1,"lines":[{"name":"risk","pts":[[0,1],[1,0.92],[2,0.87],[3,0.84],[4,0.85],[5,0.88],[6,0.92],[7,0.97],[8,1.03]]}],"d":2}-->

> **On the board**
>
> A picture. Across: cups of coffee per day. Up: risk compared with none.
>
> - **risk:** (0, 1), (1, 0.92), (2, 0.87), (3, 0.84), (4, 0.85), (5, 0.88), (6, 0.92), (7, 0.97), (8, 1.03)

A made-up example that looks like real ones: coffee and the risk of dying.

👉 **Move along the cups.** Where’s the lowest point?

At about 3 cups. But remember Saturn: people chose their coffee themselves. So it’s a link, not proof.

<a id="lesson-7-5"></a>

### Check yourself

**The curve rises until 20 mg and is flat after that. What do you do?**
- [x] More than 20 mg doesn’t help more — Right.
- [ ] Give 100 mg to be safe — More side effects, no more benefit.

**At very high doses, the curve has a very wide band. Why?**
- [x] Few people took so much — Yes.
- [ ] High doses are always bad — We just don’t know much there.

[↑ Back to the index](#index)

---

<a id="lesson-8"></a>

## 8. Individual patient data

<a id="lesson-8-1"></a>

### Example 1: The bill of every guest

<!--board table {"head":["From Tony","You can see"],"rows":[["“Average bill: 14 €”","one number"],["The bill of every guest","who, when, what, how much"]]}-->

> **On the board**
>
> | From Tony | You can see |
> | --- | --- |
> | “Average bill: 14 €” | one number |
> | The bill of every guest | who, when, what, how much |

You ask Tony: do older guests spend more? He says: “The average bill is 14 euros.” That doesn’t help.

But if he gives you **every single bill**, with the age of the guest, you can find out. <!--r1-->

That’s the difference between a normal meta-analysis (it uses the averages from the papers) and one with individual patient data, IPD (it uses the list of every single patient).

<a id="lesson-8-2"></a>

### Example 2: Who should go to this hotel?

<!--board sort {"bins":["The average is enough","You need every single guest"],"items":[["Is this hotel good in general?",0],["Is it better for families than for couples?",1],["Do people who slept badly at home gain more?",1],["How many stars does it have?",0]]}-->

> **On the board**
>
> - **The average is enough:** Is this hotel good in general?; How many stars does it have?
> - **You need every single guest:** Is it better for families than for couples?; Do people who slept badly at home gain more?

👉 For which question do you need the list of every guest?

Questions with “**who** gains more?” need single people. Remember the trap from Neptune: with averages, you only learn about groups. <!--b1-->

<a id="lesson-8-3"></a>

### In short

- **What it tells you:** with the data of every single patient, you can find out who gains most.

| If | It means | So you |
|---|---|---|
| “Does it work on average?” | The papers are enough | Do a normal meta-analysis |
| “Who gains more?” | You need single patients | Look for an IPD meta-analysis |
| Only half of the teams shared their data | The others may be different | Check if they are |
| The patients were thrown into one big pot | Wrong! | Patients must stay in their trial |

- **Good and bad:** done well, it can answer the most. But bad trials stay bad, and it takes years. You must ask every team and protect the privacy of the patients.

<a id="lesson-8-4"></a>

### In medicine

Ten trials of a drug against high blood pressure. The averages say: it helps. The teams share the data of 12,000 patients, without names. Now you can see: people above 70 gain just as much as younger ones. No paper alone could show that.

<a id="lesson-8-5"></a>

### Check yourself

**What does IPD give you that papers don’t?**
- [x] You can see who gains more — Right.
- [ ] More trials — Often even fewer, because not everybody shares.

**You have the data of all patients. Can you mix them as if it was one big trial?**
- [ ] Yes, that’s simple — Then you compare people from different trials.
- [x] No, each patient stays in their own trial — Yes.

[↑ Back to the index](#index)

[← Uranus](11-uranus.md) · [All planets](README.md) · [Callisto →](13-callisto.md)
`;export{e as default};
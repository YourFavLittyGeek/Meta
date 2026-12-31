var e=`# Callisto: Tests and predictions

*Covered in craters. Every mark is a clue, but not every clue is right.*

[← Rimal](12-rimal.md) · [All planets](README.md) · [Ganymede →](14-ganymede.md)

<a id="index"></a>

**Index: 6 lessons**

1. **[Sensitivity and specificity](#lesson-1)**
   [Example 1: The smoke alarm](#lesson-1-1) · [Example 2: The airport](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[What a positive test means](#lesson-2)**
   [Example 1: The pizza tester](#lesson-2-1) · [Example 2: The lost child](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[Moving the cut-off](#lesson-3)**
   [Example 1: When is it too spicy?](#lesson-3-1) · [Example 2: Is it warm enough to swim?](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[Paired forest and ROC plot](#lesson-4)**
   [Example 1: Drawing the alarm](#lesson-4-1) · [Example 2: One number for the whole curve](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[Prognostic factors](#lesson-5)**
   [Example 1: Who will still be there at midnight?](#lesson-5-1) · [Example 2: Factor or treatment effect?](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[Prediction models](#lesson-6)**
   [Example 1: Will the table be free?](#lesson-6-1) · [Example 2: Two questions for the weather app](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)

---

<a id="lesson-1"></a>

## 1. Sensitivity and specificity

<a id="lesson-1-1"></a>

### Example 1: The smoke alarm

<!--board cutoff {"well":[30,9],"sick":[60,12],"cut":45,"min":0,"max":100,"names":["Just cooking","Real fire"]}-->

> **On the board**
>
> Two hills, **Just cooking** and **Real fire**, with a line between them that you can move.

Tony has a smoke alarm. On the left: smoke from **cooking**. On the right: smoke from **a real fire**. The alarm rings when there’s more smoke than **the line**. <!--well sick cut-->

Two questions. First: when there’s really a fire, how often does it ring? That’s **the sensitivity**. <!--sens-->

Second: when nothing burns, how often does it stay quiet? That’s **the specificity**. <!--spec-->

👉 **Move the line** to the left, so that it rings earlier. What happens to both numbers?

You find every fire now. But it also rings for every pizza! You can’t have both at 100%, unless the two hills are far apart.

<a id="lesson-1-2"></a>

### Example 2: The airport

<!--board table {"head":["","Has a bottle in the bag","No bottle"],"rows":[["It beeps","45","30"],["It’s quiet","5","120"]]}-->

> **On the board**
>
> |  | Has a bottle in the bag | No bottle |
> | --- | --- | --- |
> | It beeps | 45 | 30 |
> | It’s quiet | 5 | 120 |

200 bags go through the scanner. 50 have a bottle in them, and 150 don’t.

Of the **50 with a bottle**, it finds 45. So the sensitivity is 90%. Read down the column! <!--c1-->

Of the **150 without one**, it leaves 120 alone. So the specificity is 80%. <!--c2-->

And **30 people** have to open their bag for nothing. <!--r0c2-->

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** sensitivity: how many of the ill does the test find? Specificity: how many of the healthy does it leave alone?

| If | It means | So you |
|---|---|---|
| High sensitivity | It misses hardly anybody | A **negative** test makes the illness less likely |
| Low sensitivity | It misses many | Don’t relax after a negative test |
| High specificity | Few false alarms among the healthy | A **positive** test makes the illness more likely. How likely? Next lesson |
| Low specificity | Many false alarms | Check again with another test |

- **What you give it:** four numbers: ill and positive, ill and negative, healthy and positive, healthy and negative.
- **The names:** sensitive is somebody who notices everything. Specific is somebody who only reacts to one special thing.

<a id="lesson-1-4"></a>

### In medicine

A quick flu test: sensitivity 60%, specificity 98%. In the flu season, 30 of 100 coughing patients may have it. Then a positive test is right in about 93 of 100. In summer, only 1 of 100 has it. Then the same positive test is right in only about 23 of 100!

And a negative test? It misses 4 of 10 people with the flu. So in the flu season, it doesn’t calm you much.

<a id="lesson-1-5"></a>

### Check yourself

**100 ill people, and the test finds 95. What’s that?**
- [x] The sensitivity, 95% — Right.
- [ ] The specificity — That’s about the healthy ones.

**You want to be sure that nobody with a dangerous illness is missed. What must be high?**
- [x] Sensitivity — Yes.
- [ ] Specificity — That one avoids false alarms.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. What a positive test means

<a id="lesson-2-1"></a>

### Example 1: The pizza tester

<!--board calc {"sum":"ppv","slides":[["How many are really bad",0.1,50,0.1,2,"%"],["Sensitivity",50,100,1,90,"%"],["Specificity",50,100,1,90,"%"]]}-->

> **On the board**
>
> Sliders you can move:
>
> - How many are really bad: 2%
> - Sensitivity: 90%
> - Specificity: 90%

Tony has a machine that finds bad pizzas. It’s 90% right, for good and for bad ones. It beeps! So this pizza is bad with 90%?

No! Tony is a good cook, only 2 of 100 pizzas are bad. Think of 1,000 pizzas. 20 are bad, and the machine finds 18 of them. <!--tp-->

But 980 are good, and 10% of those beep for nothing. That’s **98 false alarms**! So when it beeps, the pizza is really bad in only **about 16%**. <!--fp ppv-->

👉 Now go to a terrible restaurant: **move the first slider to 50%.** What does a beep mean there?

<a id="lesson-2-2"></a>

### Example 2: The lost child

A camera at the beach says: “That’s the lost child!” On an empty beach, you run there at once. On a beach with 5,000 children, you look twice.

The same camera, the same beep. What changed is how rare the thing is that you’re looking for.

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** what a positive or negative test means for **you**. It depends on how common the illness is.

| If | It means | So you |
|---|---|---|
| The illness is rare | Most positive tests are false alarms | Don’t panic, test again |
| The illness is common here | A positive test is probably right | Take it seriously |
| You read sensitivity 95% | That’s NOT the chance that you’re ill | Ask for the predictive value |

- **The names:** positive predictive value, PPV: a positive test, how often really ill? Negative predictive value, NPV: a negative test, how often really healthy?
- **Likelihood ratios** say the same in another way. Above 10, a positive test tells you a lot. Below 0.1, a negative test tells you a lot. Close to 1, the test tells you nothing.

<a id="lesson-2-4"></a>

### In medicine

<!--board calc {"sum":"ppv","slides":[["How many people have it",0.1,50,0.1,1,"%"],["Sensitivity",50,100,1,90,"%"],["Specificity",50,100,1,91,"%"]]}-->

> **On the board**
>
> Sliders you can move:
>
> - How many people have it: 1%
> - Sensitivity: 90%
> - Specificity: 91%

A screening test (a test for people who feel healthy) for a cancer. 1 in 100 has it.

👉 A friend calls you: “My test is positive!” **Look at the last number.** What do you tell them?

Only about 9 of 100 people with a positive test really have it. So: “Do the second test, and breathe. Most likely it’s a false alarm.”

<a id="lesson-2-5"></a>

### Check yourself

**The test is 95% sensitive, and you’re positive. Is your chance of being ill 95%?**
- [ ] Yes — That’s how many ill people it finds.
- [x] No, it depends on how common the illness is — Right.

**In which place does a positive test mean most?**
- [ ] In the whole town, nobody feels ill — There, most are false alarms.
- [x] In a clinic where half of the people are ill — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. Moving the cut-off

<a id="lesson-3-1"></a>

### Example 1: When is it too spicy?

<!--board cutoff {"well":[35,10],"sick":[60,10],"cut":47,"min":0,"max":100,"names":["Guests are happy","Guests cry"]}-->

> **On the board**
>
> Two hills, **Guests are happy** and **Guests cry**, with a line between them that you can move.

Tony measures how spicy his sauces are, from 0 to 100. From which number on does he put a warning on the menu?

👉 **Move the line.** Try 30, and then 65.

At 30, nobody cries without a warning, but nearly everything has one. At 65, hardly any warnings, but **many people cry**. <!--fn fp-->

There’s no perfect place. It depends on what’s worse for you.

<a id="lesson-3-2"></a>

### Example 2: Is it warm enough to swim?

<!--board sort {"bins":["Set it low: miss nobody","Set it high: no false alarms"],"items":[["Alarm for sharks",0,"Right! Better once too often."],["Alarm that stops all trains",1,"Right. A false alarm is very expensive here."],["Finding a dangerous illness early",0],["Test before a big, risky operation",1]]}-->

> **On the board**
>
> - **Set it low: miss nobody:** Alarm for sharks; Finding a dangerous illness early
> - **Set it high: no false alarms:** Alarm that stops all trains; Test before a big, risky operation

👉 For each one: is it worse to miss something, or to shout for nothing?

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** the cut-off (the number from which a test counts as positive) decides how many you miss and how many false alarms you get.

| If | It means | So you |
|---|---|---|
| The cut-off is low | You find nearly all, with many false alarms | Good for a first check |
| The cut-off is high | Few false alarms, but you miss some | Good before a risky treatment |
| Studies use different cut-offs | You can’t just average them | Use a method that knows this (next lesson) |
| The best cut-off was chosen after seeing the data | It looks better than it is | Test it in new people |

<a id="lesson-3-4"></a>

### In medicine

<!--board cutoff {"well":[95,10],"sick":[150,28],"cut":126,"min":60,"max":230,"names":["No diabetes","Diabetes"]}-->

> **On the board**
>
> Two hills, **No diabetes** and **Diabetes**, with a line between them that you can move.

Blood sugar in the morning. From **126 mg/dl** on, doctors think of diabetes, and usually test a second time. (The two hills here are made up.) <!--cut-->

👉 **Move it to 110.** More people with diabetes are found, but some healthy people get a scary call.

Somebody had to choose that number. It didn’t fall from the sky.

<a id="lesson-3-5"></a>

### Check yourself

**You lower the cut-off. What happens?**
- [x] You find more ill people and get more false alarms — Right.
- [ ] Everything gets better — You always pay for it on the other side.

**Study A uses 10 as cut-off, study B uses 20. Can you simply average the sensitivity?**
- [ ] Yes — They measure different things.
- [x] No, the cut-offs differ — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. Paired forest and ROC plot

<a id="lesson-4-1"></a>

### Example 1: Drawing the alarm

<!--board cutoff {"well":[30,9],"sick":[55,12],"cut":42,"min":0,"max":100,"roc":true,"names":["Cooking","Fire"]}-->

> **On the board**
>
> Two hills, **Cooking** and **Fire**, with a line between them that you can move.

Remember the smoke alarm? Every place of the line gives you two numbers. Now draw them all: how many **fires** it finds going up, how many **false alarms** going to the right. That’s **the curve**. <!--roc-->

👉 **Move the line** and watch the dot walk along the curve.

The best place is the top left corner: all fires, no false alarms. **The dashed line** is tossing a coin. So the more the curve bends to the corner, the better the alarm. <!--roc-->

The name is funny. ROC means “receiver operating characteristic”. It comes from the time of the Second World War, when people at radar screens had to decide: plane or bird?

<a id="lesson-4-2"></a>

### Example 2: One number for the whole curve

<!--board scale {"name":"Area under the curve (AUC)","min":0.5,"max":1,"step":0.01,"v":0.75,"d":2,"zones":[[0.6,"like a coin","The test is nearly useless."],[0.7,"weak","A bit better than guessing."],[0.8,"okay","Useful together with other things."],[0.9,"good","It separates the two groups well."],[1,"excellent","Nearly perfect. Check if it’s too good to be true."]]}-->

> **On the board**
>
> | Area under the curve (AUC) |  | What it means |
> | --- | --- | --- |
> | 0.5 to 0.6 | like a coin | The test is nearly useless. |
> | 0.6 to 0.7 | weak | A bit better than guessing. |
> | 0.7 to 0.8 | okay | Useful together with other things. |
> | 0.8 to 0.9 | good | It separates the two groups well. |
> | 0.9 to 1 | excellent | Nearly perfect. Check if it’s too good to be true. |

You compare two apps that tell if a hotel photo is fake. For each one, you take the area under the curve.

👉 **Move the slider** and see how to read it.

AUC 0.80 means: take one fake and one real photo. In 80 of 100 cases, the app is more suspicious of the fake one.

<a id="lesson-4-3"></a>

### In short

- **What they tell you:** the paired forest plot shows the sensitivity and specificity of every study. The ROC plot shows both in one picture.

| If | It means | So you |
|---|---|---|
| The dots are close to the top left | A good test | It finds the ill, with few false alarms |
| The dots are on the diagonal | Like a coin | Don’t use it |
| The dots lie along a curve | The studies may have used different cut-offs | Use the summary curve (HSROC), not one average |
| A small ring around the summary dot | We’re quite sure | Trust it more |

- **How it’s pooled:** sensitivity and specificity are pooled **together** (bivariate model), because they belong together: with another cut-off, one goes up and the other goes down.

<a id="lesson-4-4"></a>

### In medicine

<!--board plot {"x":[0,100],"y":[0,100],"xn":"false alarms, %","yn":"ill people found, %","pts":[[8,72,9],[12,80,12],[15,84,8],[20,88,14],[28,93,7],[10,78,10],[18,86,9]],"lines":[{"name":"summary curve","pts":[[2,45],[5,65],[10,78],[15,84],[20,88],[30,93],[50,97],[100,100]]}],"diagonal":true}-->

> **On the board**
>
> A picture. Across: false alarms, %. Up: ill people found, %.
>
> - **summary curve:** (2, 45), (5, 65), (10, 78), (15, 84), (20, 88), (30, 93), (50, 97), (100, 100)
> - **Dots:** (8, 72), (12, 80), (15, 84), (20, 88), (28, 93), (10, 78), (18, 86)

Seven studies of a blood test. Every dot is one study. They lie along **a curve**, close to the top left. <!--l0 pts-->

So the test looks good. The dots may differ because the labs used other cut-offs. But other patients or weaker studies can do that, too, so look it up in the papers.

<a id="lesson-4-5"></a>

### Check yourself

**Where’s the best place in a ROC plot?**
- [x] Top left — Right.
- [ ] Bottom right — That would be all false alarms and nobody found.

**AUC = 0.52. What do you think?**
- [ ] 52% is more than half, good — A coin gives 0.50!
- [x] Nearly useless — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. Prognostic factors

<a id="lesson-5-1"></a>

### Example 1: Who will still be there at midnight?

<!--board bars {"bars":[["Guests with kids",10],["Guests without kids",45]],"unit":"%","max":60,"title":"Still at Tony’s at midnight"}-->

> **On the board: Still at Tony’s at midnight**
>
> |  | % |
> | --- | --- |
> | Guests with kids | 10 |
> | Guests without kids | 45 |

Tony looks at a table at 8 o’clock and knows who’ll stay until midnight. How? **People with kids** go home early. <!--b0-->

Something that tells you about the future is called a prognostic factor. It doesn’t have to be the reason. It just helps you to guess.

<a id="lesson-5-2"></a>

### Example 2: Factor or treatment effect?

<!--board sort {"bins":["Tells what will happen","Tells who gains from something"],"items":[["Dark clouds in the morning: rain later",0],["People with a car love the hotel outside town, others hate it",1,"Right. It’s about whom it suits."],["Old suitcases break more often",0],["Families gain more from the kids’ club",1]]}-->

> **On the board**
>
> - **Tells what will happen:** Dark clouds in the morning: rain later; Old suitcases break more often
> - **Tells who gains from something:** People with a car love the hotel outside town, others hate it; Families gain more from the kids’ club

Two things that sound alike.

👉 Which ones only tell the future, and which ones tell **who gains** from something?

The first is prognostic, the second is predictive (some say effect modifier). Doctors mix them up all the time.

<a id="lesson-5-3"></a>

### In short

- **What it tells you:** a prognostic factor tells who will probably do better or worse, whatever you do.

| If | It means | So you |
|---|---|---|
| HR 2 for smokers | Their hazard is twice as high | Watch them more closely, and ask how big the risk really is |
| The result isn’t adjusted | It could just be another name for age | Look for the adjusted one |
| Only significant factors are reported | The others are hidden | The pooled result is too good |

- **How to judge the studies:** with QUIPS (you know it from Pluto).
- **Careful:** a factor isn’t a cause. White hair predicts heart attacks, but dyeing it doesn’t help.

<a id="lesson-5-4"></a>

### In medicine

“Patients with a high value of X after surgery die more often, adjusted HR 1.6 (1.3 to 2.0).” So X helps you to see who’s in danger. Would lowering X help? This study can’t tell you.

<a id="lesson-5-5"></a>

### Check yourself

**White hair goes with more heart attacks. Should people dye their hair?**
- [x] No, it’s a sign, not a cause — Right.
- [ ] Yes — Ha! Their heart won’t notice.

**Which result do you want in your meta-analysis?**
- [ ] The unadjusted one — It could just be age.
- [x] The adjusted one — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. Prediction models

<a id="lesson-6-1"></a>

### Example 1: Will the table be free?

<!--board flow {"steps":[["Friday?","+3 points"],["Football on TV?","+2 points"],["Rain?","−1 point"],["Together: 4 points","70% chance that Tony’s is full"]]}-->

> **On the board**
>
> - **Friday?** +3 points
> - **Football on TV?** +2 points
> - **Rain?** −1 point
> - **Together: 4 points** 70% chance that Tony’s is full

You put three facts together, and out comes a chance. That’s a prediction model (a small recipe that turns facts into a chance).

👉 **Tap through the recipe.**

A weather app is one, too. And two questions tell you if it’s any good.

<a id="lesson-6-2"></a>

### Example 2: Two questions for the weather app

<!--board plot {"x":[0,100],"y":[0,100],"xn":"the app says, %","yn":"it really rained, %","pts":[[10,4],[30,16],[50,31],[70,49],[90,70]],"diagonal":true}-->

> **On the board**
>
> A picture. Across: the app says, %. Up: it really rained, %.
>
> - **Dots:** (10, 4), (30, 16), (50, 31), (70, 49), (90, 70)

First question: does it say a higher number on days when it rains? That’s discrimination (telling two things apart). It’s measured with the C-statistic, which is like the AUC.

Second: if it says 70%, does it rain on 70 of 100 such days? That’s calibration. Here, **every dot is below the line**: it says 70%, and it only rains on 49%. This app is a pessimist! <!--pts diagonal-->

<a id="lesson-6-3"></a>

### In short

- **What it tells you:** if a model can tell people apart, and if its numbers are honest.

| If | It means | So you |
|---|---|---|
| C-statistic near 0.5 | Like a coin | Don’t use it |
| C-statistic 0.7 to 0.8 | Okay, often useful | Look at calibration, too |
| Observed / expected (O/E) = 1 | The numbers are honest | Good |
| O/E below 1 | It promises more events than really come | It frightens people |
| Tested only where it was built | It looks better than it is | Wait for a test in other places |

- **What a meta-analysis does here:** it puts together how well the **same** model worked in many places.
- **How to judge the studies:** with PROBAST.

<a id="lesson-6-4"></a>

### In medicine

A score tells you the chance of a heart attack in 10 years. It was made in America, 30 years ago. In your country today, it says 12%, but only 7% have one. It still puts people in the right order, but its numbers are too high. So it must be adjusted before you use it.

<a id="lesson-6-5"></a>

### Check yourself

**The model says 20%, and it happens to 20 of 100 such people. What’s good here?**
- [x] The calibration — Right, its numbers are honest.
- [ ] The discrimination — That’s about telling people apart.

**A model was tested only on the patients it was made from. Do you trust it?**
- [ ] Yes, it had 0.92 — It knows these patients by heart!
- [x] Not yet, it must work in new patients — Yes.

[↑ Back to the index](#index)

[← Rimal](12-rimal.md) · [All planets](README.md) · [Ganymede →](14-ganymede.md)
`;export{e as default};
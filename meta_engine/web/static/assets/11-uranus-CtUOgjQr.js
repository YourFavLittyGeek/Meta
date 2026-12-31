var e=`# Uranus: The missing studies

*Only one spacecraft has ever come here. Much is still missing.*

[← Neptune](10-neptune.md) · [All planets](README.md) · [Rimal →](12-rimal.md)

<a id="index"></a>

**Index: 9 lessons**

1. **[Publication bias](#lesson-1)**
   [Example 1: The quiet friends](#lesson-1-1) · [Example 2: Sara’s holiday photos](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[Funnel plot](#lesson-2)**
   [Example 1: Small tables jump](#lesson-2-1) · [Example 2: How sunny is the island?](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[Contour funnel plot](#lesson-3)**
   [Example 1: Where is the gap?](#lesson-3-1) · [Example 2: A gap in the wrong place](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[Egger, Begg, Peters, Harbord](#lesson-4)**
   [Example 1: Tony’s tables, once more](#lesson-4-1) · [Example 2: The sunny island, you read it](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[Trim and fill](#lesson-5)**
   [Example 1: Inviting the quiet tables](#lesson-5-1) · [Example 2: The twins aren’t real](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[p-curve](#lesson-6)**
   [Example 1: The boy who’s always 18](#lesson-6-1) · [Example 2: How it should look](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)
7. **[Selection models](#lesson-7)**
   [Example 1: The strict door](#lesson-7-1) · [Example 2: How strict is the door?](#lesson-7-2) · [In short](#lesson-7-3) · [In medicine](#lesson-7-4) · [Check yourself](#lesson-7-5)
8. **[Other lopsided funnels](#lesson-8)**
   [Example 1: Small tables that are just different](#lesson-8-1) · [Example 2: Why could it be lopsided?](#lesson-8-2) · [In short](#lesson-8-3) · [In medicine](#lesson-8-4) · [Check yourself](#lesson-8-5)
9. **[ROB-ME](#lesson-9)**
   [Example 1: Who should be on the list?](#lesson-9-1) · [Example 2: Three questions](#lesson-9-2) · [In short](#lesson-9-3) · [In medicine](#lesson-9-4) · [Check yourself](#lesson-9-5)

---

<a id="lesson-1"></a>

## 1. Publication bias

<a id="lesson-1-1"></a>

### Example 1: The quiet friends

<!--board faces {"tap":"ask","groups":[{"name":"Tony’s Pizza","v":[5,2,1,5,3,2,4,1,5,2],"quiet":[1,2,4,5,7,9]}]}-->

> **On the board**
>
> - **Tony’s Pizza**, stars: 5, 5, 4, 5. Quiet at first: 2, 1, 3, 2, 1, 2

Ten friends ate at Tony’s. **Four of them** wrote a review. **The average** (add all the stars, divide by the number of reviews) is 4.8 out of 5. Great place, right? <!--loud avg-->

But **six friends** wrote nothing. <!--quiet-->

👉 Let’s ask them. **Tap each one.**

Now you’ve heard everybody. **The average** is only 3 stars! <!--avg-->

Nobody lied. **The unhappy ones** just stayed quiet. That’s the whole problem. <!--quiet-->

<a id="lesson-1-2"></a>

### Example 2: Sara’s holiday photos

<!--board cards {"cards":[["Day 1 📷","Sun! She sent a photo.","good"],["Day 2","Rain. No photo.","bad"],["Day 3","Rain. No photo.","bad"],["Day 4 📷","Sun! She sent a photo.","good"],["Day 5","Rain. No photo.","bad"],["Day 6","Rain. No photo.","bad"],["Day 7 📷","Sun! She sent a photo.","good"],["Day 8","Rain. No photo.","bad"]],"open":[0,3,6]}-->

> **On the board**
>
> - **Day 1 📷:** Sun! She sent a photo.
> - **Day 2:** Rain. No photo.
> - **Day 3:** Rain. No photo.
> - **Day 4 📷:** Sun! She sent a photo.
> - **Day 5:** Rain. No photo.
> - **Day 6:** Rain. No photo.
> - **Day 7 📷:** Sun! She sent a photo.
> - **Day 8:** Rain. No photo.

Sara is on an island for 8 days. She sends you **three photos**. Sun, sun, sun! <!--c0 c3 c6-->

What about the other days? Guess first.

👉 Then **tap the days without a photo**.

Rain, on **all five**. Nobody sends a photo of rain. The bad days stay quiet, just like the unhappy friends. <!--c1 c2 c4 c5 c7-->

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** publication bias means good results get printed, and boring or bad ones often don’t. So what you find looks better than the truth.

| If | It means | So you |
|---|---|---|
| You only read published papers | You mostly hear the happy ones | Search registries and grey literature, too |
| Registered trials never gave a result | Somebody may be quiet | Note how many, and which |
| Your result looks very good | It may be too good | Check with a funnel plot, next lesson |

- **Missing means whole studies**, usually unpublished ones. It doesn’t mean missing patients or empty cells in your table. Those are another problem (see “Missing numbers” on Europa).

<a id="lesson-1-4"></a>

### In medicine

<!--board people {"groups":[{"name":"Trials with a good result","n":20,"on":18},{"name":"Trials with a boring result","n":20,"on":8}],"on":"published","off":"in a drawer","still":true}-->

> **On the board**
>
> - **Trials with a good result:** 18 of 20 published
> - **Trials with a boring result:** 8 of 20 published

Imagine 40 trials of a new painkiller, 20 with a good result and 20 where it did nothing.

Of the good ones, **18 get published**. Of the boring ones, only 8. (The numbers are made up, but the pattern is real.) <!--g0 g1-->

So you find 26 papers, and 18 say “it works”. Really, it was half and half. That’s how a weak drug can look strong.

<a id="lesson-1-5"></a>

### Check yourself

**What’s missing in publication bias?**
- [ ] Some patients in a trial — That’s missing data, another problem.
- [ ] A number in a table — Also something else.
- [x] Whole studies that nobody published — Right.

**Why do boring results stay in the drawer?**
- [x] Writers and journals like exciting results — Yes.
- [ ] They’re forbidden — No, just not popular.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. Funnel plot

<a id="lesson-2-1"></a>

### Example 1: Small tables jump

<!--board faces {"tap":"angry","groups":[{"name":"Table of 4","v":[4,4,4,4]},{"name":"Table of 20","v":[4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4]}]}-->

> **On the board**
>
> - **Table of 4**, stars: 4, 4, 4, 4
> - **Table of 20**, stars: 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4

On the internet you can’t ask the quiet friends. So how do you **notice** that somebody is missing? There’s a trick, and it’s about table size.

Here are two tables at Tony’s. Everybody gave 4 stars. <!--g0 g1-->

👉 Now make **one** person angry at the small table, then one at the big table.

**The small table** jumps, one person is enough. **The big table** stays calm. So you trust the big one more. <!--g0 g1-->

<!--board funnel {"pts": [[3.15, 0.14], [3.04, 0.17], [3.26, 0.2], [2.98, 0.24], [3.38, 0.29], [2.99, 0.34], [3.6, 0.43], [3.88, 0.5], [3.72, 0.6], [4.2, 0.67], [3.72, 0.74], [4.38, 0.84], [4.24, 0.94]], "min": 0.8, "max": 5.2, "mid": 3.12, "top": 1.05, "ticks": [1, 2, 3, 4, 5], "left": "Bad pizza", "right": "Great pizza", "big": "Big tables", "small": "Small tables", "dot": "one table","show":["mean"],"ask":"gap"}-->

> **On the board**
>
> A funnel plot with 13 dots. Left: Bad pizza. Right: Great pizza.

Now put all tables on one board. Every dot is one table. **Big tables** go up high, because we trust them. **Small tables** go down low, because they jump. <!--bigs smalls-->

Small tables should jump to **both** sides: some too happy, some too angry. Do they?

👉 **Tap the place where dots are missing.**

Yes, **there**! Small tables that had a bad evening. They’re the quiet friends from before. <!--gap-->

<!--board funnel {"pts": [[3.15, 0.14], [3.04, 0.17], [3.26, 0.2], [2.98, 0.24], [3.38, 0.29], [2.99, 0.34], [3.6, 0.43], [3.88, 0.5], [3.72, 0.6], [4.2, 0.67], [3.72, 0.74], [4.38, 0.84], [4.24, 0.94]], "min": 0.8, "max": 5.2, "mid": 3.12, "top": 1.05, "ticks": [1, 2, 3, 4, 5], "left": "Bad pizza", "right": "Great pizza", "big": "Big tables", "small": "Small tables", "dot": "one table","show":["mean","funnel"],"quiet":[[2.53, 0.54], [2.56, 0.62], [2.04, 0.72], [2.57, 0.79], [2.0, 0.86], [2.16, 0.96]],"call":"Ask the quiet tables"}-->

> **On the board**
>
> A funnel plot with 13 dots. Left: Bad pizza. Right: Great pizza. 6 more were quiet.

👉 Let’s ask them. **Press the button** and watch the average.

Now look at **the shape**: thin at the top, wide at the bottom. It’s like a funnel (the thing you use to pour oil into a bottle), upside down. That’s where the name comes from. <!--funnel-->

<a id="lesson-2-2"></a>

### Example 2: How sunny is the island?

<!--board funnel {"pts": [[5.13, 0.42], [5.59, 0.48], [5.19, 0.57], [5.85, 0.69], [4.73, 0.81], [5.79, 0.99], [6.98, 1.2], [6.57, 1.41], [8.0, 1.59], [7.28, 1.8], [8.52, 2.01], [7.55, 2.25]], "min": -0.2, "max": 10.6, "mid": 5.3, "top": 2.6, "ticks": [0, 2, 4, 6, 8, 10], "left": "Little sun", "right": "Lots of sun", "big": "Long trips", "small": "Short trips", "dot": "one traveller","show":["mean"],"ask":"gap"}-->

> **On the board**
>
> A funnel plot with 12 dots. Left: Little sun. Right: Lots of sun.

You want to go to Sara’s island. Twelve travellers tell you how many hours of sun they had. Every dot is one traveller. **The average** is 6.4 hours. Wow, let’s book! <!--mean dots-->

Wait. **Up here** are people who stayed for weeks. Their number is calm. **Down here** are weekend trips. They can be all sun or all rain. <!--bigs smalls-->

👉 You know what to look for. **Tap the place where travellers are missing.**

Right! **Short trips with rain.** Those people came home and didn’t want to talk about it. <!--gap-->

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** the funnel plot shows if small studies are missing on one side.

| If | It means | So you |
|---|---|---|
| Dots on both sides, like an upside-down funnel | No sign of a problem. That’s no proof | Go on, and still compare with the registries |
| A gap at the bottom on one side | Small studies may be missing there | Be careful, and run a test |
| Fewer than about 10 dots | Hard to see any shape | Be very careful with it |

- **What you give it:** for each study, the effect and its standard error (how much it could jump by luck).
- **How to read it:** left and right is the result. High is a precise study, low is a shaky one.
- **Careful:** a crooked funnel doesn’t always mean missing studies. You’ll see why in lesson 8.

<a id="lesson-2-4"></a>

### In medicine

<!--board funnel {"pts": [[0.23, 0.17], [0.03, 0.2], [0.2, 0.24], [-0.08, 0.29], [0.45, 0.33], [0.27, 0.39], [-0.08, 0.46], [0.89, 0.57], [1.23, 0.68], [0.85, 0.78], [1.45, 0.87], [1.3, 0.96], [1.96, 1.06], [1.45, 1.19]], "min": -2.6, "max": 2.9, "mid": 0.15, "top": 1.32, "ticks": [-2, -1, 0, 1, 2], "left": "Placebo better", "right": "Drug better", "big": "Many patients", "small": "Few patients", "dot": "one trial","show":["mean"],"ask":"gap"}-->

> **On the board**
>
> A funnel plot with 14 dots. Left: Placebo better. Right: Drug better.

14 trials of a painkiller. **To the right**, the drug worked better. The plain average (every trial counts the same) says: 0.7 points less pain than with placebo. <!--right mean-->

👉 Do you believe it? **Tap the place that worries you.**

**Small trials where the drug didn’t help** may be missing. So the real effect is maybe much smaller. <!--gap-->

A real meta-analysis gives the big trials more weight. Then the answer is only about 0.25 points. See how much the small trials pushed the plain average?

<a id="lesson-2-5"></a>

### Check yourself

**Where are the small studies in a funnel plot?**
- [ ] At the top — There are the big, calm ones.
- [x] At the bottom — Right, and they spread out more.

**You have 6 studies and the funnel looks crooked. What do you say?**
- [ ] Studies are missing — Six dots can’t show that.
- [x] Too few to judge — Yes, you need about 10.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. Contour funnel plot

<a id="lesson-3-1"></a>

### Example 1: Where is the gap?

<!--board funnel {"pts": [[0.5, 0.12], [0.45, 0.18], [0.6, 0.2], [0.4, 0.25], [0.75, 0.33], [0.95, 0.4], [1.1, 0.48], [1.25, 0.55], [1.35, 0.62], [1.6, 0.7], [1.55, 0.75]], "min": -2, "max": 2.4, "mid": 0.5, "top": 0.85, "ticks": [-2, -1, 0, 1, 2], "gap": true,"show":["contour"],"left":"worse than before","right":"better than before","dot":"one pizzeria"}-->

> **On the board**
>
> A funnel plot with 11 dots. Left: worse than before. Right: better than before.

Pizzerias tried a new oven. Is the pizza better? You see a gap again. But this time, there are **coloured zones** behind the dots. <!--contour-->

**In the middle zone**, results aren’t significant: they still fit with “no difference”. Further out, they are. <!--contour null-->

So where’s the gap? In the middle zone, where the **boring** results should be! Boring results stay in the drawer. That fits publication bias. <!--gap contour-->

<a id="lesson-3-2"></a>

### Example 2: A gap in the wrong place

<!--board funnel {"pts": [[2.45, 0.1], [2.36, 0.14], [2.52, 0.18], [2.3, 0.22], [2.6, 0.27], [2.2, 0.31], [2.75, 0.36], [2.95, 0.42], [2.7, 0.46], [3.1, 0.5], [2.9, 0.55], [3.25, 0.58]], "min": -1.6, "max": 4, "mid": 2.4, "top": 0.65, "ticks": [-1, 0, 1, 2, 3, 4], "gap": true,"show":["contour"],"left":"worse","right":"better","dot":"one hotel"}-->

> **On the board**
>
> A funnel plot with 12 dots. Left: worse. Right: better.

Now hotels that tried music at breakfast. There’s **a gap** at the bottom left, too. But look where it is: outside the middle zone, where results are clear. <!--contour gap-->

Clear results usually do get published. So why would they be missing? Then think of another reason first, for example that small hotels are just different.

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** where the gap is. In the boring zone, or somewhere else?

| If | It means | So you |
|---|---|---|
| The gap is where results aren’t significant | It fits with boring studies that stay in the drawer | Publication bias is possible: search again |
| The gap is where results are clear | Those are usually published | Think of another reason |
| No gap | No sign of a problem | Go on |

- **The name:** contours are lines on a map that show where a zone ends. These zones end at p = 0.10, 0.05 and 0.01.
- **When to use it:** when your funnel looks lopsided and you want a hint why. It’s only a hint.

<a id="lesson-3-4"></a>

### In medicine

Look at a funnel plot of a new drug, and the gap at the bottom lies exactly in the grey middle: small trials with no clear result. You write: “Small trials without a clear result seem to be missing. So the true effect may be smaller.” One picture, one honest sentence.

<a id="lesson-3-5"></a>

### Check yourself

**The gap is in the zone of p above 0.10. What does that fit with?**
- [x] Boring results that weren’t published — Right. It’s a hint, not proof.
- [ ] The best results are missing — They’re further out.

**What do the zones show?**
- [ ] How good the studies are — No, nothing about quality.
- [x] If a result there is significant — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. Egger, Begg, Peters, Harbord

<a id="lesson-4-1"></a>

### Example 1: Tony’s tables, once more

<!--board funnel {"pts": [[3.15, 0.14], [3.04, 0.17], [3.26, 0.2], [2.98, 0.24], [3.38, 0.29], [2.99, 0.34], [3.6, 0.43], [3.88, 0.5], [3.72, 0.6], [4.2, 0.67], [3.72, 0.74], [4.38, 0.84], [4.24, 0.94]], "min": 0.8, "max": 5.2, "mid": 3.12, "top": 1.05, "ticks": [1, 2, 3, 4, 5], "left": "Bad pizza", "right": "Great pizza", "big": "Big tables", "small": "Small tables", "dot": "one table","show":["mean","funnel"],"gap":true}-->

> **On the board**
>
> A funnel plot with 13 dots. Left: Bad pizza. Right: Great pizza.

You know this picture: 13 tables at Tony’s, plain average 3.6 stars, and **a gap** at the bottom left, where the unhappy small tables should be. <!--gap dots-->

You say “gap”, I say “no gap”. Who’s right? So we let a test decide: **Egger’s test**. It’s named after a scientist, it doesn’t matter who. It asks one thing: is **the funnel** lopsided (fuller on one side than on the other)? <!--funnel-->

<!--board table {"head":["Table","1. The score","2. Standard error"],"rows":[["Table 1", "3.1 stars", "0.1"], ["Table 2", "3.0 stars", "0.2"], ["Table 3", "3.3 stars", "0.2"], ["Table 4", "3.0 stars", "0.2"], ["Table 5", "3.4 stars", "0.3"], ["Table 6", "4.4 stars", "0.8"], ["Table 7", "4.2 stars", "0.9"]]}-->

> **On the board**
>
> | Table | 1. The score | 2. Standard error |
> | --- | --- | --- |
> | Table 1 | 3.1 stars | 0.1 |
> | Table 2 | 3.0 stars | 0.2 |
> | Table 3 | 3.3 stars | 0.2 |
> | Table 4 | 3.0 stars | 0.2 |
> | Table 5 | 3.4 stars | 0.3 |
> | Table 6 | 4.4 stars | 0.8 |
> | Table 7 | 4.2 stars | 0.9 |

You give it two numbers for every table. First, **the score**. <!--c1-->

Second, **the standard error** (how much the score could jump by luck). Small table, big number. The formula is long, and the program does it for you. <!--c2-->

<!--board funnel {"pts": [[3.15, 0.14], [3.04, 0.17], [3.26, 0.2], [2.98, 0.24], [3.38, 0.29], [2.99, 0.34], [3.6, 0.43], [3.88, 0.5], [3.72, 0.6], [4.2, 0.67], [3.72, 0.74], [4.38, 0.84], [4.24, 0.94]], "min": 0.8, "max": 5.2, "mid": 3.12, "top": 1.05, "ticks": [1, 2, 3, 4, 5], "left": "Bad pizza", "right": "Great pizza", "big": "Big tables", "small": "Small tables", "dot": "one table","show":["test"],"drag":true}-->

> **On the board**
>
> A funnel plot with 13 dots. Left: Bad pizza. Right: Great pizza.

Now run it. See **the orange line**? If nobody is missing, it stands almost straight. Here it leans to the right, away from the gap. <!--line-->

And **the p-value** is below 0.001. If big and small tables really gave the same scores, you’d hardly ever see a funnel this crooked. So Tony’s average may look too good. <!--p-->

👉 Try it. **Drag three low dots to the left**, into the gap. The line stands up, and p grows.

So a small p says “lopsided”, and a large p says “no clear sign”. Pizza is finished!

<a id="lesson-4-2"></a>

### Example 2: The sunny island, you read it

<!--board funnel {"pts": [[5.13, 0.42], [5.59, 0.48], [5.19, 0.57], [5.85, 0.69], [4.73, 0.81], [5.79, 0.99], [6.98, 1.2], [6.57, 1.41], [8.0, 1.59], [7.28, 1.8], [8.52, 2.01], [7.55, 2.25]], "min": -0.2, "max": 10.6, "mid": 5.3, "top": 2.6, "ticks": [0, 2, 4, 6, 8, 10], "left": "Little sun", "right": "Lots of sun", "big": "Long trips", "small": "Short trips", "dot": "one traveller","show":["test"],"quiet":[[3.62, 1.29], [4.1, 1.5], [2.91, 1.71], [3.38, 1.92], [2.15, 2.1], [3.45, 2.31], [2.35, 2.46]],"call":"Ask the rainy trips"}-->

> **On the board**
>
> A funnel plot with 12 dots. Left: Little sun. Right: Lots of sun. 7 more were quiet.

Twelve travellers, 6.4 hours of sun on average. The program needs the hours of sun and the standard error of each one. It says **p < 0.001**. What does it mean? <!--p-->

Right: a small p, so the funnel is **lopsided**. Rainy trips may be missing. The island probably has less sun than they say. <!--line-->

👉 Can we ask the rainy ones? **Press the button.**

Seven rainy trips join. **The line** stands nearly straight, and **p** is large: no clear sign any more. The funnel is even. <!--line p-->

<a id="lesson-4-3"></a>

### In short

- **What it tells you:** the test tells you if the funnel is lopsided. A lopsided funnel is a warning that small studies may be missing on one side.

| If | It means | So you |
|---|---|---|
| Small p, below 0.05 (some papers use 0.10) | The funnel is lopsided | Be careful: the real effect may be smaller. Look for missing studies |
| Large p | No clear sign | Go on, but it’s not proof that all is fine |
| Fewer than 10 studies | The test can’t see much | Don’t use it, and say why |

- **What you give it:** the effect and the standard error of each study.
- **When to use it:** with 10 studies or more, after you’ve looked at the funnel plot.
- **Missing means whole studies** (usually unpublished), not missing patients or empty cells.
- **The other names:** Begg, Peters and Harbord are scientists, too. Their tests look for the same thing in other ways. Begg’s is weaker, so it’s used less. For odds ratios, Egger’s test can give false alarms, so people use Harbord’s or Peters’.
- **Don’t use it** if all studies are about the same size, and be careful if they differ a lot.
- **Careful:** lopsided doesn’t always mean missing. Small studies can also differ for other reasons, like sicker patients.

<a id="lesson-4-4"></a>

### In medicine

<!--board funnel {"pts": [[0.23, 0.17], [0.03, 0.2], [0.2, 0.24], [-0.08, 0.29], [0.45, 0.33], [0.27, 0.39], [-0.08, 0.46], [0.89, 0.57], [1.23, 0.68], [0.85, 0.78], [1.45, 0.87], [1.3, 0.96], [1.96, 1.06], [1.45, 1.19]], "min": -2.6, "max": 2.9, "mid": 0.15, "top": 1.32, "ticks": [-2, -1, 0, 1, 2], "left": "Placebo better", "right": "Drug better", "big": "Many patients", "small": "Few patients", "dot": "one trial","show":["test"],"quiet":[[-0.46, 0.61], [-0.88, 0.73], [-0.51, 0.83], [-1.24, 0.93], [-0.89, 1.03], [-1.33, 1.14]],"call":"Open the drawer"}-->

> **On the board**
>
> A funnel plot with 14 dots. Left: Placebo better. Right: Drug better. 6 more were quiet.

Now you’re the doctor. 14 trials of a painkiller. The plain average is 0.7 points less pain than with placebo, but with weights it’s only 0.25. You give the program the effect and the standard error of each trial, and run Egger’s test: **p < 0.001**. <!--p-->

What do you tell your team? Not “the drug doesn’t work”, the test can’t know that. And not “trials are missing, that’s proven”. You say: **the funnel is lopsided, so the real effect may be smaller.** <!--line-->

👉 Imagine somebody finds the old trials. **Open the drawer.**

Now even the plain average is only 0.2 points, close to the 0.25 with weights. The weights had already helped a lot, but you only knew that something was wrong because you checked. <!--quiet-->

<a id="lesson-4-5"></a>

### Check yourself

**Egger’s test gives p = 0.01. What do you say?**
- [ ] The drug doesn’t work — The test only looks at the shape of the funnel.
- [ ] Trials are missing, that’s proven — It’s a warning, not proof.
- [x] The funnel is lopsided, so be careful with the result — Right.

**You have only 6 trials, and p = 0.40. What do you do?**
- [ ] Great, nobody is missing — Six dots are too few to see it.
- [x] I don’t use the test, and I say why — Right.
- [ ] I remove the smallest trial — Never, just to make the picture nicer.

**Does Egger’s test find patients who are missing in a trial?**
- [x] No, it’s about whole studies that are missing — Exactly.
- [ ] Yes — For empty cells and lost patients, there are other checks.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. Trim and fill

<a id="lesson-5-1"></a>

### Example 1: Inviting the quiet tables

<!--board funnel {"pts": [[3.15, 0.14], [3.04, 0.17], [3.26, 0.2], [2.98, 0.24], [3.38, 0.29], [2.99, 0.34], [3.6, 0.43], [3.88, 0.5], [3.72, 0.6], [4.2, 0.67], [3.72, 0.74], [4.38, 0.84], [4.24, 0.94]], "min": 0.8, "max": 5.2, "mid": 3.12, "top": 1.05, "ticks": [1, 2, 3, 4, 5], "left": "Bad pizza", "right": "Great pizza", "big": "Big tables", "small": "Small tables", "dot": "one table","show":["mean","funnel"]}-->

> **On the board**
>
> A funnel plot with 13 dots. Left: Bad pizza. Right: Great pizza.

Tony’s funnel is lopsided. **The small happy tables** on the right have nobody on the other side. <!--smalls-->

So what would the average be, if the quiet ones were there? You can’t ask them. But you can **imagine** them.

<!--board funnel {"pts": [[3.15, 0.14], [3.04, 0.17], [3.26, 0.2], [2.98, 0.24], [3.38, 0.29], [2.99, 0.34], [3.6, 0.43], [3.88, 0.5], [3.72, 0.6], [4.2, 0.67], [3.72, 0.74], [4.38, 0.84], [4.24, 0.94]], "min": 0.8, "max": 5.2, "mid": 3.12, "top": 1.05, "ticks": [1, 2, 3, 4, 5], "left": "Bad pizza", "right": "Great pizza", "big": "Big tables", "small": "Small tables", "dot": "one table","show":["fill","funnel"]}-->

> **On the board**
>
> A funnel plot with 13 dots. Left: Bad pizza. Right: Great pizza.

Trim and fill puts a mirror in the middle. Each lonely dot on the right gets **a twin on the left**. <!--fill-->

First it takes the lonely dots away to find the middle (trim). Then it puts them back with their twins (fill). That’s the name.

<a id="lesson-5-2"></a>

### Example 2: The twins aren’t real

<!--board funnel {"pts": [[5.13, 0.42], [5.59, 0.48], [5.19, 0.57], [5.85, 0.69], [4.73, 0.81], [5.79, 0.99], [6.98, 1.2], [6.57, 1.41], [8.0, 1.59], [7.28, 1.8], [8.52, 2.01], [7.55, 2.25]], "min": -0.2, "max": 10.6, "mid": 5.3, "top": 2.6, "ticks": [0, 2, 4, 6, 8, 10], "left": "Little sun", "right": "Lots of sun", "big": "Long trips", "small": "Short trips", "dot": "one traveller", "show": ["fill"]}-->

> **On the board**
>
> A funnel plot with 12 dots. Left: Little sun. Right: Lots of sun.

You do the same with the island. With weights, the average was 5.6 hours of sun. With five made-up twins, it’s 5.4. Not a big change!

But remember: you made up these travellers. Nobody ever met them. So don’t say “the island has 5.4 hours of sun”. Say “if rainy trips are missing in just this way, it could be more like 5.4”.

<a id="lesson-5-3"></a>

### In short

- **What it tells you:** how the result could look, **if** the funnel is lopsided only because studies are missing. Often that isn’t true.

| If | It means | So you |
|---|---|---|
| The new result is nearly the same | This way of guessing changes little | Good sign, no proof |
| It gets much smaller | Your result may be too good | Be careful in your conclusion |
| It adds 0 studies | It sees no gap | It’s not proof that none are missing |

- **When to use it:** as a “what if” check, never as your main result.
- **Careful:** it works badly when the studies are very different from each other.
- **Its old cousin:** the fail-safe N asks how many boring studies you’d need to make the result disappear. Nice idea, but it’s hardly recommended any more.

<a id="lesson-5-4"></a>

### In medicine

A drug reduces pain, SMD 0.50. Trim and fill adds 5 studies, and it becomes 0.31. So you write: “The effect was smaller, but still there, when we allowed for possibly missing studies.” And your main result stays 0.50, with this warning next to it.

<a id="lesson-5-5"></a>

### Check yourself

**Are the filled dots real studies?**
- [ ] Yes, the program found them — It only made them up as mirror twins.
- [x] No, they’re imagined — Right.

**What do you do with the new, smaller number?**
- [ ] Use it as the main result — It’s only a “what if”.
- [x] Show it as a check next to the main result — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. p-curve

<a id="lesson-6-1"></a>

### Example 1: The boy who’s always 18

<!--board bars {"bars":[["p 0.00–0.01",3],["0.01–0.02",2],["0.02–0.03",3],["0.03–0.04",6],["0.04–0.05",14]],"unit":""}-->

> **On the board**
>
> |  | Number |
> | --- | --- |
> | p 0.00–0.01 | 3 |
> | 0.01–0.02 | 2 |
> | 0.02–0.03 | 3 |
> | 0.03–0.04 | 6 |
> | 0.04–0.05 | 14 |

At the door of a club, you must be 18. In one evening, 28 boys say: “I’m exactly 18.” Nobody is 19, nobody is 25. Strange, isn’t it?

In studies, the door is p = 0.05. If a real effect is there, many p-values are tiny, like 0.001. But look at **this pile, just below 0.05**. That smells like people pushed until they got in. <!--b4-->

<a id="lesson-6-2"></a>

### Example 2: How it should look

<!--board bars {"bars":[["p 0.00–0.01",16],["0.01–0.02",5],["0.02–0.03",3],["0.03–0.04",2],["0.04–0.05",2]],"unit":""}-->

> **On the board**
>
> |  | Number |
> | --- | --- |
> | p 0.00–0.01 | 16 |
> | 0.01–0.02 | 5 |
> | 0.02–0.03 | 3 |
> | 0.03–0.04 | 2 |
> | 0.04–0.05 | 2 |

Now the good picture. **Most p-values are very small**, and only a few are close to the door. That’s what a real effect looks like. <!--b0-->

So you read the shape: high on the left is good. High on the right is suspicious. Flat means: these results give no evidence of a real effect.

<a id="lesson-6-3"></a>

### In short

- **What it tells you:** the shape of all significant p-values shows if there’s a real effect behind them.

| If | It means | So you |
|---|---|---|
| Many very small ones (falls to the right) | A real effect is likely | Good sign |
| Flat | No evidence of a real effect in these results | Don’t build on them |
| Many just below 0.05 (rises) | Maybe p-hacking | Be very careful |

- **What it isn’t:** a test for missing studies. It only asks if there’s something real behind the significant ones.
- **What you give it:** the exact p-value of the main result of each study. Only those below 0.05.
- **When to use it:** as an extra check, with enough studies. It works badly when the studies are very different.

<a id="lesson-6-4"></a>

### In medicine

You find 20 studies about a new vitamin, all significant. Wonderful? You draw the p-curve: 13 of them lie between 0.04 and 0.05. That’s not how real effects look. Somebody probably tried until it worked.

<a id="lesson-6-5"></a>

### Check yourself

**Most p-values are around 0.045. What do you think?**
- [ ] A strong effect — A strong one gives very small p-values.
- [x] Something may be fishy — Right.

**Which p-values go into the p-curve?**
- [x] Only the significant ones, below 0.05 — Yes.
- [ ] All of them — No, it only looks at those that got through the door.

[↑ Back to the index](#index)

---

<a id="lesson-7"></a>

## 7. Selection models

<a id="lesson-7-1"></a>

### Example 1: The strict door

<!--board flow {"steps":[["100 pizzas are baked","good ones and bad ones"],["The waiter looks at each one","Pretty ones always get out. Ugly ones only one time in four."],["You see 55 pizzas","40 pretty ones and 15 ugly ones"],["You know the waiter","15 ugly ones got out, one in four. So 60 were baked, and 45 stayed inside"]]}-->

> **On the board**
>
> - **100 pizzas are baked** good ones and bad ones
> - **The waiter looks at each one** Pretty ones always get out. Ugly ones only one time in four.
> - **You see 55 pizzas** 40 pretty ones and 15 ugly ones
> - **You know the waiter** 15 ugly ones got out, one in four. So 60 were baked, and 45 stayed inside

Tony’s waiter doesn’t bring you the ugly pizzas. He says: “Sorry, that one fell down.”

👉 **Tap through** the story.

If you know how strict **the waiter** is, you can calculate back. That’s what a selection model does. The waiter is the journal, and the ugly pizzas are the boring results. <!--s1-->

<a id="lesson-7-2"></a>

### Example 2: How strict is the door?

<!--board scale {"name":"Chance that a boring result gets published","unit":"%","d":0,"min":5,"max":100,"step":5,"v":30,"zones":[[30,"very strict","You see hardly any boring results. The true effect is much smaller than the average."],[70,"a bit strict","The true effect is a bit smaller than the average."],[100,"open door","Everything gets out. The average is fair."]]}-->

> **On the board**
>
> | Chance that a boring result gets published |  | What it means |
> | --- | --- | --- |
> | 5 to 30% | very strict | You see hardly any boring results. The true effect is much smaller than the average. |
> | 30 to 70% | a bit strict | The true effect is a bit smaller than the average. |
> | 70 to 100% | open door | Everything gets out. The average is fair. |

👉 **Move the slider.** What does it do to your trust?

The program looks at your studies, guesses how strict the door was, and tells you what the result would be with an open door.

<a id="lesson-7-3"></a>

### In short

- **What it tells you:** the result you’d get if boring studies were published as often as exciting ones, **if** the model’s idea of the door is right. Try more than one.

| If | It means | So you |
|---|---|---|
| The corrected result is about the same | The door wasn’t a big problem | Trust your result more |
| It’s much smaller | Publication bias may be strong | Say so clearly |
| Few studies | The program can’t guess the door | Use it only as a “what if” |

- **When to use it:** with many studies, as a check. Many experts like it better than trim and fill, because it can deal with studies that differ.
- **The name:** it’s a model of how studies get selected (chosen) for printing.

<a id="lesson-7-4"></a>

### In medicine

28 trials of a drug for low mood. Average SMD 0.45. The selection model says boring trials were published only about a quarter as often. Corrected: 0.28. Still something, but not a wonder drug.

<a id="lesson-7-5"></a>

### Check yourself

**What does a selection model try to guess?**
- [x] How likely boring results were to be published — Right.
- [ ] Which patients were chosen — That’s about randomisation.

**The corrected effect is half as big. What do you do?**
- [x] Show both, and be careful — Yes.
- [ ] Hide it — Never.

[↑ Back to the index](#index)

---

<a id="lesson-8"></a>

## 8. Other lopsided funnels

<a id="lesson-8-1"></a>

### Example 1: Small tables that are just different

<!--board funnel {"pts": [[3.15, 0.14], [3.04, 0.17], [3.26, 0.2], [2.98, 0.24], [3.38, 0.29], [2.99, 0.34], [3.6, 0.43], [3.88, 0.5], [3.72, 0.6], [4.2, 0.67], [3.72, 0.74], [4.38, 0.84], [4.24, 0.94]], "min": 0.8, "max": 5.2, "mid": 3.12, "top": 1.05, "ticks": [1, 2, 3, 4, 5], "left": "Bad pizza", "right": "Great pizza", "big": "Big tables", "small": "Small tables", "dot": "one table","show":["funnel","mean"],"gap":true}-->

> **On the board**
>
> A funnel plot with 13 dots. Left: Bad pizza. Right: Great pizza.

Back to Tony’s tables and **the gap**. We said: the angry ones stayed quiet. But is that the only reason? <!--gap-->

Imagine Tony always gives **small tables** a free dessert. Then small tables really are happier. Nobody is missing at all! <!--smalls-->

Same picture, another story. The funnel shows you **that** something is lopsided. It never tells you **why**.

<a id="lesson-8-2"></a>

### Example 2: Why could it be lopsided?

<!--board sort {"bins":["Somebody is missing","Small ones are really different","Just luck"],"items":[["Rainy weekends don’t get posted",0],["Weekend guests get the best rooms",1,"Right. Then they’re really happier."],["You only have 7 travellers",2,"Right. With so few, it’s often luck."],["Small hotels ask only friends for a score",1,"Right. It’s about how they did it."]]}-->

> **On the board**
>
> - **Somebody is missing:** Rainy weekends don’t get posted
> - **Small ones are really different:** Weekend guests get the best rooms; Small hotels ask only friends for a score
> - **Just luck:** You only have 7 travellers

👉 Four stories behind a crooked funnel. **Sort them.**

<a id="lesson-8-3"></a>

### In short

- **What it tells you:** lopsided means “small studies show something else than big ones”. Experts call it small-study effects.

| If | It means | So you |
|---|---|---|
| Boring small studies are missing | Publication bias | Search again, and be careful |
| Small studies had sicker patients or higher doses | A real difference | Look at who was in them |
| Small studies were done less well | Their results are too good | Look at their risk of bias |
| You have few studies | It can be luck | Don’t make a big story of it |

- **So always write:** “The funnel was asymmetric, which **may** be because of missing studies.” The word “may” is important.

<a id="lesson-8-4"></a>

### In medicine

Small trials often take place in special hospitals, with very ill patients and much attention. There, a drug can really work better. So before you say “publication bias!”, compare who was in the small trials and who was in the big ones.

<a id="lesson-8-5"></a>

### Check yourself

**The funnel is lopsided. Is it publication bias?**
- [ ] Yes, always — There are other reasons.
- [x] Maybe, I check other reasons, too — Right.

**What’s a small-study effect?**
- [x] Small studies show another effect than big ones — Yes.
- [ ] An effect that’s too small to matter — No, it’s about small studies.

[↑ Back to the index](#index)

---

<a id="lesson-9"></a>

## 9. ROB-ME

<a id="lesson-9-1"></a>

### Example 1: Who should be on the list?

<!--board table {"head":["Friend","Was there?","Told you?"],"rows":[["Ben","yes","g:"],["Lea","yes","g:"],["Tom","yes","r:"],["Mia","yes","g:"],["Sam","yes","r:"]]}-->

> **On the board**
>
> | Friend | Was there? | Told you? |
> | --- | --- | --- |
> | Ben | yes | 🟢 |
> | Lea | yes | 🟢 |
> | Tom | yes | 🔴 |
> | Mia | yes | 🟢 |
> | Sam | yes | 🔴 |

You know that five friends went to Tony’s, because you saw the booking. Three told you how it was. **Two didn’t.** <!--r2 r4-->

That’s much better than looking at a crooked picture! You know exactly **who** is quiet. So you ask: would these two change my mind?

<a id="lesson-9-2"></a>

### Example 2: Three questions

<!--board flow {"steps":[["Who went on this trip?","From the booking list"],["Who told us about the weather?","Compare the two lists"],["Would the quiet ones change the answer?","Two of 40: no. Ten of 15: yes!"]]}-->

> **On the board**
>
> - **Who went on this trip?** From the booking list
> - **Who told us about the weather?** Compare the two lists
> - **Would the quiet ones change the answer?** Two of 40: no. Ten of 15: yes!

👉 **Tap the three questions.** It’s the same for the island.

ROB-ME is a tool with exactly these questions for a meta-analysis. The name is short for “Risk Of Bias due to Missing Evidence”.

<a id="lesson-9-3"></a>

### In short

- **What it tells you:** how likely it is that your pooled result is wrong because results are missing.

| If | It means | So you |
|---|---|---|
| All known studies gave their result | Low risk | Trust it more |
| Some results are missing, but only a few people | Some concerns, or low | Say what’s missing |
| Many are missing, probably because they looked bad | High risk | Trust the result less, and say so |

- **What you need:** the list of all studies you know of, also from registries, and which results they reported.
- **When to use it:** for each meta-analysis you report, together with the funnel plot. It also works when you have fewer than 10 studies!

<a id="lesson-9-4"></a>

### In medicine

<!--board table {"head":["Trial","People","Deaths reported?"],"rows":[["A","400","g:"],["B","350","g:"],["C","900","r:"],["D","120","g:"]]}-->

> **On the board**
>
> | Trial | People | Deaths reported? |
> | --- | --- | --- |
> | A | 400 | 🟢 |
> | B | 350 | 🟢 |
> | C | 900 | 🔴 |
> | D | 120 | 🟢 |

Trial C planned to count deaths (it says so in the registry), but the paper doesn’t mention them. And **C is the biggest one**, with 900 of 1,770 people. That’s a high risk that your result for deaths is wrong. <!--r2-->

<a id="lesson-9-5"></a>

### Check yourself

**You have only 5 trials. How can you check for missing results?**
- [ ] With Egger’s test — It needs at least 10.
- [x] With ROB-ME, by comparing what was planned and what was reported — Right.

**A registered trial didn’t report your outcome. What’s that?**
- [x] A sign of missing evidence — Yes.
- [ ] Not my problem — It can change your answer.

[↑ Back to the index](#index)

[← Neptune](10-neptune.md) · [All planets](README.md) · [Rimal →](12-rimal.md)
`;export{e as default};
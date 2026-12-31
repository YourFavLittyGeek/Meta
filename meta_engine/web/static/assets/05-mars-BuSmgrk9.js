var e=`# Mars: Describing data

*The mean is about −60 °C, but a warm day can reach 20 °C. One number is never the whole story.*

[← Europa](04-europa.md) · [All planets](README.md) · [Saturn →](06-saturn.md)

<a id="index"></a>

**Index: 8 lessons**

1. **[Types of data](#lesson-1)**
   [Example 1: What you can say about a pizza](#lesson-1-1) · [Example 2: A holiday with numbers](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[Mean](#lesson-2)**
   [Example 1: Sharing the bill](#lesson-2-1) · [Example 2: Hours of sun](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[Median](#lesson-3)**
   [Example 1: Who’s in the middle?](#lesson-3-1) · [Example 2: How long did you wait?](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[Range and IQR](#lesson-4)**
   [Example 1: How different are the prices?](#lesson-4-1) · [Example 2: Two islands](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[Standard deviation](#lesson-5)**
   [Example 1: A class of 20 students](#lesson-5-1) · [Example 2: When will your pizza come?](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[Bell curve and z-score](#lesson-6)**
   [Example 1: How tall is unusual?](#lesson-6-1) · [Example 2: A late train and a late plane](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)
7. **[Skewed data](#lesson-7)**
   [Example 1: Money at the pizza table](#lesson-7-1) · [Example 2: How long did you wait at the airport?](#lesson-7-2) · [In short](#lesson-7-3) · [In medicine](#lesson-7-4) · [Check yourself](#lesson-7-5)
8. **[Histogram and box plot](#lesson-8)**
   [Example 1: Drawing the pizza prices](#lesson-8-1) · [Example 2: The box with whiskers](#lesson-8-2) · [In short](#lesson-8-3) · [In medicine](#lesson-8-4) · [Check yourself](#lesson-8-5)

---

<a id="lesson-1"></a>

## 1. Types of data

<a id="lesson-1-1"></a>

### Example 1: What you can say about a pizza

<!--board sort {"bins":["Yes or no","A name","An order","A number"],"items":[["Did you like it?",0],["Which topping?",1,"Right. Cheese isn’t more than tomato, just different."],["Bad, OK, good, great",2,"Right. There’s an order, but how far is it from OK to good?"],["Price: 9.50 €",3],["Minutes you waited",3]]}-->

> **On the board**
>
> - **Yes or no:** Did you like it?
> - **A name:** Which topping?
> - **An order:** Bad, OK, good, great
> - **A number:** Price: 9.50 €; Minutes you waited

You write five things about your pizza on a card.

👉 They aren’t the same kind of thing. **Sort them.**

Why care? Because you can take the average of prices. But what’s the average of cheese and tomato? There’s none.

So the kind of data decides what you’re allowed to do with it.

<a id="lesson-1-2"></a>

### Example 2: A holiday with numbers

<!--board cards {"cards":[["Did it rain? yes / no","dichotomous (two choices)"],["Country","categorical, or nominal (names without order)"],["Hotel stars: 1 to 5","ordinal (names with an order)"],["Hours of sun: 7.4","continuous (any number, also in between)"],["Number of ice creams: 6","count (whole numbers)"],["Days until you got a sunburn","time to event (how long until it happens)"]]}-->

> **On the board**
>
> - **Did it rain? yes / no:** dichotomous (two choices)
> - **Country:** categorical, or nominal (names without order)
> - **Hotel stars: 1 to 5:** ordinal (names with an order)
> - **Hours of sun: 7.4:** continuous (any number, also in between)
> - **Number of ice creams: 6:** count (whole numbers)
> - **Days until you got a sunburn:** time to event (how long until it happens)

The same kinds have real names. They sound harder than they are.

👉 **Tap the cards** to see the names.

**The last one** is special, because some people never got a sunburn before they went home. You’ll see on Venus what to do with them. <!--c5-->

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** the type of data tells you which numbers and which tests you can use.

| If | It means | So you |
|---|---|---|
| Yes or no | You count people | Use risks and odds |
| A continuous number | You can take an average | Use the mean and the SD |
| An order, like bad to great | The steps may not be equal | Be careful with averages |
| Time until something happens | Not everybody gets there | Use survival methods |

- **When to use it:** first thing, before any test. A wrong type leads to a wrong test.

<a id="lesson-1-4"></a>

### In medicine

<!--board sort {"bins":["Yes or no","Continuous","Order","Time to event"],"items":[["Died within 30 days",0],["Blood pressure in mmHg",1],["Pain: none, mild, strong",2],["Months until the cancer came back",3]]}-->

> **On the board**
>
> - **Yes or no:** Died within 30 days
> - **Continuous:** Blood pressure in mmHg
> - **Order:** Pain: none, mild, strong
> - **Time to event:** Months until the cancer came back

👉 Four outcomes from real kinds of trials. **What type is each one?**

<a id="lesson-1-5"></a>

### Check yourself

**Blood group (A, B, AB, O) is what?**
- [ ] A number — You can’t add A and B.
- [ ] An order — A isn’t better than B.
- [x] A name — Right, categorical.

**“Healed or not after 4 weeks” is…**
- [x] Yes or no — Right, dichotomous.
- [ ] Time to event — That would be: how many days until it healed.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. Mean

<a id="lesson-2-1"></a>

### Example 1: Sharing the bill

<!--board dots {"v":[8,10,12,14,16],"min":0,"max":40,"unit":"€","show":["mean"],"drag":true}-->

> **On the board**
>
> - **Values:** 8, 10, 12, 14, 16 €

Five friends eat pizza. They pay 8, 10, 12, 14 and 16 euros. If you share the bill equally, everybody pays 12.

That’s **the mean**: put everything together and share it equally. Most people just call it the average. <!--mean-->

👉 Now one friend orders the truffle pizza for 40 €. **Drag the last dot** to the right.

See? **One dot** pulls the mean for everybody. Four of them pay more than they ate. <!--d4 mean-->

<a id="lesson-2-2"></a>

### Example 2: Hours of sun

<!--board dots {"v":[7,8,8,9,8,7,9],"min":0,"max":12,"unit":"h","show":["mean"]}-->

> **On the board**
>
> - **Values:** 7, 8, 8, 9, 8, 7, 9 h

A week on the island: 7, 8, 8, 9, 8, 7 and 9 hours of sun. **The mean is 8.** <!--mean-->

Here the mean works really well, because **the days are similar**. No truffle pizza. <!--dots-->

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** the mean is the value everybody would have if it was shared equally.

| If | It means | So you |
|---|---|---|
| The values are similar on both sides | The mean is a fair picture | Use it |
| One value is far away | It pulls the mean to its side | Look at the median, too |
| You only get a mean | You don’t know how different people are | Ask for the SD |

- **When to use it:** for numbers like weight, blood pressure or hours of sleep.

<a id="lesson-2-4"></a>

### In medicine

<!--board dots {"rows":[{"name":"Drug","v":[118,124,126,129,131,134,138]},{"name":"Placebo","v":[128,131,135,137,139,144,148]}],"min":110,"max":155,"unit":"mmHg","show":["mean"],"d":0}-->

> **On the board**
>
> - **Drug:** 118, 124, 126, 129, 131, 134, 138 mmHg
> - **Placebo:** 128, 131, 135, 137, 139, 144, 148 mmHg

Two groups in a blood pressure trial. Every dot is a patient. **The drug group** has a lower mean than **the placebo group**. <!--mean-->

But look, **some patients overlap**. The mean speaks about the group, not about each person. <!--dots-->

<a id="lesson-2-5"></a>

### Check yourself

**Nine people earn 2,000 and one earns 100,000. What happens to the mean?**
- [ ] It’s close to 2,000 — The rich one pulls hard.
- [x] It’s much higher than what most people earn — Right.

**The mean pain is 4. Does everybody have 4?**
- [x] No, some have more and some less — Yes.
- [ ] Yes — Maybe nobody has exactly 4.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. Median

<a id="lesson-3-1"></a>

### Example 1: Who’s in the middle?

<!--board dots {"v":[8,10,12,14,38],"min":0,"max":60,"unit":"€","show":["mean","median"],"drag":true}-->

> **On the board**
>
> - **Values:** 8, 10, 12, 14, 38 €

The same five friends, with the truffle pizza. Ask them to stand in a line, from the cheapest to the most expensive.

**The one in the middle** paid 12 €. That’s the median: half pay less, half pay more. <!--median-->

👉 Now **drag the expensive one** even further to the right. Which line moves?

**The mean** runs after it. **The median** stays where it is. It doesn’t care how far away the last one is. <!--mean median-->

<a id="lesson-3-2"></a>

### Example 2: How long did you wait?

<!--board dots {"v":[5,6,7,7,8,9,10,11,55],"min":0,"max":60,"unit":"min","show":["mean","median"]}-->

> **On the board**
>
> - **Values:** 5, 6, 7, 7, 8, 9, 10, 11, 55 min

Nine people wait at the airport. Eight wait about 5 to 11 minutes. **One waits 55**, because the suitcase is lost. <!--d8-->

“The average is 13 minutes” sounds longer than what **nearly everybody** had. **The median, 8 minutes**, tells the truth better. <!--median-->

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** the median is the person in the middle. Half are below, half are above.

| If | It means | So you |
|---|---|---|
| Mean and median are close | The data are balanced | Can use the mean |
| The mean is much higher | A few very high values | Trust the median more |
| The mean is much lower | A few very low values | The same |

- **When to use it:** for things where a few people are extreme, like money, waiting, or days in hospital.
- **The name:** it comes from the Latin word for middle.

<a id="lesson-3-4"></a>

### In medicine

A paper says: “Hospital stay, median 4 days.” Most patients went home after a few days, and a few stayed for months. The mean is maybe 9 days, and one normal patient doesn’t stay that long.

But the mean isn’t useless here! If you plan the beds for the whole ward, you need it: all days together are the mean times the number of patients.

<a id="lesson-3-5"></a>

### Check yourself

**Days in hospital: 2, 3, 3, 4, 60. Which is the median?**
- [x] 3 — Right, the one in the middle.
- [ ] 14.4 — That’s the mean, pulled up by the 60.
- [ ] 60 — That’s the longest stay.

**The mean is much higher than the median. What does it tell you?**
- [x] A few people have very high values — Yes.
- [ ] Somebody calculated wrong — No, that’s normal in such data.

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. Range and IQR

<a id="lesson-4-1"></a>

### Example 1: How different are the prices?

<!--board dots {"v":[8,9,10,10,11,12,13,14,38],"min":0,"max":45,"unit":"€","show":["range","iqr"],"drag":true}-->

> **On the board**
>
> - **Values:** 8, 9, 10, 10, 11, 12, 13, 14, 38 €

Nine pizzas on a menu. What do you tell a friend about the prices?

You could say: “from 8 to 38 euros”. That’s **the range**: from the smallest to the biggest. <!--range-->

But is it fair? Only one pizza is that expensive. So say it differently: “**the middle half** costs between 10 and 13.” That’s the IQR. <!--iqr-->

👉 **Drag the expensive one.** Which of the two changes?

The range runs away at once. **The IQR** doesn’t care. <!--iqr-->

<a id="lesson-4-2"></a>

### Example 2: Two islands

<!--board dots {"rows":[{"name":"Island A","v":[6,7,7,8,8,8,9,9,10]},{"name":"Island B","v":[1,3,5,7,8,9,11,12,13]}],"min":0,"max":14,"unit":"h sun","show":["median","iqr"],"d":0}-->

> **On the board**
>
> - **Island A:** 6, 7, 7, 8, 8, 8, 9, 9, 10 h sun
> - **Island B:** 1, 3, 5, 7, 8, 9, 11, 12, 13 h sun

Both islands have the same median: 8 hours of sun. Same thing? Look at **the boxes**. <!--iqr-->

**On A**, most days are nearly the same. **On B**, you never know what you’ll get. <!--g0 g1-->

So the middle alone isn’t enough. You also need to know how spread out the values are.

<a id="lesson-4-3"></a>

### In short

- **What it tells you:** the range goes from the lowest to the highest. The IQR shows where the middle half is.

| If | It means | So you |
|---|---|---|
| Small IQR | Most people are similar | The median fits most of them |
| Big IQR | People are very different | Don’t expect the median for yourself |
| Big range, small IQR | One or two extreme people | Look at them, maybe a typing mistake |

- **The name:** IQR is **i**nter**q**uartile **r**ange. You cut the line of people into four quarters, and take the two in the middle.

<a id="lesson-4-4"></a>

### In medicine

“Age: median 64 (IQR 58 to 71).” You read it like this: half of the patients are between 58 and 71. A quarter is younger, and a quarter is older. So people as young as your patient of 35 are probably rare in this study. Look at the range to be sure.

<a id="lesson-4-5"></a>

### Check yourself

**“Median 10 days (IQR 7 to 20)”. What do you know?**
- [ ] Everybody stayed 7 to 20 days — Only the middle half did.
- [x] Half of the people stayed 7 to 20 days — Right.
- [ ] The longest stay was 20 days — That would be the range.

**Which one changes if you add one very extreme person?**
- [x] The range — Yes, at once.
- [ ] The IQR, very much — It hardly moves.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. Standard deviation

<a id="lesson-5-1"></a>

### Example 1: A class of 20 students

<!--board dots {"rows":[{"name":"Class A","v":[166,167,168,168,169,169,169,170,170,170,170,170,170,171,171,171,172,172,173,174]},{"name":"Class B","v":[150,153,156,159,161,163,165,167,169,170,170,171,173,175,177,179,181,184,187,190]}],"min":145,"max":195,"unit":"cm","show":["mean"],"d":0}-->

> **On the board**
>
> - **Class A:** 166, 167, 168, 168, 169, 169, 169, 170, 170, 170, 170, 170, 170, 171, 171, 171, 172, 172, 173, 174 cm
> - **Class B:** 150, 153, 156, 159, 161, 163, 165, 167, 169, 170, 170, 171, 173, 175, 177, 179, 181, 184, 187, 190 cm

Two classes, 20 students each. You measure how tall they are. Every dot is a student.

You ask both teachers: “How tall are your students?” Both say: “**170 cm on average**.” So the classes are the same? <!--mean-->

Look again. **In class A**, everybody is about the same height. **In class B**, there are very small and very tall students. <!--g0 g1-->

That’s the problem: the mean hides it. You need a second number that says **how different the students are**.

<!--board dots {"rows":[{"name":"Class A","v":[166,167,168,168,169,169,169,170,170,170,170,170,170,171,171,171,172,172,173,174]},{"name":"Class B","v":[150,153,156,159,161,163,165,167,169,170,170,171,173,175,177,179,181,184,187,190]}],"min":145,"max":195,"unit":"cm","show":["mean","sd"],"d":0,"drag":true}-->

> **On the board**
>
> - **Class A:** 166, 167, 168, 168, 169, 169, 169, 170, 170, 170, 170, 170, 170, 171, 171, 171, 172, 172, 173, 174 cm
> - **Class B:** 150, 153, 156, 159, 161, 163, 165, 167, 169, 170, 170, 171, 173, 175, 177, 179, 181, 184, 187, 190 cm

Here it is: **the SD**, the standard deviation. Think of it as the usual distance from the mean. In class A, a student is usually about 2 cm away. In class B, about 11 cm. <!--sd-->

👉 **Drag some students** away from the middle, and watch the bright band grow.

<a id="lesson-5-2"></a>

### Example 2: When will your pizza come?

<!--board bell {"curves":[{"name":"Tony","m":30,"sd":3},{"name":"Mario","m":30,"sd":10}],"min":0,"max":60,"unit":"min","slide":"","move":false,"spread":[2,14,1],"spreadName":"SD of Tony"}-->

> **On the board**
>
> - **Tony:** mean 30, SD 3 min
> - **Mario:** mean 30, SD 10 min

Tony and Mario both say: “30 minutes on average.” Whom do you call when your guests are hungry?

**Tony’s** pizzas come after 27 to 33 minutes, most of the time. **Mario’s** come after 20, or after 40. Same mean, other SD. <!--c0 c1-->

👉 Now make Tony less reliable. **Move his SD up.**

So a small SD means: you know what you’ll get.

<a id="lesson-5-3"></a>

### In short

- **What it tells you:** the SD tells you how different the people are from each other.

| If | It means | So you |
|---|---|---|
| Small SD | People are similar, close to the mean | The mean fits most of them |
| Big SD | People are very different | Don’t expect the mean for one person |
| SD bigger than the mean, and values can’t be below 0 | The data are lopsided. (A smaller SD doesn’t prove the opposite) | Look at the median and a picture |

- **What you give it:** the values of all people. In a meta-analysis, you take the SD from the paper.
- **The name:** “deviation” means how far away from the road. “Standard” means the usual one. So: the usual distance.
- **Not exactly the average distance:** far away people count extra, because the distances are squared first.
- **The formula:** the program does it for you.

<a id="lesson-5-4"></a>

### In medicine

<!--board table {"head":["Group","People","Mean pain","SD"],"rows":[["Drug","60","3.0","1.5"],["Placebo","60","4.0","1.6"]]}-->

> **On the board**
>
> | Group | People | Mean pain | SD |
> | --- | --- | --- | --- |
> | Drug | 60 | 3.0 | 1.5 |
> | Placebo | 60 | 4.0 | 1.6 |

This is how you meet it in papers: “pain 3.0 (SD 1.5)”. If the values look like a bell (next lesson), about two of three patients on the drug had pain **between 1.5 and 4.5**. If they don’t, that can be quite wrong. <!--r0c3-->

In a meta-analysis, you’ll need the SD of **both groups**. Without it, the program doesn’t know how much to trust the means. <!--c3-->

<a id="lesson-5-5"></a>

### Check yourself

**Two groups have the same mean, but the SD is 2 in one and 15 in the other. What’s different?**
- [ ] The second group has more people — SD doesn’t count people.
- [x] In the second group, people are much more different — Right.
- [ ] Somebody made a mistake — No, that happens.

**Which delivery service do you want?**
- [x] 30 minutes, SD 2 — Yes, you can rely on it.
- [ ] 30 minutes, SD 20 — It could be 10, or an hour!

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. Bell curve and z-score

<a id="lesson-6-1"></a>

### Example 1: How tall is unusual?

<!--board bell {"curves":[{"name":"Men in town","m":176,"sd":7}],"min":152,"max":200,"unit":"cm","line":183,"d":0,"step":1,"read":"z","who":"men","slide":"Your height","within":1}-->

> **On the board**
>
> - **Men in town:** mean 176, SD 7 cm

Measure all men in a town. Most are around **176 cm**. Very short and very tall ones are rare. Draw it, and you get a hill. <!--c0-->

It looks like a bell, so people call it the bell curve. Its other name is the normal distribution.

**The bright part** is one SD to the left and one to the right. About 68 of 100 men are in there. With two SDs, it’s about 95. <!--within-->

👉 Now **move the line** to a height. The board tells you how unusual it is.

**That number** is the z-score: how many SDs you’re away from the mean. Zero is right in the middle. <!--line-->

<a id="lesson-6-2"></a>

### Example 2: A late train and a late plane

<!--board bell {"curves":[{"name":"Trains","m":5,"sd":2},{"name":"Planes","m":20,"sd":10}],"min":0,"max":50,"unit":"min","line":11,"d":0,"step":1,"read":"z","who":"trains","name":"your train","slide":"Your train is late by"}-->

> **On the board**
>
> - **Trains:** mean 5, SD 2 min
> - **Planes:** mean 20, SD 10 min

Your train is 11 minutes late. Your friend’s plane is 30 minutes late. Who had worse luck?

Trains are usually 5 minutes late, give or take 2. So 11 is **z = 3**: very unusual! For planes, 30 is only one SD above the usual 20. That’s nothing special. <!--line-->

👉 **Move the line** and see when a train becomes unusual.

So the z-score lets you compare things that you can’t compare directly.

<a id="lesson-6-3"></a>

### In short

- **What it tells you:** the z-score says how far from normal a value is, counted in SDs.

| If | It means | So you |
|---|---|---|
| z around 0 | Very normal | Nothing to worry about |
| z beyond 2 or −2 | Unusual: about 5 in 100 people, if it’s a bell | Look closer |
| z beyond 3 or −3 | Very rare | Check for a mistake, or something real |

- **When it works:** when the data really look like a bell.
- **The name:** “z” is only a letter.

<a id="lesson-6-4"></a>

### In medicine

A bone test gives you a T-score of −2.6. It’s the same idea: how many SDs your bones are below those of a healthy young adult. −2.5 or lower is called osteoporosis (weak bones).

Growth charts for children work like this, too.

<a id="lesson-6-5"></a>

### Check yourself

**Your z-score is −0.2. What does it mean?**
- [x] You’re very close to the average — Right.
- [ ] Something is wrong with you — No, it’s perfectly normal.

**The data look like a bell. About how many people are within 2 SDs of the mean?**
- [ ] 50 of 100 — That’s fewer than one SD on each side.
- [x] 95 of 100 — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-7"></a>

## 7. Skewed data

<a id="lesson-7-1"></a>

### Example 1: Money at the pizza table

<!--board histogram {"v":[5,8,9,10,10,11,11,12,12,12,13,13,14,14,15,16,17,18,20,22,25,29,34,42,55],"min":0,"max":60,"width":5,"unit":"€"}-->

> **On the board**
>
> Values: 5, 8, 9, 10, 10, 11, 11, 12, 12, 12, 13, 13, 14, 14, 15, 16, 17, 18, 20, 22, 25, 29, 34, 42, 55 €

You ask 25 guests how much they spent. Most spent about **10 to 15 euros**. A few spent a lot. <!--top-->

This isn’t a nice bell. There’s a hill on the left and **a long tail** on the right. <!--b8 b11-->

Data like this are called skewed (pulled to one side). Skewed to the right means: the tail is on the right.

<a id="lesson-7-2"></a>

### Example 2: How long did you wait at the airport?

<!--board dots {"v":[4,5,5,6,6,7,8,9,10,12,15,22,35,50],"min":0,"max":55,"unit":"min","show":["mean","median"],"drag":true}-->

> **On the board**
>
> - **Values:** 4, 5, 5, 6, 6, 7, 8, 9, 10, 12, 15, 22, 35, 50 min

Waiting can’t be shorter than 0, but it can be very long. So the tail is on the right again.

👉 **Pull the last dots** back to the left, until **the mean and the median** meet.

When they’re far apart, the data are probably skewed. When they meet, that’s a good sign, but no proof. So always look at the picture, too.

<a id="lesson-7-3"></a>

### In short

- **What it tells you:** skewed data have a long tail on one side, so the mean moves away from most people.

| If | It means | So you |
|---|---|---|
| Mean and median are close | Often balanced | Look at the picture, then use mean and SD |
| Mean much higher than median | Tail on the right | Use median and IQR |
| SD bigger than the mean, and no value can be below 0 | Skewed | Don’t trust mean and SD alone |
| SD smaller than the mean | This tells you nothing about the shape | Look at a picture |

- **In a meta-analysis:** programs work best with balanced data. With skewed data, one way out is the log scale. You’ll see it on Venus.

<a id="lesson-7-4"></a>

### In medicine

“Length of stay: mean 6 days, SD 9.” Can this be a nice bell? Then some patients would have stayed minus 3 days! So the data must be skewed, even if the paper doesn’t say it.

You found that out with two numbers, without seeing any patient.

<a id="lesson-7-5"></a>

### Check yourself

**Mean 20, median 8. Where’s the tail?**
- [x] On the right, with the high values — Right.
- [ ] On the left — Then the mean would be lower than the median.
- [ ] There’s none — The two are far apart, so there is one.

**Cost of treatment: mean 900, SD 2,400. What do you think?**
- [ ] A normal bell — Then many costs would be below zero.
- [x] A few very expensive patients — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-8"></a>

## 8. Histogram and box plot

<a id="lesson-8-1"></a>

### Example 1: Drawing the pizza prices

<!--board histogram {"v":[6,7,8,8,9,9,9,10,10,10,10,11,11,11,12,12,13,14,15,19],"min":5,"max":21,"width":2,"unit":"€","slide":[1,8,1]}-->

> **On the board**
>
> Values: 6, 7, 8, 8, 9, 9, 9, 10, 10, 10, 10, 11, 11, 11, 12, 12, 13, 14, 15, 19 €

20 prices in a row are boring to read. So put them in boxes: how many pizzas cost 5 to 7 euros? 7 to 9? And so on.

That’s a histogram. **The highest bar** shows what’s most common. <!--top-->

👉 Now **change the width** of the bars.

Too narrow, and it’s only noise. Too wide, and you see nothing. So always ask how wide the bars are.

<a id="lesson-8-2"></a>

### Example 2: The box with whiskers

<!--board dots {"rows":[{"name":"Hotel A","v":[60,70,75,80,85,90,95,100,115]},{"name":"Hotel B","v":[40,60,90,110,130,150,160,170,190]}],"min":20,"max":200,"unit":"€","show":["median","iqr","whiskers"],"d":0}-->

> **On the board**
>
> - **Hotel A:** 60, 70, 75, 80, 85, 90, 95, 100, 115 €
> - **Hotel B:** 40, 60, 90, 110, 130, 150, 160, 170, 190 €

You want to compare the prices of two hotels in a year. Two histograms are hard to compare. So draw boxes.

**The box** is the middle half, the IQR from before. **The line in it** is the median. The two thin lines go out to the rest. People call them whiskers, like on a cat. <!--iqr median-->

One look, and you know: B is usually more expensive, and you never know how much.

<a id="lesson-8-3"></a>

### In short

- **What it tells you:** a histogram shows the shape. A box plot shows the middle, the half around it, and the rest.

| If | It means | So you |
|---|---|---|
| The box is short | People are similar | The median says a lot |
| The line isn’t in the middle of the box | The data are skewed | Use the median, not the mean |
| Single dots outside the whiskers | Unusual values | Check them |
| Two boxes hardly overlap | The people in the two groups look different | Check how many people there are before you believe it |

- **What a box plot hides:** two hills. If half of the guests pay 10 and half pay 50, the box looks normal. Only the histogram shows it.
- **When to use it:** histogram for one group, box plots to compare groups.
- **Read the note:** whiskers aren’t the same in every paper. Often they stop at 1.5 times the box, and what’s beyond is a dot.

<a id="lesson-8-4"></a>

### In medicine

<!--board dots {"rows":[{"name":"Drug","v":[2,3,3,4,4,5,5,6,8]},{"name":"Placebo","v":[3,5,6,6,7,7,8,8,9]}],"min":0,"max":10,"unit":"pain","show":["median","iqr","whiskers"],"d":0}-->

> **On the board**
>
> - **Drug:** 2, 3, 3, 4, 4, 5, 5, 6, 8 pain
> - **Placebo:** 3, 5, 6, 6, 7, 7, 8, 8, 9 pain

Pain after 8 weeks, in two groups. Read it with me: **the line** is lower with the drug. **The boxes** don’t overlap, but the whiskers do. So the groups differ, but some people on the drug still had more pain than some on placebo. <!--median iqr-->

<a id="lesson-8-5"></a>

### Check yourself

**What does the box in a box plot show?**
- [x] The middle half of the people — Right.
- [ ] All people — Those are in the box and the whiskers together.
- [ ] The mean — The line is the median, not the mean.

**The median line is close to the bottom of the box. What does it tell you?**
- [ ] The data are balanced — Then it would be in the middle.
- [x] The data are skewed — Yes, to the high side.

[↑ Back to the index](#index)

[← Europa](04-europa.md) · [All planets](README.md) · [Saturn →](06-saturn.md)
`;export{e as default};
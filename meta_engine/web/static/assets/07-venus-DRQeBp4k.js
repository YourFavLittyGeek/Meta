var e=`# Venus: Measuring an effect

*About 465 °C by day and by night. No difference is a result, too.*

[← Saturn](06-saturn.md) · [All planets](README.md) · [Pluto →](08-pluto.md)

<a id="index"></a>

**Index: 13 lessons**

1. **[The 2×2 table](#lesson-1)**
   [Example 1: Does garlic keep the vampires away?](#lesson-1-1) · [Example 2: Fill it in yourself](#lesson-1-2) · [In short](#lesson-1-3) · [In medicine](#lesson-1-4) · [Check yourself](#lesson-1-5)
2. **[Risk ratio](#lesson-2)**
   [Example 1: Late pizzas](#lesson-2-1) · [Example 2: Lost suitcases](#lesson-2-2) · [In short](#lesson-2-3) · [In medicine](#lesson-2-4) · [Check yourself](#lesson-2-5)
3. **[Odds ratio](#lesson-3)**
   [Example 1: What are the odds?](#lesson-3-1) · [Example 2: Two groups, two odds](#lesson-3-2) · [In short](#lesson-3-3) · [In medicine](#lesson-3-4) · [Check yourself](#lesson-3-5)
4. **[Odds ratio or risk ratio?](#lesson-4)**
   [Example 1: When they agree and when they don’t](#lesson-4-1) · [Example 2: Which one would you tell your mother?](#lesson-4-2) · [In short](#lesson-4-3) · [In medicine](#lesson-4-4) · [Check yourself](#lesson-4-5)
5. **[Risk difference and NNT](#lesson-5)**
   [Example 1: Sounds great, but…](#lesson-5-1) · [Example 2: Travel insurance](#lesson-5-2) · [In short](#lesson-5-3) · [In medicine](#lesson-5-4) · [Check yourself](#lesson-5-5)
6. **[Incidence rate ratio](#lesson-6)**
   [Example 1: Who breaks more plates?](#lesson-6-1) · [Example 2: Sunburns on holiday](#lesson-6-2) · [In short](#lesson-6-3) · [In medicine](#lesson-6-4) · [Check yourself](#lesson-6-5)
7. **[Hazard ratio, Kaplan-Meier](#lesson-7)**
   [Example 1: How long do the balloons stay up?](#lesson-7-1) · [Example 2: People who left early](#lesson-7-2) · [In short](#lesson-7-3) · [In medicine](#lesson-7-4) · [Check yourself](#lesson-7-5)
8. **[Mean difference](#lesson-8)**
   [Example 1: Who’s faster?](#lesson-8-1) · [Example 2: Two islands in degrees](#lesson-8-2) · [In short](#lesson-8-3) · [In medicine](#lesson-8-4) · [Check yourself](#lesson-8-5)
9. **[SMD: Cohen and Hedges](#lesson-9)**
   [Example 1: Stars and points](#lesson-9-1) · [Example 2: Is half an SD a lot?](#lesson-9-2) · [In short](#lesson-9-3) · [In medicine](#lesson-9-4) · [Check yourself](#lesson-9-5)
10. **[Ratio of means, change](#lesson-10)**
   [Example 1: 20% more cheese](#lesson-10-1) · [Example 2: Before and after the holiday](#lesson-10-2) · [In short](#lesson-10-3) · [In medicine](#lesson-10-4) · [Check yourself](#lesson-10-5)
11. **[One group only](#lesson-11)**
   [Example 1: How many people like Tony’s?](#lesson-11-1) · [Example 2: How many flights are late?](#lesson-11-2) · [In short](#lesson-11-3) · [In medicine](#lesson-11-4) · [Check yourself](#lesson-11-5)
12. **[Adjusted or unadjusted](#lesson-12)**
   [Example 1: Is the new cook better?](#lesson-12-1) · [Example 2: Is the expensive hotel healthier?](#lesson-12-2) · [In short](#lesson-12-3) · [In medicine](#lesson-12-4) · [Check yourself](#lesson-12-5)
13. **[Why we use the log scale](#lesson-13)**
   [Example 1: Double and half](#lesson-13-1) · [Example 2: Read the numbers under the plot](#lesson-13-2) · [In short](#lesson-13-3) · [In medicine](#lesson-13-4) · [Check yourself](#lesson-13-5)

---

<a id="lesson-1"></a>

## 1. The 2×2 table

<a id="lesson-1-1"></a>

### Example 1: Does garlic keep the vampires away?

<!--board table {"head":["","Bad date","Good date","Together"],"rows":[["Pizza with garlic","12","8","20"],["Pizza without garlic","5","15","20"]]}-->

> **On the board**
>
> |  | Bad date | Good date | Together |
> | --- | --- | --- | --- |
> | Pizza with garlic | 12 | 8 | 20 |
> | Pizza without garlic | 5 | 15 | 20 |

Tony wants to know if garlic pizza ruins a date. He asks 40 guests the next day.

He draws a small table. **The rows** are what people did: garlic or no garlic. **The columns** are what happened: bad or good date. <!--c0 h-->

Now read one box with me: **12** people had garlic and a bad date. <!--r0c1-->

Two rows, two columns, four boxes. That’s why it’s called a 2×2 table (you say “two by two”).

<a id="lesson-1-2"></a>

### Example 2: Fill it in yourself

<!--board table {"head":["","Sunburn","No sunburn","Together"],"rows":[["Sun cream","4","26","30"],["No sun cream","15","15","30"]],"hide":[[0,2],[1,1],[1,3]]}-->

> **On the board**
>
> |  | Sunburn | No sunburn | Together |
> | --- | --- | --- | --- |
> | Sun cream | 4 | 26 | 30 |
> | No sun cream | 15 | 15 | 30 |

60 people went to the beach. 30 used sun cream, and 4 of them got burned. 30 didn’t use any, and half of them got burned.

👉 Work out the missing boxes in your head. Then **tap them**.

You only need two numbers for each group: how many had it, and how many people there were. The rest follows.

<a id="lesson-1-3"></a>

### In short

- **What it tells you:** the 2×2 table shows how many people in each group had the event (the thing you count).

| If | It means | So you |
|---|---|---|
| You know events and group size for both groups | You have everything | Can calculate every effect |
| You only have percentages | You can work back to the people | Multiply with the group size, and round |
| A box is 0 | Some effects can’t be calculated directly | See “Rare events and zeros” on Jupiter |

- **What you give the program:** events and total, for both groups. Four numbers.
- **Careful:** don’t mix up “event” and “no event”. It turns the whole result around.

<a id="lesson-1-4"></a>

### In medicine

<!--board table {"head":["","Heart attack","No heart attack","Together"],"rows":[["Drug","10","190","200"],["Placebo","20","180","200"]]}-->

> **On the board**
>
> |  | Heart attack | No heart attack | Together |
> | --- | --- | --- | --- |
> | Drug | 10 | 190 | 200 |
> | Placebo | 20 | 180 | 200 |

“10 of 200 patients on the drug and 20 of 200 on placebo had a heart attack.” One sentence, and **you have the whole table**. <!--c1 c3-->

In the next lessons, we get four different answers out of this one table.

<a id="lesson-1-5"></a>

### Check yourself

**“15 of 50 had a side effect.” How many had none?**
- [x] 35 — Right.
- [ ] 15 — Those had one.
- [ ] 50 — That’s everybody.

**Which numbers do you type into the program?**
- [x] Events and total in each group — Yes.
- [ ] Only the percentages — Then it doesn’t know how many people there were.

[↑ Back to the index](#index)

---

<a id="lesson-2"></a>

## 2. Risk ratio

<a id="lesson-2-1"></a>

### Example 1: Late pizzas

<!--board people {"groups":[{"name":"New driver","n":20,"on":5},{"name":"Old driver","n":20,"on":10}],"on":"late","off":"on time","show":["rr"]}-->

> **On the board**
>
> - **New driver:** 5 of 20 late
> - **Old driver:** 10 of 20 late

Tony has a new driver. **5 of 20** pizzas are late. With the old driver, it was **10 of 20**. Is he better? <!--yes-->

The risk (the share of people it happens to) is 25% with the new one and 50% with the old one. Now divide them: 25 by 50 is **0.5**. <!--rr-->

In words: with the new driver, you wait half as often. That’s the risk ratio, or RR.

👉 **Tap some pizzas** until the risk ratio is 1. What do you notice?

At 1, both are late equally often. So **1 means no difference**. Remember this 1, it comes back all the time. <!--rr-->

<a id="lesson-2-2"></a>

### Example 2: Lost suitcases

<!--board people {"groups":[{"name":"Airline A","n":50,"on":6},{"name":"Airline B","n":50,"on":2}],"on":"lost","off":"arrived","show":["rr"]}-->

> **On the board**
>
> - **Airline A:** 6 of 50 lost
> - **Airline B:** 2 of 50 lost

Airline A lost 6 of 50 suitcases, and B lost 2 of 50. **The risk ratio is 3**: with A, it happens three times as often. <!--rr-->

Sounds terrible! But look at **the dots**: nearly all suitcases arrived, with both. So always ask “three times of what?” <!--no-->

<a id="lesson-2-3"></a>

### In short

- **What it tells you:** how many times as often something happens in one group, compared with the other.

| If | It means | So you |
|---|---|---|
| RR = 1 | The same in both groups | No difference |
| RR = 0.5 | Half as often | The first group is better off, if the event is bad |
| RR = 2 | Twice as often | The first group is worse off, if the event is bad |
| The interval includes 1 | It could be the same | Say you’re not sure |

- **What you give it:** events and total for both groups.
- **Always with a time:** “half the risk within one year”. Without the time, a risk means little.
- **When to use it:** for yes or no outcomes in trials and cohorts. It’s the easiest one to explain.

<a id="lesson-2-4"></a>

### In medicine

<!--board people {"groups":[{"name":"Drug","n":200,"on":10},{"name":"Placebo","n":200,"on":20}],"on":"heart attack","off":"none","show":["rr"],"still":true}-->

> **On the board**
>
> - **Drug:** 10 of 200 heart attack
> - **Placebo:** 20 of 200 heart attack

Our heart drug: 10 of 200 against 20 of 200. The risk ratio is 0.5. So the drug cuts the risk in half.

You can also say it like this: 0.5 means 50% less. And 0.8 would be 20% less. That’s the relative risk reduction.

<a id="lesson-2-5"></a>

### Check yourself

**RR = 0.75 for infections with a new soap. What does it mean?**
- [x] 25% fewer infections with the new soap — Right.
- [ ] 75% fewer infections — 0.75 is what’s left.
- [ ] 75% of people get an infection — It compares, it doesn’t count.

**RR = 1.02, interval 0.80 to 1.30. What do you say?**
- [x] No clear difference — Yes, 1 is inside.
- [ ] The risk is higher — Only by a hair, and it could be lower.

[↑ Back to the index](#index)

---

<a id="lesson-3"></a>

## 3. Odds ratio

<a id="lesson-3-1"></a>

### Example 1: What are the odds?

<!--board people {"groups":[{"name":"Friends at the party","n":10,"on":2}],"on":"wants pineapple","off":"never!","show":["odds"]}-->

> **On the board**
>
> - **Friends at the party:** 2 of 10 wants pineapple

10 friends order pizza. 2 want pineapple, 8 say never.

The risk is 2 of **10**: out of everybody. The odds are 2 to **8**: those who do against those who don’t. That’s how people talk about bets. <!--share-->

👉 **Tap the dots** until 5 want pineapple. What are the odds now?

5 to 5, so the odds are 1. Yes and no are equally likely.

<a id="lesson-3-2"></a>

### Example 2: Two groups, two odds

<!--board people {"groups":[{"name":"Hotel A","n":20,"on":5},{"name":"Hotel B","n":20,"on":10}],"on":"noisy night","off":"quiet","show":["odds","or","rr"]}-->

> **On the board**
>
> - **Hotel A:** 5 of 20 noisy night
> - **Hotel B:** 10 of 20 noisy night

In hotel A, 5 nights were noisy and 15 quiet. That’s odds of **0.33**. In B it’s 10 to 10, so **1**. <!--share-->

Divide them, and you get **the odds ratio: 0.33**. Now look at the risk ratio next to it: 0.5. Same nights, other number! <!--or rr-->

Neither is wrong. They count in different ways. But you must know which one you’re looking at.

<a id="lesson-3-3"></a>

### In short

- **What it tells you:** the odds ratio compares the odds of two groups. 1 means no difference, just like the RR.

| If | It means | So you |
|---|---|---|
| OR = 1 | The same odds | No difference |
| OR below 1 | Less likely in the first group | Good, if the event is bad |
| OR above 1 | More likely in the first group | Bad, if the event is bad |
| The event is rare in both groups, under about 10% | OR and RR are nearly the same, if the effect isn’t huge | Can read it like a RR |
| The event is common | The OR looks more extreme than the RR | Don’t say “times as likely” |

- **What you give it:** the same four numbers from the 2×2 table.
- **When to use it:** in case-control studies you have no choice, and regression programs give you odds ratios.

<a id="lesson-3-4"></a>

### In medicine

A paper writes: “OR 0.33, so the drug makes infection three times less likely.” But infections were common, 50% with placebo. The risk ratio is only 0.5: half as likely, not a third. A very common mistake!

<a id="lesson-3-5"></a>

### Check yourself

**3 of 12 people are ill. What are the odds?**
- [ ] 3 to 12 — That’s with everybody. Odds are against the healthy ones.
- [x] 3 to 9 — Right.

**OR = 2.0, and the event is very common. Can you say “twice as likely”?**
- [ ] Yes — Only when the event is rare.
- [x] No, the risk ratio is smaller than that — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-4"></a>

## 4. Odds ratio or risk ratio?

<a id="lesson-4-1"></a>

### Example 1: When they agree and when they don’t

<!--board people {"groups":[{"name":"New oven","n":100,"on":2},{"name":"Old oven","n":100,"on":4}],"on":"burned","off":"fine","show":["rr","or"]}-->

> **On the board**
>
> - **New oven:** 2 of 100 burned
> - **Old oven:** 4 of 100 burned

Tony burns very few pizzas: 2 of 100 with the new oven, and 4 of 100 with the old one. Look: **RR and OR** are nearly the same. <!--rr or-->

👉 Now make a disaster. **Tap many dots** in both groups, so that about half are burned. Watch the two numbers move apart.

Rare event: they’re twins. Common event: the odds ratio runs away.

<a id="lesson-4-2"></a>

### Example 2: Which one would you tell your mother?

<!--board cards {"cards":[["“The risk is half as big”","She understands at once.","good"],["“The odds are a third”","“What are odds?”","bad"]]}-->

> **On the board**
>
> - **“The risk is half as big”:** She understands at once.
> - **“The odds are a third”:** “What are odds?”

👉 **Tap both sentences.**

So when you can choose, take the risk ratio. It’s how people think.

But sometimes you can’t. Say you pick 100 people with a stomach ache and 100 without, and ask what they ate. You chose how many are ill, so there’s no real risk to calculate. Only the odds ratio works then.

<a id="lesson-4-3"></a>

### In short

- **What it tells you:** both compare two groups. They differ only when the event is common.

| If | It means | So you |
|---|---|---|
| A trial or a cohort | You know the real risk | Use the risk ratio |
| A case-control study | You don’t know the risk | Use the odds ratio |
| The results come from logistic regression | It gives odds ratios | Take the odds ratio |
| Some studies give RR, others only OR | You can’t mix them | Turn them into the same kind first |

- **Never mix** ORs and RRs in one forest plot, unless you’ve converted them. For that, you need the risk in the comparison group.

<a id="lesson-4-4"></a>

### In medicine

In your meta-analysis, eight trials give events and totals. You can calculate the RR for all of them. Two others only give an adjusted OR. The event is rare, about 3%. So the OR is close enough to the RR, but you say so in the paper, and you test the result without these two.

<a id="lesson-4-5"></a>

### Check yourself

**You have a case-control study. Which one?**
- [x] Odds ratio — Right.
- [ ] Risk ratio — You don’t know the real risk there.

**The event happens to 60% of people. RR is 0.7. What about the OR?**
- [ ] About 0.7, too — Only for rare events.
- [x] It’s further away from 1 — Yes, it looks more extreme.

[↑ Back to the index](#index)

---

<a id="lesson-5"></a>

## 5. Risk difference and NNT

<a id="lesson-5-1"></a>

### Example 1: Sounds great, but…

<!--board people {"groups":[{"name":"With a lucky napkin","n":100,"on":1},{"name":"Without","n":100,"on":2}],"on":"tomato on the shirt","off":"clean","show":["rr","rd","nnt"]}-->

> **On the board**
>
> - **With a lucky napkin:** 1 of 100 tomato on the shirt
> - **Without:** 2 of 100 tomato on the shirt

Tony sells lucky napkins. “They cut stains **in half**!” It’s true, the risk ratio is 0.5. <!--rr-->

But look at the people. It’s 1 of 100 instead of 2 of 100. **The difference** is just one person in 100. <!--rd-->

So 100 people must buy a napkin to save **one** shirt. That’s the number needed to treat, short NNT. <!--nnt-->

👉 Now **change the dots** to 20 and 40. Same ratio. What happens to the NNT?

It drops to 5. Same “in half”, but now it’s really worth it!

<a id="lesson-5-2"></a>

### Example 2: Travel insurance

<!--board calc {"sum":"nnt","slides":[["With insurance, trips that went wrong",0,50,1,2," in 100"],["Without it",0,50,1,4," in 100"]]}-->

> **On the board**
>
> Sliders you can move:
>
> - With insurance, trips that went wrong: 2 in 100
> - Without it: 4 in 100

👉 **Play with the two numbers** and find out when the insurance is worth it.

A small NNT is good: you help somebody quickly. A big NNT means a lot of people pay, and few gain.

<a id="lesson-5-3"></a>

### In short

- **What they tell you:** the risk difference says how many fewer people have the event. The NNT says how many you must treat to help one.

| If | It means | So you |
|---|---|---|
| NNT = 5 | Treat 5, and one is helped | That’s strong |
| NNT = 200 | Treat 200 to help one | Ask about harms and costs |
| The treatment does harm | It’s called NNH, number needed to harm | You want this one to be big |
| The interval includes 0 | Maybe no difference at all | Don’t give a single NNT |

- **When to use it:** to explain a result to a patient. In the meta-analysis itself, ratios usually behave better.
- **Always say the time:** “treat 20 people for 5 years”.

<a id="lesson-5-4"></a>

### In medicine

<!--board calc {"sum":"nnt","slides":[["Heart attacks with the drug",0,30,1,5," in 100"],["Without it",0,30,1,10," in 100"]]}-->

> **On the board**
>
> Sliders you can move:
>
> - Heart attacks with the drug: 5 in 100
> - Without it: 10 in 100

Our heart drug: 5% instead of 10% within 5 years. The difference is 5 in 100, so the NNT is 20. Twenty people take it for 5 years, and on average one heart attack is prevented.

For people with a low risk, say 1% instead of 2%, the ratio is the same, but the NNT is 100. So the same drug is worth more for people with a high risk.

<a id="lesson-5-5"></a>

### Check yourself

**The risk goes from 30% to 20%. What’s the NNT?**
- [x] 10 — Right: 10 fewer in 100.
- [ ] 100 — That would be 1 fewer in 100.
- [ ] 1.5 — That’s closer to the ratio.

**“Cuts the risk by 50%!” What do you ask?**
- [x] 50% of what? — Exactly.
- [ ] Where can I buy it? — First ask how big the risk was.

[↑ Back to the index](#index)

---

<a id="lesson-6"></a>

## 6. Incidence rate ratio

<a id="lesson-6-1"></a>

### Example 1: Who breaks more plates?

<!--board calc {"sum":"rate","slides":[["Plates broken",0,40,1,10],["Years worked",1,40,1,10]]}-->

> **On the board**
>
> Sliders you can move:
>
> - Plates broken: 10
> - Years worked: 10

Waiter Tom broke 10 plates, and Lea broke 5. Is Tom worse? Wait. Tom has worked for 10 years, Lea for one.

You need to count the time, too. So: how many plates **for each year of work**? That’s a rate. <!--rate-->

👉 **Give them more time** with the same number of plates. What happens to the rate?

A person-year is one person for one year. Tom: 10 plates in 10 years, so 1 each year. Lea: 5 plates in 1 year, so 5 each year. Tom is the careful one!

<a id="lesson-6-2"></a>

### Example 2: Sunburns on holiday

Ten friends go to the sea. Some stay 3 days, others 3 weeks. Who got more sunburns? The ones who stayed longer, of course.

So you add up the days of all people: that’s person-time. Then you divide the sunburns by it. Now it’s fair.

If you divide the rate of one group by the rate of another, you get the incidence rate ratio, short IRR. And 1 means the same again.

<a id="lesson-6-3"></a>

### In short

- **What it tells you:** how often something happens for the same amount of time, compared between two groups.

| If | It means | So you |
|---|---|---|
| IRR = 1 | Same speed in both groups | No difference |
| IRR = 0.6 | 40% fewer events in the same time | Good, if the event is bad |
| People were followed for different times | Simple risks aren’t fair | Use rates |
| One person can have the event many times | You count events, not people | Use rates |

- **What you give it:** the number of events and the person-time, for both groups.
- **Careful:** if a few people have most of the events (one person falls 20 times), simple methods look too sure. The program can correct for that.

<a id="lesson-6-4"></a>

### In medicine

“Falls in a nursing home: 30 in 100 person-years with training, 50 without.” One old person can fall five times, and some people move away early. So you use rates, and the IRR is 0.6.

<a id="lesson-6-5"></a>

### Check yourself

**5 people are followed for 2 years each. How many person-years is that?**
- [x] 10 — Right.
- [ ] 5 — That’s only the people.
- [ ] 2 — That’s only the time.

**When is a rate better than a risk?**
- [x] When people are followed for different lengths of time — Yes.
- [ ] When the numbers look nicer — No!

[↑ Back to the index](#index)

---

<a id="lesson-7"></a>

## 7. Hazard ratio, Kaplan-Meier

<a id="lesson-7-1"></a>

### Example 1: How long do the balloons stay up?

<!--board plot {"x":[0,24],"y":[0,100],"xn":"hours after the party","yn":"balloons still up, %","at":6,"step":1,"unit":"%","lines":[{"name":"good balloons","step":true,"pts":[[0,100],[5,95],[9,85],[13,75],[17,65],[21,55],[24,50]]},{"name":"cheap balloons","step":true,"pts":[[0,100],[2,90],[4,75],[7,60],[10,45],[14,30],[18,20],[22,10],[24,10]]}]}-->

> **On the board**
>
> A picture. Across: hours after the party. Up: balloons still up, %.
>
> - **good balloons:** (0, 100), (5, 95), (9, 85), (13, 75), (17, 65), (21, 55), (24, 50)
> - **cheap balloons:** (0, 100), (2, 90), (4, 75), (7, 60), (10, 45), (14, 30), (18, 20), (22, 10), (24, 10)

After a party at Tony’s, balloons fall down one by one. You look every hour and draw how many are still up.

At the start it’s 100%. Each time one falls, **the line takes a step down**. <!--l0 l1-->

👉 **Move through the night.** How many cheap ones are still up after 12 hours?

This staircase is a Kaplan-Meier curve. Two scientists, you don’t need to know more. The higher line is doing better.

<a id="lesson-7-2"></a>

### Example 2: People who left early

<!--board plot {"x":[0,14],"y":[0,100],"xn":"days of holiday","yn":"no sunburn yet, %","at":4,"step":1,"unit":"%","v":7,"lines":[{"name":"sun cream","step":true,"pts":[[0,100],[4,92],[8,84],[12,75],[14,75]]},{"name":"no cream","step":true,"pts":[[0,100],[1,85],[2,70],[4,50],[6,38],[9,25],[13,18],[14,18]]}]}-->

> **On the board**
>
> A picture. Across: days of holiday. Up: no sunburn yet, %.
>
> - **sun cream:** (0, 100), (4, 92), (8, 84), (12, 75), (14, 75)
> - **no cream:** (0, 100), (1, 85), (2, 70), (4, 50), (6, 38), (9, 25), (13, 18), (14, 18)

You ask 40 tourists: when did you get your first sunburn? But some fly home **on day 7**, without one. Would they have got one later? Nobody knows. <!--vline-->

You don’t throw them out. You count them until day 7, and then they leave the picture. That’s called censoring (you know it only up to a certain day).

And how do you compare the two lines in one number? With the hazard ratio, HR. It says: among those who are still free of it, how fast does it happen in one group compared with the other? This speed is called the hazard.

<a id="lesson-7-3"></a>

### In short

- **What it tells you:** the curve shows who’s still free of the event over time. The hazard ratio compares the two curves in one number.

| If | It means | So you |
|---|---|---|
| HR = 1 | The event comes equally fast | No difference |
| HR = 0.7 | The hazard is 30% lower | Good, if the event is bad |
| HR = 1.5 | The hazard is 50% higher | Bad, if the event is bad |
| The two curves cross | One is better early, the other one later | One HR doesn’t tell the story |

- **What you give it:** the HR and its confidence interval, from the paper.
- **When to use it:** when it matters **when** something happens, like death or a cancer that comes back.
- **Careful:** HR 0.5 doesn’t mean living twice as long, and it doesn’t mean half as many deaths in the end. Read the curves for that.
- **What it expects:** that the ratio stays about the same all the time (proportional hazards), and that people don’t leave because they’re about to have the event.

<a id="lesson-7-4"></a>

### In medicine

<!--board plot {"x":[0,60],"y":[0,100],"note":"Drawn as smooth lines to make reading easier. Real Kaplan-Meier curves go down in steps.","xn":"months","yn":"alive, %","at":24,"step":1,"unit":"%","h":50,"lines":[{"name":"new drug","pts":[[0,100],[12,88],[24,74],[36,62],[48,50],[60,42]]},{"name":"old drug","pts":[[0,100],[12,80],[24,60],[36,42],[48,30],[60,22]]}]}-->

> **On the board**
>
> A picture. Across: months. Up: alive, %.
>
> - **new drug:** (0, 100), (12, 88), (24, 74), (36, 62), (48, 50), (60, 42)
> - **old drug:** (0, 100), (12, 80), (24, 60), (36, 42), (48, 30), (60, 22)
>
> Drawn as smooth lines to make reading easier. Real Kaplan-Meier curves go down in steps.

👉 Find **where each line reaches 50%**. That’s the median survival: half of the patients are still alive.

With the new drug, it’s about 48 months. With the old one, about 31.

<a id="lesson-7-5"></a>

### Check yourself

**HR = 0.6 for death. What does it mean?**
- [x] The hazard of dying is 40% lower: among those still alive, deaths come more slowly — Right.
- [ ] 40% fewer patients die in the end — Not the same. For that, compare the curves at one point in time.
- [ ] 60% of the patients die — It compares, it doesn’t count.
- [ ] They live 60% longer — A hazard ratio isn’t about how long.

**A patient moves away after 2 years, healthy. What do you do?**
- [ ] Throw out all their data — You know two good years about them!
- [x] Count them until they left — Yes, that’s censoring.

[↑ Back to the index](#index)

---

<a id="lesson-8"></a>

## 8. Mean difference

<a id="lesson-8-1"></a>

### Example 1: Who’s faster?

<!--board dots {"rows":[{"name":"Tony","v":[22,24,25,26,27,28,30]},{"name":"Mario","v":[28,31,33,34,35,37,40]}],"min":15,"max":45,"unit":"min","show":["mean"],"d":0,"drag":true}-->

> **On the board**
>
> - **Tony:** 22, 24, 25, 26, 27, 28, 30 min
> - **Mario:** 28, 31, 33, 34, 35, 37, 40 min

You time seven pizzas from Tony and seven from Mario. **Tony’s mean** is 26 minutes, **Mario’s** is 34. <!--mean-->

34 minus 26 is 8. So Tony is 8 minutes faster on average. That’s the mean difference, MD. Really, that’s all.

👉 **Drag the dots** until both means are equal. The difference is then 0.

So here, **0 means no difference**. Not 1, as with ratios! You subtract, you don’t divide.

<a id="lesson-8-2"></a>

### Example 2: Two islands in degrees

Island A has 27 °C, island B has 24 °C. The mean difference is 3 °C. Everybody understands it, because it’s in degrees.

That’s the best thing about the MD: it keeps its unit. Minutes, degrees, kilos, points.

<a id="lesson-8-3"></a>

### In short

- **What it tells you:** how far apart the averages of two groups are, in the real unit.

| If | It means | So you |
|---|---|---|
| MD = 0 | Same average | No difference |
| MD = −5 mmHg | 5 points lower in the first group | Good for blood pressure |
| The interval includes 0 | It could be the same | Say you’re not sure |
| Studies use different scales | You can’t mix minutes and points | Use the SMD, next lesson |

- **What you give it:** the mean, the SD and the number of people, for both groups. Six numbers.

<a id="lesson-8-4"></a>

### In medicine

<!--board forest {"rows":[["Trial 1",-6,-9,-3],["Trial 2",-4,-6.5,-1.5],["Trial 3",-5,-7.2,-2.8]],"min":-12,"max":4,"ticks":[-12,-8,-4,0,4],"left":"drug better","right":"placebo better","show":["diamond"]}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Trial 1 | -6 | -9 | -3 |
> | Trial 2 | -4 | -6.5 | -1.5 |
> | Trial 3 | -5 | -7.2 | -2.8 |
>
> Left: drug better. Right: placebo better.

Three trials of a blood pressure drug. All measure in mmHg, so you can use the MD.

**The diamond** says: about 5 points lower. A doctor can do something with that. <!--diamond-->

<a id="lesson-8-5"></a>

### Check yourself

**MD = −2 days in hospital, CI −3 to −1. What does it mean?**
- [x] The first group goes home about 2 days earlier — Right.
- [ ] There’s no difference — 0 isn’t in the interval.

**Which number means “no difference” for an MD?**
- [ ] 1 — That’s for ratios.
- [x] 0 — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-9"></a>

## 9. SMD: Cohen and Hedges

<a id="lesson-9-1"></a>

### Example 1: Stars and points

<!--board table {"head":["Website","Tony","Mario","Difference","SD"],"rows":[["Stars, 1 to 5","4.5","4.0","0.5","1"],["Points, 0 to 100","80","70","10","20"]]}-->

> **On the board**
>
> | Website | Tony | Mario | Difference | SD |
> | --- | --- | --- | --- | --- |
> | Stars, 1 to 5 | 4.5 | 4.0 | 0.5 | 1 |
> | Points, 0 to 100 | 80 | 70 | 10 | 20 |

One website gives stars from 1 to 5, and another gives points from 0 to 100. Tony is ahead by **0.5 stars** and by **10 points**. How do you put that together? <!--c3-->

You can’t add stars and points. But look at **the SD**: how different are the scores usually? <!--c4-->

0.5 stars is half of the usual distance, 1. And 10 points is half of 20. So both websites say the same: **half an SD**. <!--c3 c4-->

That’s the SMD, the standardised mean difference: the difference, counted in SDs. Now the unit is gone, and you can compare.

<a id="lesson-9-2"></a>

### Example 2: Is half an SD a lot?

<!--board bell {"curves":[{"name":"Hotel A","m":0,"sd":1},{"name":"Hotel B","m":0.5,"sd":1}],"min":-4,"max":4,"unit":"SD","mean":true,"step":0.1}-->

> **On the board**
>
> - **Hotel A:** mean 0, SD 1 SD
> - **Hotel B:** mean 0.5, SD 1 SD

Two hotels, and two hills of scores. They’re half an SD apart. See how much **they overlap**? <!--curves-->

👉 **Move hotel A** to the left. When do you see two separate hills?

At 0.2 you hardly notice it. At 0.8 you see it at once.

<a id="lesson-9-3"></a>

### In short

- **What it tells you:** how far apart two groups are, counted in SDs. So you can put different scales together.

| If | It means | So you |
|---|---|---|
| About 0.2 | Small | Can still matter, for example for deaths or cheap treatments |
| About 0.5 | Medium | Check with a real scale if patients feel it |
| 0.8 or more | Large | Check if it’s too good to be true |
| 0 | No difference | Same average |

- **When to use it:** when studies measure the same thing with different scales, like two pain scores.
- **What you give it:** mean, SD and number of people, for both groups.
- **The names:** Cohen’s d and Hedges’ g are two versions, named after scientists. Hedges’ g is a bit fairer in small studies, so take that one.
- **Careful with direction:** on one scale, high is good. On another, high is bad. Turn one around first!

<a id="lesson-9-4"></a>

### In medicine

<!--board scale {"name":"SMD","min":0,"max":1.4,"v":0.3,"d":1,"step":0.1,"zones":[[0.35,"small","The two hills overlap a lot. Can still matter."],[0.65,"medium","The hills overlap less. Do patients feel it? The SMD can’t tell."],[1.4,"large","The hills are far apart. Check if it’s too good to be true."]]}-->

> **On the board**
>
> | SMD |  | What it means |
> | --- | --- | --- |
> | 0 to 0.35 | small | The two hills overlap a lot. Can still matter. |
> | 0.35 to 0.65 | medium | The hills overlap less. Do patients feel it? The SMD can’t tell. |
> | 0.65 to 1.4 | large | The hills are far apart. Check if it’s too good to be true. |

Three trials on depression use three questionnaires. With the SMD, they fit in one forest plot.

👉 **Move the value** and read it. These limits are only a rough guide.

<a id="lesson-9-5"></a>

### Check yourself

**Trial 1 measures pain from 0 to 10, trial 2 from 0 to 100. What do you use?**
- [ ] Mean difference — You’d mix two scales.
- [x] SMD — Right.

**SMD = 0.1. What do you think?**
- [x] Very small — Yes.
- [ ] 10% better — It’s counted in SDs, not percent.

[↑ Back to the index](#index)

---

<a id="lesson-10"></a>

## 10. Ratio of means, change

<a id="lesson-10-1"></a>

### Example 1: 20% more cheese

<!--board cards {"cards":[["Tony: 120 g, Mario: 100 g","20 g more. That’s the difference."],["120 divided by 100","1.2, so 20% more. That’s the ratio of means."]]}-->

> **On the board**
>
> - **Tony: 120 g, Mario: 100 g:** 20 g more. That’s the difference.
> - **120 divided by 100:** 1.2, so 20% more. That’s the ratio of means.

You can say it in two ways.

👉 **Tap both.** Which one is easier to understand?

The ratio of means, ROM, divides the two averages. 1 means the same, and 1.2 means 20% more. It works for things with a real zero, like grams, minutes or euros. Not for degrees Celsius: 20 °C isn’t twice as warm as 10 °C.

<a id="lesson-10-2"></a>

### Example 2: Before and after the holiday

<!--board table {"head":["","Before","After","Change"],"rows":[["At the sea","6","8","+2"],["At home","5","6","+1"]],"note":"How rested people feel, 0 to 10"}-->

> **On the board**
>
> |  | Before | After | Change |
> | --- | --- | --- | --- |
> | At the sea | 6 | 8 | +2 |
> | At home | 5 | 6 | +1 |
>
> How rested people feel, 0 to 10

People at the sea feel 8 after the holiday, those at home 6. So the sea wins by 2?

But look at **before**: the sea people already felt better at the start! So compare **the change**: +2 against +1. Now it’s only 1. <!--c1 c3-->

If chance decided who goes where, the groups start about equal, and both ways give nearly the same answer.

<a id="lesson-10-3"></a>

### In short

- **What they tell you:** ROM says how many percent more or less. The change says how much people moved from where they started.

| If | It means | So you |
|---|---|---|
| ROM = 1 | Same average | No difference |
| ROM = 0.8 | 20% lower | Easy to explain |
| Studies report the end value | Use it as an MD | Fine in randomised trials |
| Studies report the change | Also an MD | You can pool both kinds, but not in an SMD |

- **Careful:** the SD of the change isn’t the SD of the end value. If it’s missing, don’t just take the other one.

<a id="lesson-10-4"></a>

### In medicine

“Hospital costs: ratio of means 0.85.” So 15% cheaper, in any country and any currency. Very handy, because euros and dollars don’t need to be converted.

<a id="lesson-10-5"></a>

### Check yourself

**ROM = 1.3 for walking distance. What does it mean?**
- [x] 30% further than the other group — Right.
- [ ] 1.3 km further — It has no unit.

**One trial gives end values, another one changes. Can you pool them as an MD?**
- [x] Yes, in randomised trials — Right.
- [ ] Never — You can, just not as an SMD.

[↑ Back to the index](#index)

---

<a id="lesson-11"></a>

## 11. One group only

<a id="lesson-11-1"></a>

### Example 1: How many people like Tony’s?

<!--board bars {"bars":[["Monday, 45 of 50",90],["Tuesday, 16 of 20",80],["Wednesday, 85 of 100",85]],"unit":"%","max":100}-->

> **On the board**
>
> |  | % |
> | --- | --- |
> | Monday, 45 of 50 | 90 |
> | Tuesday, 16 of 20 | 80 |
> | Wednesday, 85 of 100 | 85 |

You don’t compare anything. You only ask: how many guests are happy?

That’s a proportion (a share of all). Three days, three shares. Put together, about 86% are happy.

Why not just add them up, 146 of 170? Then you act as if all guests came on one single day. A program also asks if **the days** are really different, and gives an honest range. <!--b0 b1 b2-->

<a id="lesson-11-2"></a>

### Example 2: How many flights are late?

You ask five airports. 0%, 2%, 3%, 8%, 1%. Close to zero, the usual maths gets confused: it could say “minus 1% are late”. Nobody has minus one late flight!

So the program first moves the numbers to another scale, does its work there, and moves back. You only see the end.

<a id="lesson-11-3"></a>

### In short

- **What it tells you:** how common something is, from many studies without a comparison group.

| If | It means | So you |
|---|---|---|
| The question is “how many?” | You don’t need a second group | Pool proportions |
| Values close to 0% or 100% | Simple averages fail | Let the program change the scale |
| Studies are very different | Common here, I² is often very high | Show the prediction interval, and explain why |

- **What you give it:** events and total for each study. Only two numbers.
- **Careful:** without a comparison, you can’t say that something works.

<a id="lesson-11-4"></a>

### In medicine

“How many people have back pain?” Ten countries, ten numbers. Or: “How many patients had a complication after this surgery?” Both are questions about one group.

But “80% got better with our tea” proves nothing. Maybe 80% get better without it, too.

<a id="lesson-11-5"></a>

### Check yourself

**90% of patients liked the treatment. Does it work?**
- [ ] Yes, 90%! — Compared with what?
- [x] We can’t say, there’s no other group — Right.

**What do you need for each study?**
- [x] How many had it, and how many there were — Yes.
- [ ] Two groups with means and SDs — That’s for comparing.

[↑ Back to the index](#index)

---

<a id="lesson-12"></a>

## 12. Adjusted or unadjusted

<a id="lesson-12-1"></a>

### Example 1: Is the new cook better?

<!--board table {"head":["","Weekday","Weekend","All together"],"rows":[["Old cook","9 of 10 happy","50 of 90 happy","59%"],["New cook","80 of 90 happy","5 of 10 happy","85%"]]}-->

> **On the board**
>
> |  | Weekday | Weekend | All together |
> | --- | --- | --- | --- |
> | Old cook | 9 of 10 happy | 50 of 90 happy | 59% |
> | New cook | 80 of 90 happy | 5 of 10 happy | 85% |

New cook: 85% happy. Old cook: 59%. So the new one is much better? <!--c3-->

Look closer. On **weekdays**, both are about the same, 90% and 89%. On **the weekend**, too. But the old cook worked nearly always at the weekend, when it’s crowded! <!--c1 c2-->

So it wasn’t the cook, it was the weekend. If you compare only the same days, the difference is almost gone. That’s adjusting.

<a id="lesson-12-2"></a>

### Example 2: Is the expensive hotel healthier?

<!--board sort {"bins":["Adjust for it","No need"],"items":[["Age of the guests",0,"Right. Older people are ill more often."],["Smoking",0],["The colour of their suitcase",1],["Money",0,"Yes, money changes a lot of things."]]}-->

> **On the board**
>
> - **Adjust for it:** Age of the guests; Smoking; Money
> - **No need:** The colour of their suitcase

People in expensive hotels are less often ill. Before you believe it, think: what else is different about them?

👉 **What should the study take into account?**

<a id="lesson-12-3"></a>

### In short

- **What it tells you:** an unadjusted result is the plain comparison. An adjusted one tries to take away other differences.

| If | It means | So you |
|---|---|---|
| A randomised trial | The groups are similar anyway | Unadjusted is mostly fine |
| An observational study | The groups differ | Usually take the adjusted result, if they adjusted for the right things |
| Adjusted and unadjusted are very different | Something was mixed in | Look what it was |
| Every study adjusts for other things | They aren’t the same any more | Say it, and test it |

- **Not more is better:** never adjust for something that the treatment itself changed. If a drug works by lowering blood pressure, and you adjust for blood pressure, you hide the effect.
- **Which one to take:** decide it in the plan. Choose the most important confounders before you see the results.

<a id="lesson-12-4"></a>

### In medicine

A cohort says: coffee drinkers get more lung cancer, RR 1.8. Adjusted for smoking: RR 1.0. The coffee was innocent. Coffee drinkers just smoked more.

<a id="lesson-12-5"></a>

### Check yourself

**An observational study gives both. Which one do you usually take?**
- [ ] The one with the bigger effect — Never choose by the result!
- [x] The adjusted one — Right.

**Can adjusting remove every problem?**
- [ ] Yes — Only what they knew and measured.
- [x] No, only for things they measured — Yes.

[↑ Back to the index](#index)

---

<a id="lesson-13"></a>

## 13. Why we use the log scale

<a id="lesson-13-1"></a>

### Example 1: Double and half

<!--board plot {"x":[0,5],"y":[0,1],"xn":"times as many guests","yn":"","yt":[],"v":1,"pts":[[0.25,0.5],[0.5,0.5],[1,0.5],[2,0.5],[4,0.5]]}-->

> **On the board**
>
> A picture with dots.
>
> - **Dots:** (0.25, 0.5), (0.5, 0.5), (1, 0.5), (2, 0.5), (4, 0.5)

On Friday, Tony has twice as many guests: 2. On Monday, he has half as many: 0.5. These are the same step, up and down, right?

But look at **the line**. From 1 to 2 it’s far. From 1 to 0.5 it’s near. That isn’t fair! <!--p1 p3 vline-->

And 4 times as many is very far away, while **a quarter** is squeezed in the corner. <!--p0 p4-->

<!--board forest {"rows":[["A quarter",0.25,0.25,0.25],["Half",0.5,0.5,0.5],["Double",2,2,2],["Four times",4,4,4]],"log":true,"min":0.2,"max":5,"ticks":[0.25,0.5,1,2,4],"left":"fewer","right":"more","show":[]}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | A quarter | 0.25 | 0.25 | 0.25 |
> | Half | 0.5 | 0.5 | 0.5 |
> | Double | 2 | 2 | 2 |
> | Four times | 4 | 4 | 4 |
>
> Left: fewer. Right: more.

Here is the same thing on a log scale. Now **half and double** are equally far from 1. And so are a quarter and four times. Fair! <!--r1 r2 null-->

<a id="lesson-13-2"></a>

### Example 2: Read the numbers under the plot

You see a plot with 0.1, 1 and 10 below it. The steps look the same, but each one is ten times the last one. That’s how you know it’s a log scale.

You don’t calculate anything. The program goes to the log scale, does its work, and comes back. You just need to know why the numbers look strange.

<a id="lesson-13-3"></a>

### In short

- **What it tells you:** on a log scale, “half as much” and “twice as much” are equally far from “the same”.

| If | It means | So you |
|---|---|---|
| The numbers go 0.5, 1, 2 with equal steps | It’s a log scale | Read the numbers, not the distance |
| You see a ratio (RR, OR, HR) | It should be on a log scale | That’s normal |
| You see a difference (MD) | A normal scale | Steps are plain steps |
| One side of an interval looks longer in numbers | On the log scale it’s even | No mistake there |

- **The name:** log is short for logarithm. You’ll never have to calculate one.

<a id="lesson-13-4"></a>

### In medicine

<!--board forest {"rows":[["Trial 1",0.5,0.25,1],["Trial 2",0.8,0.6,1.07],["Trial 3",2,1,4]],"log":true,"min":0.2,"max":5,"ticks":[0.25,0.5,1,2,4],"left":"drug better","right":"placebo better","show":[]}-->

> **On the board**
>
> |  | Best guess | From | To |
> | --- | --- | --- | --- |
> | Trial 1 | 0.5 | 0.25 | 1 |
> | Trial 2 | 0.8 | 0.6 | 1.07 |
> | Trial 3 | 2 | 1 | 4 |
>
> Left: drug better. Right: placebo better.

Look at **trial 1 and trial 3**. One says half the risk, the other says double. On this scale, they pull equally hard in both directions. That’s exactly what we want when we put them together. <!--r0 r2-->

<a id="lesson-13-5"></a>

### Check yourself

**What’s as far from 1 as 3, on a log scale?**
- [ ] −1 — A ratio can’t be below 0.
- [x] One third, 0.33 — Right.
- [ ] 0 — That would be infinitely far.

**A paper shows RRs on a log scale. Do you need to convert them?**
- [x] No, I read the numbers under the line — Yes.
- [ ] Yes, by hand — The program did it already.

[↑ Back to the index](#index)

[← Saturn](06-saturn.md) · [All planets](README.md) · [Pluto →](08-pluto.md)
`;export{e as default};
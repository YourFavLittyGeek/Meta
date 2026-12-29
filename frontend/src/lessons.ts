/** Short lessons. `stage` is the stage of a project that links to the lesson. */
export type Lesson = {
  id: string; title: string; stage?: string; say: string[]; words?: [string, string][]; mistake: string
  ask: string; answers: string[]; right: number; why: string
}

export const LESSONS: Lesson[] = [
  {
    id: 'question', title: 'Ask a question that can be answered', stage: 'Protocol',
    say: [
      'A review answers one clear question. For a treatment, it has four parts: the people, the treatment, what it is compared with, and the outcome. Together they are called PICO.',
      '“Does exercise help?” is too wide. “In adults with migraine, does aerobic exercise, compared with usual care, reduce the headache days per month?” tells you which papers belong in the review.',
      'Write the question and the rules down before you see any results. This plan is the protocol. You can register it, for example in PROSPERO.',
    ],
    words: [['Protocol', 'The plan of the review, written before the work starts.'], ['Inclusion criteria', 'What a study must have to be in the review.'], ['Exclusion criteria', 'What keeps a study out, even if it fits the rest.']],
    mistake: 'Changing the rules after seeing the results. If a change is needed, say in the review what changed and why.',
    ask: 'Which question is ready for a review?',
    answers: ['Is coffee healthy?', 'In adults with insomnia, does melatonin, compared with placebo, shorten the time to fall asleep?', 'What is known about sleep?'], right: 1,
    why: 'It names the people, the treatment, the comparison and the outcome.',
  },
  {
    id: 'search', title: 'Find all the studies', stage: 'Search',
    say: [
      'The search should find every study that fits, even if many wrong papers come with it. Wrong papers cost you a few seconds each. A missed study can change the result.',
      'Collect other names for each part of the question. Join names for the same thing with OR, and join the parts with AND.',
      'Search at least two databases, because none has everything. Trial registers also show studies that were never published.',
    ],
    words: [['MeSH', 'The fixed subject words that PubMed gives to papers.'], ['Duplicate', 'The same paper from two databases. It is counted once.'], ['Citation searching', 'Looking through the papers that a study cites, and those that cite it.']],
    mistake: 'Adding the outcome to the search. Many abstracts do not name every outcome, so you would lose good studies.',
    ask: 'You search for (migraine OR headache) AND (exercise OR training). What does a paper need to be found?',
    answers: ['All four words', 'Any one of the four words', 'One word from each group'], right: 2,
    why: 'OR needs one of the words in a group. AND needs both groups.',
  },
  {
    id: 'screening', title: 'Choose the papers', stage: 'Screening',
    say: [
      'First you read only titles and abstracts, and set aside what clearly does not fit. If you are not sure, keep the paper. The full text decides later.',
      'Two people should do this without seeing each other’s answers. Then they talk about the papers on which they differ.',
      'How far they agree beyond luck is given as Cohen’s kappa: 1 is full agreement, and 0 is what luck alone would give.',
    ],
    mistake: 'Leaving a paper out because its abstract does not mention your outcome. The full text may still report it.',
    ask: 'The abstract does not say how old the people were, and your review is about adults. What do you do?',
    answers: ['Exclude it', 'Keep it and check the full text'], right: 1,
    why: 'Nothing in the abstract breaks a rule, so the full text has to answer.',
  },
  {
    id: 'fulltext', title: 'Read the full text', stage: 'Full text',
    say: [
      'Now you read each paper that is left and decide for good. Every excluded paper gets one main reason, because the PRISMA diagram shows how many were excluded for each.',
      'If you cannot get a paper, mark it as not available. It stays in the count.',
      'One study can have several papers. Keep them together, so that its people count once.',
    ],
    words: [['Report', 'One paper, abstract or register entry about a study.'], ['Study', 'The research itself. It can have many reports.']],
    mistake: 'Counting two papers about the same people as two studies.',
    ask: 'A trial has one paper with results at 6 months and one at 12 months. How many studies is that?',
    answers: ['One', 'Two'], right: 0,
    why: 'The same people were followed, so it is one study with two reports.',
  },
  {
    id: 'extraction', title: 'Collect the numbers', stage: 'Extraction',
    say: [
      'From each study you take the same values: who took part, what they got, and the result of each group. Keep the sentence or table each number came from, so that anyone can check it.',
      'For a yes-or-no outcome, you need the people with the event and all people in each group. For a measured outcome, you need the mean, the SD and the number of people.',
      'Zero and “not reported” are different. Zero means they looked and nobody had it.',
    ],
    words: [['SD', 'Standard deviation: how far single people are spread around the mean.'], ['SE', 'Standard error: how exact the mean is. It gets smaller with more people.'], ['Median', 'The middle value. Half of the people are below it.']],
    mistake: 'Typing the standard error as the SD. The study then looks far more exact than it is.',
    ask: 'A group of 100 people has a mean with SE 0.5. What is the SD?',
    answers: ['0.05', '0.5', '5'], right: 2,
    why: 'SD = SE × the square root of the number of people: 0.5 × 10 = 5.',
  },
  {
    id: 'bias', title: 'Judge how far to trust a study', stage: 'Risk of bias',
    say: [
      'Bias is an error that pushes a result in one direction. More people do not remove it.',
      'You judge each study part by part. How were people put into groups? Who left the study? Who measured the outcome? Were all planned results reported?',
      'Use the tool made for the kind of study: RoB 2 for randomised trials, ROBINS-I for treatments that were not randomised, and QUADAS-2 for tests.',
    ],
    words: [['Randomised', 'Chance decided who got which treatment.'], ['Blinded', 'People did not know which treatment was given.'], ['Observational', 'The researchers only watched and did not choose the treatment.']],
    mistake: 'Turning the answers into one score. One serious problem can spoil a study that does everything else well.',
    ask: 'A trial is very large, but a third of one group left it because of side effects. Does its size make up for that?',
    answers: ['Yes', 'No'], right: 1,
    why: 'Those who left may differ from those who stayed. A large trial gives the same wrong answer, only more exactly.',
  },
  {
    id: 'forest', title: 'Read a forest plot', stage: 'Analysis',
    say: [
      'Each line is one study. The square is its result, and a bigger square counts for more. The line through it is the 95% confidence interval: the range that fits the data well.',
      'The diamond is all studies together. Its width is the interval of the pooled result.',
      'The line at 1 means no difference for a ratio. For a difference between means, that line is at 0. If the diamond touches it, the result fits with no effect too.',
    ],
    words: [['Risk ratio', 'The risk in one group divided by the risk in the other. 0.75 is a quarter less risk.'], ['Odds ratio', 'The same idea with odds. It is further from 1 than the risk ratio when the outcome is common.'], ['Weight', 'How much a study counts. More exact studies get more.']],
    mistake: 'Reading “not significant” as “no effect”. A wide interval only says that we do not know yet.',
    ask: 'A pooled risk ratio is 0.80, with an interval from 0.60 to 1.07. What can you say?',
    answers: ['The treatment does nothing', 'The treatment lowers the risk by 20% for certain', 'It may lower the risk, but no effect is possible as well'], right: 2,
    why: 'The interval goes from 40% less risk to 7% more, and 1 is inside it.',
  },
  {
    id: 'differences', title: 'When studies do not agree',
    say: [
      'Studies always differ a little by luck. Heterogeneity is what luck does not explain, such as other doses or sicker people.',
      'I² is the share of the differences that is more than luck. It does not say how large they are. The prediction interval does: it shows where the effect of a new, similar study would probably lie.',
      'The random-effects model expects such differences. The fixed-effect model says that all studies share one true effect.',
    ],
    words: [['Tau²', 'How far the true effects are spread between the studies.'], ['Subgroup', 'A part of the studies, such as those in children, looked at on its own.'], ['Sensitivity analysis', 'Doing the analysis again in another way, to see whether the answer stays.']],
    mistake: 'Trying many subgroups and reporting only the one that worked. Plan a few of them in the protocol.',
    ask: 'The pooled risk ratio is 0.75 (0.62 to 0.91), and the prediction interval is 0.45 to 1.25. What does that mean?',
    answers: ['It helps on average, but perhaps not in every place', 'It helps everywhere', 'The analysis is wrong'], right: 0,
    why: 'The average is below 1, but a new study could find more risk.',
  },
  {
    id: 'missing', title: 'Studies that nobody published',
    say: [
      'Studies with a clear result are published more often than those without. A review that sees only the first kind makes a treatment look better than it is.',
      'A funnel plot shows each study by its result and its size. Small studies spread wide at the bottom, large ones meet at the top. If one lower corner is empty, small studies may be missing.',
      'There are other reasons for an uneven funnel: small studies may be done less well, or treat sicker people. With fewer than 10 studies, the plot and its tests tell you little.',
    ],
    words: [['Egger’s test', 'A test of whether the funnel is uneven.'], ['Trim and fill', 'Adds the studies that seem to be missing, to see how much the result would change.']],
    mistake: 'Saying “there is no publication bias” because a test was not significant. These tests often miss it.',
    ask: 'A review has 6 studies, and the funnel plot looks even. What can you conclude?',
    answers: ['No studies are missing', 'Very little: there are too few studies'], right: 1,
    why: 'With 6 studies, the shape of the funnel is mostly luck. Look in the trial registers instead.',
  },
  {
    id: 'certainty', title: 'Say how sure you are',
    say: [
      'GRADE rates how sure we are about each outcome: high, moderate, low or very low.',
      'Randomised trials start high. In the classic form, observational studies start low.',
      'Five things lower it: risk of bias, studies that do not agree, evidence that does not quite match the question, wide intervals, and studies that are probably missing.',
      'Give the effect in people as well. “20 fewer in 1,000” is easier to judge than “a risk ratio of 0.80”.',
    ],
    mistake: 'Giving one rating for the whole review. Each outcome gets its own.',
    ask: 'Without treatment, 100 in 1,000 people have a stroke. The risk ratio is 0.80. How many fewer is that?',
    answers: ['8 in 1,000', '20 in 1,000', '80 in 1,000'], right: 1,
    why: '100 × 0.80 = 80, so 20 fewer in 1,000.',
  },
  {
    id: 'prisma', title: 'Report what you did', stage: 'PRISMA',
    say: [
      'PRISMA 2020 is a list of 27 items that a review should report, and a diagram of how many papers were found, set aside and kept.',
      'The numbers of the diagram have to add up. DALIL counts them from your decisions.',
      'Write enough that someone else could repeat the work: the full search of each database with its date, who decided what, and every change to the protocol.',
    ],
    mistake: 'Giving only a few search words. PRISMA asks for the full search of every database you used.',
    ask: 'Does following PRISMA show that a review was done well?',
    answers: ['Yes', 'No, it shows that it was reported fully'], right: 1,
    why: 'PRISMA is about reporting. AMSTAR 2 judges how a review was done.',
  },
]

export const lessonOf = (stage: string) => LESSONS.find((l) => l.stage === stage)

export type Made = { name: string; a: number; m: number; c: number; k: number }

/** Made up for the lesson: events and people, with the treatment and without it */
export const MADE: Made[] = [
  { name: 'Study A', a: 15, m: 100, c: 25, k: 100 }, { name: 'Study B', a: 30, m: 200, c: 40, k: 200 },
  { name: 'Study C', a: 8, m: 60, c: 10, k: 60 }, { name: 'Study D', a: 45, m: 400, c: 70, k: 400 },
]

export type Effect = { at: number; low: number; high: number; weight: number }

const effect = (log: number, weight: number): Effect => ({ at: Math.exp(log), low: Math.exp(log - 1.96 / Math.sqrt(weight)), high: Math.exp(log + 1.96 / Math.sqrt(weight)), weight })

/** Risk ratio of one study */
export const one = ({ a, m, c, k }: Made) => effect(Math.log(a / m / (c / k)), 1 / (1 / a - 1 / m + 1 / c - 1 / k))

/** All of them together, with one true effect (inverse variance) */
export function together(studies: Made[]): Effect {
  const all = studies.map(one)
  const weight = all.reduce((n, e) => n + e.weight, 0)
  return effect(all.reduce((n, e) => n + e.weight * Math.log(e.at), 0) / weight, weight)
}

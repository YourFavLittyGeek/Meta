/** The 16 planets in the order of the course. The lessons themselves are in /lessons, one .md file for each planet. */
export type Planet = {
  id: string; name: string; topic: string; fact: string; tint: string; part: number; lessons: number
  near: [number, number, number] // place and size in the long view, which is 6400 by 1000
  far: number // size when all 16 are seen at once
}

/** The five parts carry the names of the five books of Moses: the beginning, the way out, the rules, the numbers, and everything once more */
export const PARTS: [string, string][] = [
  ['Genesis', 'The beginning: the idea and the plan'], ['Exodus', 'The way out: find and choose the studies'], ['Leviticus', 'The rules: data, chance and effects'],
  ['Numbers', 'The meta-analysis itself'], ['Deuteronomy', 'A second look: special methods, how sure we are'],
]

export const PLANETS: Planet[] = [
  { id: 'earth', name: 'Earth', topic: 'What is a meta-analysis?', fact: 'One study is one wave. A meta-analysis looks at the whole sea.', tint: '#8fd0f5', part: 1, lessons: 6, near: [230, 470, 560], far: 104 },
  { id: 'mercury', name: 'Mercury', topic: 'The question and the plan', fact: 'From one sunrise to the next takes 176 Earth days. Take your time to plan, too.', tint: '#ead9bd', part: 1, lessons: 6, near: [690, 330, 190], far: 52 },
  { id: 'titan', name: 'Titan', topic: 'Finding the studies', fact: 'Thick haze hides the ground. You need the right tools to see through it.', tint: '#ffbe63', part: 2, lessons: 10, near: [1010, 600, 300], far: 70 },
  { id: 'europa', name: 'Europa', topic: 'Choosing and collecting', fact: 'An ocean probably lies under the ice. What you need is often below the surface.', tint: '#a9d4f2', part: 2, lessons: 9, near: [1360, 390, 250], far: 58 },
  { id: 'mars', name: 'Mars', topic: 'Describing data', fact: 'The mean is about −60 °C, but a warm day can reach 20 °C. One number is never the whole story.', tint: '#ffa877', part: 3, lessons: 8, near: [1880, 380, 330], far: 72 },
  { id: 'saturn', name: 'Saturn', topic: 'Chance and certainty', fact: 'There is no solid ground here. Statistics cannot make you certain, but it says how sure you can be.', tint: '#f3dcae', part: 3, lessons: 10, near: [2440, 510, 330], far: 74 },
  { id: 'venus', name: 'Venus', topic: 'Measuring an effect', fact: 'About 465 °C by day and by night. No difference is a result, too.', tint: '#ffd37e', part: 3, lessons: 13, near: [2960, 450, 400], far: 98 },
  { id: 'pluto', name: 'Pluto', topic: 'Risk of bias', fact: 'Everyone called it a planet until 2006. Look again at what everyone believes.', tint: '#f0c9b6', part: 4, lessons: 10, near: [3390, 600, 220], far: 48 },
  { id: 'jupiter', name: 'Jupiter', topic: 'Putting studies together', fact: 'It weighs more than all the other planets together. Big studies carry the most weight.', tint: '#ffc3a3', part: 4, lessons: 10, near: [3850, 440, 620], far: 178 },
  { id: 'neptune', name: 'Neptune', topic: 'When studies disagree', fact: 'The fastest winds of all the planets. Studies can pull in different directions, too.', tint: '#a3baff', part: 4, lessons: 10, near: [4335, 350, 260], far: 92 },
  { id: 'uranus', name: 'Uranus', topic: 'The missing studies', fact: 'Only one spacecraft has ever come here. Much is still missing.', tint: '#a5ecea', part: 4, lessons: 9, near: [4620, 600, 270], far: 96 },
  { id: 'rimal', name: 'Rimal', topic: 'Special designs', fact: 'A desert world that we made up. Every dune is different, and so is every special design.', tint: '#ffb487', part: 5, lessons: 8, near: [5050, 360, 210], far: 52 },
  { id: 'callisto', name: 'Callisto', topic: 'Tests and predictions', fact: 'Covered in craters. Every mark is a clue, but not every clue is right.', tint: '#e6d6c4', part: 5, lessons: 6, near: [5320, 600, 250], far: 66 },
  { id: 'ganymede', name: 'Ganymede', topic: 'Network meta-analysis', fact: 'It moves in step with Io and Europa. Three moons, one network.', tint: '#d9d2c8', part: 5, lessons: 7, near: [5600, 370, 270], far: 72 },
  { id: 'io', name: 'Io', topic: 'Bayesian thinking', fact: 'Volcanoes change its face all the time. Let new data change your mind.', tint: '#ff9d5c', part: 5, lessons: 8, near: [5890, 590, 260], far: 62 },
  { id: 'ceres', name: 'Ceres', topic: 'How sure are we?', fact: 'One lonely mountain stands on this small world. Look at it from every side before you decide.', tint: '#dfe8f2', part: 5, lessons: 8, near: [6170, 390, 190], far: 44 },
]

/** For someone who has a figure in front of them: which lesson explains it */
export const PLOTS: [string, string, number][] = [
  ['PRISMA flow diagram', 'europa', 5], ['Histogram and box plot', 'mars', 8], ['Bell curve', 'mars', 6], ['Regression line', 'saturn', 10], ['2×2 table', 'venus', 1], ['Kaplan-Meier curve', 'venus', 7],
  ['Traffic light plot (risk of bias)', 'pluto', 9], ['Forest plot: one row', 'jupiter', 4], ['Forest plot: the diamond', 'jupiter', 5], ['Prediction interval', 'neptune', 5], ['Bubble plot (meta-regression)', 'neptune', 7],
  ['Leave-one-out plot', 'neptune', 8], ['Baujat, L’Abbé, radial and GOSH plots', 'neptune', 9], ['Funnel plot', 'uranus', 2], ['Contour funnel plot', 'uranus', 3], ['Trim and fill plot', 'uranus', 5], ['p-curve', 'uranus', 6],
  ['Cumulative forest plot', 'rimal', 4], ['Trial sequential analysis', 'rimal', 5], ['Dose-response curve', 'rimal', 7], ['ROC curve and paired forest plot', 'callisto', 4], ['Network plot', 'ganymede', 2], ['League table', 'ganymede', 5], ['Rankogram and SUCRA', 'ganymede', 6],
  ['Prior, likelihood and posterior', 'io', 4], ['Bayesian plots', 'io', 7], ['Trace plot', 'io', 8], ['Summary of findings table', 'ceres', 5],
]

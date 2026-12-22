import type { AutoVariable } from './api'

const v = (name: string, type: string, description: string, more: Partial<AutoVariable> = {}): AutoVariable => ({ name, type, description, unit: '', options: '', when: '', who: '', ...more })
const both = { who: 'each group' }

/** Variables that many reviews collect. A start to change, not a rule. */
export const SETS: { name: string; rows: AutoVariable[] }[] = [
  { name: 'The study', rows: [
    v('Country', 'text', 'Country or countries where the people were recruited'),
    v('Study design', 'text', 'For example parallel randomised trial, crossover trial or prospective cohort'),
    v('Number of centres', 'whole number', 'How many hospitals or sites took part'),
    v('Recruitment period', 'text', 'First and last date of recruitment'),
    v('Length of follow-up', 'text', 'Planned length of follow-up, with its unit'),
    v('Registration number', 'text', 'For example NCT01234567 or a PROSPERO number'),
  ] },
  { name: 'The people', rows: [
    v('Age', 'number', 'Mean age at the start of the study', { unit: 'years', when: 'at the start', ...both }),
    v('Age SD', 'number', 'Standard deviation of age, not the standard error', { unit: 'years', when: 'at the start', ...both }),
    v('Women', 'whole number', 'Number of women. A count, not a percentage', both),
    v('BMI', 'number', 'Mean body mass index', { unit: 'kg/m²', when: 'at the start', ...both }),
    v('How the condition was diagnosed', 'text', 'The criteria or test used to include people'),
  ] },
  { name: 'The treatment', rows: [
    v('Dose', 'text', 'Dose and how often it was given', { who: 'treatment group' }),
    v('Length of treatment', 'text', 'How long it was given, with its unit', { who: 'treatment group' }),
    v('Comparison', 'text', 'What the control group got, and its dose', { who: 'control group' }),
    v('Other treatments allowed', 'text', 'Treatments that both groups could have'),
  ] },
  { name: 'People who left', rows: [
    v('People assigned', 'whole number', 'Number assigned to the group', both),
    v('People analysed', 'whole number', 'Number in the main analysis', both),
    v('Lost to follow-up', 'whole number', 'Number lost or withdrawn, for any reason', both),
    v('Intention to treat', 'yes or no', 'Whether everyone was analysed in the group they were assigned to'),
  ] },
  { name: 'Harms', rows: [
    v('People with any side effect', 'whole number', 'Number of people with at least one, not the number of events', both),
    v('People with a serious side effect', 'whole number', 'Number of people with at least one serious adverse event', both),
    v('Stopped because of side effects', 'whole number', 'Number of people who stopped the treatment for this reason', both),
  ] },
  { name: 'Funding', rows: [
    v('Funding', 'text', 'Who paid for the study'),
    v('Funding type', 'choice', 'Industry means a company that makes or sells the treatment', { options: 'industry, public, mixed, none' }),
    v('Conflict of interest', 'yes or no', 'Whether any author reports one'),
  ] },
]

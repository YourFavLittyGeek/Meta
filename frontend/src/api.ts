export type FieldStatus = 'empty' | 'check' | 'problem' | 'verified' | 'waiting' | 'differ'

export interface ValueCell { value: string | null; quote: string | null; page: number | null; scan: boolean; sure: boolean; status: string }
export interface AllValuesData { fields: { id: string; name: string; unit: string | null }[]; rows: { key: string; result_id: string | null; result: string; study: string; title: string; cells: ValueCell[] }[] }

export interface Field {
  id: string
  name: string
  outcome: string
  label: string
  type: string
  unit: string | null
  description: string
  options: string[] | null
  value: string | null
  quote: string | null
  page: number | null
  status: FieldStatus
  note: string
  /** What does not fit about the value: another answer in the second reading, or sums that are wrong */
  checks: string[]
  read_twice: boolean
  /** A mean or SD of one group can be calculated from a median, SE or interval. `n` is the saved number of people, or empty */
  convertible: { n: string } | null
  /** What clicks in a figure can give: the mean and SD of one group, or a hazard ratio */
  figure: 'group' | 'curves' | null
  /** The second reading did not find this number, which proves nothing either way */
  read_once: boolean
  /** What both people entered, once both have and it differs */
  opinions: { reviewer: string; value: string; quote: string | null; page: number | null }[]
}

export interface PaperResult {
  id: string
  name: string
  separate: boolean
}

export interface PaperData {
  pages: number
  scanned_pages: number[]
  /** Passages that give orders to an AI */
  orders: string[]
  /** Printed numbers that do not fit together */
  odd_numbers: { text: string; quote: string; page: number }[]
  /** The result shown. Null is the whole study */
  result: string | null
  results: PaperResult[]
  fields: Field[]
}

export interface Paper {
  key: string
  study_id: string | null
  title: string
  year: number | null
  retrieval: string
  has_pdf: boolean
  from_search: boolean
  verified: number
  /** With two people who read the values: how many each is done with */
  entered: Record<string, number>
}

export interface Criterion {
  code: string
  text: string
}

export type Verdict = 'include' | 'exclude' | 'uncertain'

export interface StudyRecord {
  /** Who says that it was retracted */
  retracted: string[]
  /** Passages that give orders to an AI */
  orders: string[]
  preprint: boolean
  /** What a register of trials says about it */
  trial?: { id: string; url: string | null; status: string; results: boolean } | null
  id: string
  title: string
  authors: string[]
  year: number | null
  journal: string | null
  doi: string | null
  pmid: string | null
  abstract: string | null
  decision: Verdict | 'conflict' | null
  reason: string | null
  note: string | null
  final: boolean
  /** With two reviewers: this reviewer has decided. The decision itself is hidden until both have */
  mine?: boolean
  /** What each reviewer decided, when they did not agree */
  opinions: { reviewer: string; decision: Verdict; reason: string | null; note: string | null }[]
  ai: { decision: Verdict; reason: string | null; quote: string | null; why: string | null } | null
}

export interface FullText extends StudyRecord {
  report: string | null
  has_pdf: boolean
  retrieval: 'not_sought' | 'sought' | 'retrieved' | 'not_retrieved'
  retrieval_reason: string | null
  /** Murph has read it, or why it could not */
  read: boolean
  failed: string | null
  /** What the suggestion for the abstract left open */
  to_settle: string
  /** What the full text says about each criterion. `old`: the rules or the PDF changed since */
  checked: {
    points: { kind: 'part' | 'include' | 'exclude'; name: string; text: string; answer: string; quote: string | null; page: number | null; level: Level; holds?: 'clear' | 'hint' | 'wrong'; /** Where the passage stands, when it is no sentence */ place?: 'table' | 'picture' | null; table?: string; /** What a rejected sentence really says */ doubt?: string }[]
    /** What the AI thinks of the whole paper */
    opinion: { verdict: 'include' | 'unsure' | 'exclude'; study: string; reason: string; for: string[]; against: string[] } | null
    /** Why the reviewer has to look */
    why: string
    decision: Verdict
    reason: string | null
    orders: boolean
    old: boolean
    /** The reviewer corrected several papers since */
    again: boolean
    /** Checked before Murph read tables and pictures on their own */
    more: boolean
    /** What a second reading said about excluding it */
    second: { agrees: boolean; reason: string } | null
  } | null
}

/** How much a criterion counts */
export type Level = 'must' | 'important' | 'nice'
export interface Weight { kind: 'part' | 'include' | 'exclude'; key: string; name: string; text: string; level: Level; usual: Level }

/** A decision that Murph found strong evidence against */
export interface Doubt { id: string; stage: 'abstract' | 'fulltext'; title: string; decision: Verdict; why: string; event: string }
/** A second judgement of some of the reviewer's own exclusions */
export interface OwnCheckState { status: '' | 'offer' | 'open' | 'settle' | 'done'; total: number; done: number; left: string[]; differ: { id: string; title: string; now: Verdict; reason: string | null }[]; back: number; others: number; most: number | null }
export interface SuggestionScore { papers: number; kept: number; found: number; interval: [number, number] | null; out: number; set_aside: number; same: number; kappa: number | null }

export interface Job {
  running: boolean
  kind: string
  step: string
  done: number
  total: number
  error: string
  /** The paper being read, how much of it is done (0 to 1), and for how long */
  paper: string
  asked: number
  share: number
  seconds: number
  /** Seconds, once the first paper is done */
  left: number | null
  failed: number
}

export interface Project {
  id: string
  title: string
  criteria: { inclusion: Criterion[]; exclusion: Criterion[] }
  framework: string
  elements: { name: string; letter: string; value: string }[]
  keywords: Keywords
  has_records: boolean
  automatic: boolean
  /** The plan is still being talked about */
  draft: boolean
  planned: boolean
  /** `again` says why finished work may no longer fit. `locked` says why a stage cannot be opened yet. `unused` stages have no part in this project */
  stages: { name: string; info: string; done: boolean; unused: boolean; locked: string | null; again: string | null }[]
  papers: Paper[]
  field_count: number
  reviewers: { id: string; name: string }[]
  /** The two who screen independently, or null when one person decides */
  double: string[] | null
  /** Both also read the values out of the papers */
  double_values: boolean
  outcome_types: { id: string; labels: string[] }[]
  ai: { name: string; local: boolean; ready: boolean }
}

export interface Keywords {
  include: string[]
  exclude: string[]
}

export interface Plan {
  goal: 'review' | 'extraction' | 'analysis'
  framework: string
  design: string
  /** Parts that are open on purpose */
  open: string[]
  elements: Record<string, string>
  said: Record<string, { text: string; terms: string }>
  start_year: number | null
  end_year: number | null
  inclusion: Rule[]
  exclusion: Rule[]
  outcomes: { name: string; type: string }[]
  variables: AutoVariable[]
}

/** `added`: suggested by Murph, not said by the person */
export interface Rule { text: string; added?: boolean }

/** What rules, not the AI, say about the plan */
export interface PlanCheck {
  name: string
  pools: boolean
  stop: string
  points: { field: string; label: string; state: 'given' | 'open' | 'missing' | 'suggested' | 'conflict'; text: string; required: boolean }[]
  added: number
  ready: boolean
  essential: number
  missing: number
}

export interface SentencePart {
  text: string
  field?: string
  letter?: string
  missing?: string
}

export interface Double {
  reviewers: { id: string; name: string }[] | null
  values: boolean
  stages: { stage: string; name: string; total: number; done: [number, number]; both: number; same: number; kappa: number | null; low: number | null; high: number | null }[]
  decided: number
  /** They also judge the risk of bias independently */
  bias: boolean
}

export interface BackupFile {
  id: string; title: string; made: string; app: string; papers: number; decisions: number; values: number; pdfs: number; missing: number
  here: { title: string; changed: string } | null
  /** What putting it together with the project that is here would add */
  merge: Merged | null
  /** Why the two cannot be put together */
  why: string
}
export interface Merged { papers: number; decisions: number; values: number; judgements: number; history?: number; both: string[]; disagree?: number; differ?: number }

export interface ReadyResult { model: string; date: string; seconds: number; checks: { id: string; name: string; ok: boolean; why: string }[] }

export interface Ready {
  lines: { id: string; name: string; state: 'working' | 'ok' | 'warn' | 'problem' | 'none'; text: string }[]
  running: boolean
  show: boolean
  /** No AI was ever chosen, or the chosen one is not on this computer any more */
  missing: '' | 'none' | 'gone'
  result: ReadyResult | null
  can_test: boolean
  local: boolean
}

export interface ChatState {
  title: string
  draft: boolean
  messages: { role: 'user' | 'assistant'; text: string; changes?: string[] }[]
  questions: { about: string; ask: string; options: string[]; words?: string[] }[]
  /** Complete once there is a plan */
  check: PlanCheck
  plan: Plan | null
  sentence: SentencePart[]
  framework: string | null
  parts: Record<string, string> | null
  working: boolean
  /** The last message has no answer and nothing is working on it */
  stuck: boolean
  error: string
}

export interface Setup {
  framework: string
  question: string
  elements: Record<string, string>
  start_year: string | number | null
  end_year: string | number | null
  inclusion: { code?: string; text: string }[]
  exclusion: { code?: string; text: string }[]
}

export interface Protocol extends Setup {
  versions: { number: number; date: string; note: string }[]
}

export interface RawRecord {
  id: string
  title: string
  authors: string[]
  year: number | null
  journal: string | null
  doi: string | null
  source: string
}

export interface SearchWords {
  narrow: boolean
  looked_up: string
  wanted: boolean
  blocks: { part: string; count: number | null; used: boolean }[]
  total: number | null
  left_out: string[]
  unknown: string[]
}

export type BringChange = Record<string, unknown>

export interface BringColumn { name: string; example: string; role: string; what?: string; side?: string; outcome?: string; unsure?: boolean }

export interface Bringing {
  id: string
  made: { pid: string } | null
  project: { id: string; title: string } | null
  stage: string | null
  files: { id: string; name: string; references: boolean; every: string; search: boolean; source: string; date: string; query: string; found: number | null; tool?: string; level?: string; bias?: { tool: string; old?: boolean; parts: number; choices: Record<string, string> } | null; sheets: { name: string; used: boolean; rows: number; columns: BringColumn[] }[] }[]
  design: { title: string; question: string; framework: string; file: string; text: boolean; elements: { field: string; label: string; value: string }[]; inclusion: string[]; exclusion: string[]; start_year: number | null; end_year: number | null }
  outcomes: { name: string; type: string; whole: boolean }[]
  words: { word: string; papers: number; means: string | null }[]
  arms: { word: string; side: string }[]
  issues: { kind: string; id?: string; paper?: string; text: string; why: string; sure: boolean; done?: boolean; lookup?: boolean; options?: { row: string; text: string }[] }[]
  more: number
  summary: Record<'papers' | 'included' | 'excluded_abstract' | 'excluded_fulltext' | 'not_retrieved' | 'to_read' | 'open' | 'values' | 'known' | 'rows' | 'duplicates' | 'judged', number>
  rest: string
  searches: { source: string; date: string; query: string; found: number | null }[]
  counts: Record<string, number>
  messages: { role: 'user' | 'assistant'; text: string; files?: string[]; about_files?: boolean; changes?: string[]; finish?: boolean }[]
  ready: boolean
  name: string
  need_name: boolean
  roles: Record<string, string>
  whats: Record<string, string>
  sources: Record<string, string>
}

export interface BroughtData {
  files: string[]
  design: string
  stage: string
  undo: boolean
  papers: number
  decided: Record<'included' | 'excluded_abstract' | 'not_retrieved' | 'excluded_fulltext', number>
  values: number
  unquoted: number
  kept: number
  left: number
  searches: Bringing['searches']
  counts: Record<string, number>
  searched: boolean
}

export interface CompareData { papers: { key: string; title: string; has_pdf: boolean; values: number }[]; checked: number }
export interface ComparePaper { key: string; title: string; scan: boolean; values: { field: string; name: string; value: string; cell: string; page: number | null; quote: string | null; sure: boolean }[] }

export interface ZoteroCollection {
  library: string
  /** Empty for a whole library */
  key: string
  path: string
}

interface AskedPaper { key: string; title: string; year: number | null }
export interface PaperPoint extends AskedPaper { quote: string; page: number; says: string }
export interface PaperQuestion {
  id: string
  date: string
  question: string
  /** Sentences over all papers, with the places of their points */
  answer: { text: string; points: number[] }[]
  points: PaperPoint[]
  silent: AskedPaper[]
  failed: (AskedPaper & { why: string })[]
  /** Papers of which only the best fitting parts were read */
  parts: string[]
  orders: AskedPaper[]
  left_out: number
  asked: number
  read: number
  stopped: boolean
  model: string
}
export interface PaperQuestions { blocked: string; papers: AskedPaper[]; without_pdf: number; questions: PaperQuestion[] }

export interface SearchData {
  /** How the suggested search is built. The numbers are from PubMed */
  words: SearchWords
  /** The databases that were searched before and can be searched again */
  again: string[]
  /** What the monthly look found. Nothing of it is in the project yet */
  look: { id: string; date: string; count: number; titles: string[]; failed: { source: string; why: string }[] } | null
  sources: { id: string; online: boolean; cap: number | null; query: string; in_place: string | null; last_query: string | null }[]
  place: string
  runs: { id: string; source: string; date: string; query: string | null; citations: boolean; file: string | null; found: number; saved: number; known: number | null; partial: boolean; error: string | null; searched?: string }[]
  imported?: string
  records: number
  studies: number
  known: { text: string; missing: string[] }
  /** A paper passed screening, so its citations can be followed */
  cite: boolean
  duplicates: { total: number; pairs: { score: number; a: RawRecord; b: RawRecord }[] }
}

export interface AnalysisData {
  /** This kind of review needs a method that Murph does not have */
  stop: { name: string; text: string } | null
  outcomes: { name: string; type: string }[]
  types: { id: string; measures: string[]; columns: { id: string; label: string }[] }[]
  standalone: number
  /** Networks, several results and dose-response, when turned on */
  models: string[]
  history: { id: string; outcome: string; date: string; studies: number; estimate: string; measure: string; fixed: boolean; outdated: boolean }[]
}

export interface ModelForm {
  id: 'network' | 'several' | 'dose'
  name: string
  about: string
  inputs: { id: string; name: string; columns: { id: string; label: string }[]; outcomes: string[] }[]
}
export interface ModelResult {
  id: string; kind: string; name: string; outcome: string; date: string; headline: string
  facts: [string, string][]
  tables: { title: string; heads: string[]; rows: string[][]; about: string; why?: string[][] }[]
  pictures: { id: string; name: string }[]
  warnings: string[]
  input: string
  rows: Record<string, string>[]
  options: Record<string, string | number>
}

/** What looks wrong before an analysis runs */
export interface AnalysisCheck { numbers: { text: string; sure: boolean }[]; settings: { text: string; why: string; use: Partial<Record<'measure' | 'model' | 'fixed_method' | 'interval' | 'zero', string>> }[] }

export interface Dataset {
  rows: (Record<string, string | number | null> & { study_id: string; label: string; human_verified: boolean })[]
  issues: string[]
  papers: { id: string; label: string; results: PaperResult[] }[]
  /** Papers about the same people, and which one gives the numbers */
  trials: { used: string; papers: { id: string; label: string }[] }[]
  /** Pairs that may be about the same people */
  ask: { a: { id: string; label: string }; b: { id: string; label: string }; why: string; sure: boolean }[]
}

export interface KnownPaper {
  text: string
  status: 'found' | 'missed' | 'absent'
  sources: Record<string, 'found' | 'missed' | 'absent'>
  because: string[]
}

export interface Result {
  /** Why it no longer fits the project */
  outdated: string[]
  id: string
  outcome: string
  measure: string
  model: string
  studies: number
  main: string
  fixed: string | null
  p: number | null
  prediction: string | null
  i2: number
  tau2: number | null
  /** 95% intervals by the Q-profile method */
  spread_ci?: { tau2: [number, number]; i2: [number, number]; h2: [number, number] } | null
  q_p: number
  egger_p: number | null
  more_bias?: { selection: { estimate: string; delta: number; p: number } | null; selection_note: string; pet: string; peese: string; use_peese: boolean; pet_p: number; fail_safe_n: number; begg_tau: number | null; begg_p: number | null
    p_curve?: { k?: number; p_skew?: number; p_flat?: number; p_skew_half?: number | null; note?: string }
    p_uniform?: { k?: number; estimate?: string; p?: number; note?: string }
    copas?: { rows?: { published: number; estimate: string; missing: number }[]; against?: boolean; left?: number[]; note?: string } } | null
  hartung_knapp: boolean
  bias_valid: boolean
  style: string
  styles: { id: string; name: string }[]
  /** Is more of the outcome good ("more") or bad ("less")? Null until a person says */
  better: 'more' | 'less' | null
  has_sides: boolean
  trimmed: { added: number; side: string; estimate: string } | null
  without_high_risk: { studies: number; estimate: string }[]
  grade: GradeData
  min_bias_studies: number
  subgroups: { name: string; studies: number; estimate: string }[]
  subgroup_p: number | null
  excluded: { label: string; reason: string }[]
  warnings: string[]
  /** How firm the result is: leave-one-out and other ways of pooling */
  robust: { leave_one_out: boolean; sensitivity: boolean; low: string | null; high: string | null; flips: string[] }
}

export interface GradeData {
  saved: { start: string; certainty: string; ratings: Record<string, { levels: number; reason: string }> } | null
  draft: { start: string; ratings: Record<string, { levels: number; reason: string } | null> }
  comparative: boolean
  down: { id: string; name: string; hint: string }[]
  up: { id: string; name: string; most: number }[]
}

export interface SummaryRow {
  outdated: string[]
  id: string
  outcome: string
  studies: number
  people: number | null
  measure: string
  result: string
  certainty: string
  reasons: string[]
  /** For 1,000 people. Null for a measure without a risk; `words` is null until there is a baseline risk */
  absolute: { words: { without: string; with_it: string; difference: string; nnt?: string } | null; source: string; chosen: boolean; per: number | null } | null
}

/** What the reference lists of your papers hold, and how many papers cite them */
export interface CitationLook { papers: number; included: boolean; known: number; back: number; forward: number; most: number }

export interface Judgement { tool: string; answers: string[]; overall: string; note: string; effect: string; signals: Record<string, string> }

export interface RobDraft { signals: Record<string, string>; answers: (string | null)[]; evidence: Record<string, { quote: string; page: number }>; asked: string[] }

export interface RobPaper {
  /** What the AI prepared, by tool. It counts nowhere */
  draft: Record<string, RobDraft>
  id: string
  title: string
  year: number | null
  report: string | null
  judgement: Judgement | null
  /** The one for all outcomes. It counts for this outcome as long as there is none of its own */
  general: Judgement | null
  /** With two assessors: this one has judged, and it waits for the other */
  mine: boolean
  disagreement: boolean
  opinions: (Judgement & { reviewer: string })[]
}

export type RobKind = 'risk_of_bias' | 'trust'

export interface RobData {
  tools: { id: string; name: string; use: string; answers: string[][]; overall: string[]; items: string[]; rule: string }[]
  /** What is judged: how biased a study is, or whether it can be trusted. The second is for randomised trials */
  kind: RobKind
  trust: boolean
  questions: Record<string, { number: string; text: string; answers: string[] }>
  answers: Record<string, string>
  effects: Record<string, string>
  guidance: string
  default_tool: string
  outcomes: string[]
  double: boolean
  figures: string[]
  papers: RobPaper[]
}

/** What the rules of a tool lead to. The lists hold one entry for each part, and only RoB 2 has them */
export interface RobRules { overall: string | null; signals?: Record<string, string>; asked?: string[][]; domains?: (string | null)[] }

export interface AdviceItem {
  id: string
  view: string
  text: string
  why: string
  must: boolean
  do: { kind: 'open' | 'job' | 'search'; label: string; view?: string; what?: AutoWork; sends?: boolean; source?: string; query?: string } | null
}
export interface AdviceData { mode: 'quiet' | 'advice' | 'work'; agreed: boolean; items: AdviceItem[]; hidden: number; job: Job }
export type AutoWork = 'search' | 'screen' | 'screen_again' | 'practice' | 'pdfs' | 'read' | 'read_new' | 'practice_read' | 'fill' | 'bias' | 'review'
export interface Review { date: string; changed: boolean; remarks: { text: string; advice: string; facts: string[] }[] }
export interface PrismaRow { item: string; topic: string; text: string; where: string; ready: boolean; left: string; draft: string; own: string }

export interface FieldList {
  fields: { id: string; name: string; type: string; unit: string; own: boolean }[]
  removed: FieldList['fields']
}

export interface AssistantAction {
  type: string
  rows?: AutoVariable[]
  lines?: string[]
  title: string
  detail: string
  button: string
  what?: AutoWork
  view?: string
  key?: string
  source?: string
  query?: string
  from_protocol?: boolean
  /** For the page that asks all papers */
  question?: string
  analysis?: string
  file?: string
}

export interface ProjectSummary {
  id: string
  title: string
  question: string
}

export interface Today {
  id: string
  title: string
  changed: string
  working: { step: string; done: number; total: number } | null
  items: { text: string; view: string; problem: boolean }[]
}

export interface PdfMatch {
  status: 'match' | 'guess' | 'none' | 'stored' | 'has_pdf' | 'excluded' | 'not_chosen'
  study_id: string | null
  title: string | null
}

export interface Preferences {
  version: string
  folder: string
  ai: { provider: 'gemini' | 'ollama'; gemini_key: boolean; model: string; ready: boolean; local: boolean }
  proxy: { typed: string; in_use: string | null }
  plugins: { id: string; on: boolean; active: boolean; needs_key: boolean; takes_key: boolean; has_key: boolean }[]
  /** Where full texts are looked for */
  fulltext: { id: string; on: boolean; takes: '' | 'key' | 'email'; needs: boolean; has: boolean }[]
  /** Advanced methods, off until they are turned on */
  methods: { id: string; on: boolean; name: string; about: string }[]
  library_link: string
  /** Look for free PDFs without being asked, once screening is done */
  fulltext_auto: boolean
  /** What the AI would exclude is read a second time */
  screen_twice: boolean
  search_monthly: boolean
  /** The made-up example library is shown, and the user's own projects are out of sight */
  example: boolean
}

export interface ListedProject extends ProjectSummary { state: 'active' | 'archived' | 'trashed'; since: string }
export interface Conversation { project: string; project_title: string; kind: 'assistant' | 'planning'; id: string; title: string; last: string; messages: number }
export interface SavedTurn { role: 'user' | 'assistant' | 'event'; text: string; actions?: (AssistantAction & { state?: 'done' | 'dismissed' })[] }

export interface Connection {
  services: { id: string; name: string; problem: string; allow: string }[]
  proxy: string | null
}

export interface ScreeningResult {
  /** Invented full texts. Missing in results of older versions */
  fulltext?: { good: number; kept: number; included: number; bad: number; set_aside: number; wrongly_included: number; papers: { name: string; right: Verdict; said: Verdict | 'none' }[] }
  id: string
  model: string
  date: string
  seconds: number
  app: string
  old: boolean
  found: number
  right: number
  interval: [number, number]
  set_aside: number
  wrong: number
  unsure: number
  none: number
  reviews: { name: string; right: number; included: number; unsure: number; excluded: number; wrong: number; set_aside: number; none: number }[]
  lost: { pmid: string; title: string; review: string; why: string[] }[]
}

export interface ScreeningTest {
  running: boolean
  model: string
  step: string
  done: number
  total: number
  left: number | null
  waiting: boolean
  stopping: boolean
  error: string
  results: ScreeningResult[]
  started: Record<string, number>
  models: string[]
  gemini: boolean
  local: boolean
  source: string
  fulltexts: number
  papers: number
  reviews: { name: string; cite: string; doi: string; right: number; wrong: number }[]
}

export interface LocalAi {
  running: boolean
  program: boolean
  program_bytes: number | null
  can_install: boolean
  installed: string[]
  in_use: string | null
  models: { id: string; name: string; bytes: number; memory: number; note?: string; terms?: string; group: 'ranked' | 'unranked' | 'no'; rank: number | null; score: [number, number] | null; speed: string; problem: 'memory' | 'disk' | null }[]
  recommended: string
  scores_from: string
  device: { chip: string; card: string; card_gb: number }
  memory_gb: number | null
  free_bytes: number
  job: { running: boolean; step: string; done: number; total: number; error: string; model: string }
  /** The model whose download was stopped or cut off */
  unfinished: string
}

export interface LibraryPaper {
  id: string; title: string; author: string; year: number | null
  in: { project: string; id: string; verdict: 'include' | 'screened' | 'open' | 'exclude' }[]
  pdf: { project: string; key: string } | null
  terms: [string, number][]
}

export interface Library {
  projects: { id: string; title: string }[]
  papers: LibraryPaper[]
  /** Pairs of places in `papers`, the last number is how strong the link is */
  ideas: [number, number, number][]
  cites: [number, number][]
  authors: [number, number, number][]
  missed: { id: string; title: string; author: string; year: number | null; doi: string | null; review: boolean; by: number[] }[]
  date: string | null
  new: number
  unknown: number
}

export interface Reference {
  id: string; title: string; year: number | null; authors: string[]; journal: string | null; doi: string | null; pmid: string | null
  /** `id` is empty for a paper that was added as a PDF, without a search */
  in: { project: string; id: string | null; key?: string; verdict: 'include' | 'screened' | 'open' | 'exclude' | 'added' }[]
  pdf: { project: string; key: string } | null
  libraries: string[]; tags: string[]; note: string
  added: string; edited: boolean; trashed: boolean
}
export interface References {
  projects: { id: string; title: string; archived: boolean }[]; libraries: { id: string; name: string }[]; papers: Reference[]
  searches: { id: string; name: string; look: Record<string, string> }[]
}
export type CiteStyle = 'vancouver' | 'ama' | 'apa' | 'harvard'
export interface SearchStep { done: boolean; query: string; count: number; why: string; by: '' | 'ai' | 'rule'; known: number; missed: number; size: 'few' | 'fine' | 'many' }
export interface TypedReference { text: string; title: string; authors: string[]; year: number | null; journal: string; doi: string | null; pmid: string | null }
export interface ReferenceList { entries: TypedReference[]; left: number }
export interface FoundPaper { title: string; authors: string[]; year: number | null; journal: string | null; doi: string | null; pmid: string | null; volume: string | null; issue: string | null; pages: string | null; retracted: boolean; from: string }
export interface CheckedReference { state: 'ok' | 'differs' | 'near' | 'none' | 'failed'; notes: string[]; differs: { what: string; here: string; there: string }[]; paper: FoundPaper | null; failed: string[] }
export interface Counted { name: string; count: number }
export interface PaperNumbers {
  scope: 'include' | 'screened' | 'open'; scopes: Record<'include' | 'screened' | 'open', number>; date: string | null; papers: number; known: number; without: number; free: number
  years: Counted[]; authors: Counted[]; countries: Counted[]; topics: Counted[]
  journals: { id: string; name: string; count: number; cites: number | null; h: number | null; doaj: boolean }[]
  cited: { id: string; title: string; year: number | null; count: number }[]
}
export interface ReferenceText { abstract: string | null; keywords: Keywords; details: Record<string, string>; kind: string; kinds: Record<string, string>; references: Record<CiteStyle, string> }
export type FoundText = { found: true; pdf: { project: string; key: string }; source?: string; version?: string; file?: string } | { found: false; why: string }

export interface StarText { abstract: string | null; authors: string; journal: string | null; doi: string | null; pmid: string | null; keywords: Keywords }

export interface AutoVariable {
  name: string
  type: string
  description: string
  unit: string
  options: string
  when?: string
  who?: string
}

export interface AutoPaper {
  id: string
  key: string | null
  title: string
  year: number | null
  doi: string | null
  pmid: string | null
  has_pdf: boolean
  retrieval: FullText['retrieval']
  read: boolean
  new_fields: number
  failed: string | null
  verified: number
  decision: Verdict | null
}

export interface AutoState {
  step: 'search' | 'screen' | 'papers' | 'values' | 'table'
  records: StudyRecord[]
  waiting: number
  duplicates: number
  papers: AutoPaper[]
  field_count: number
  known_missing: string[]
  /** Suggestions worth a new reading: from before the rules changed, or from before the reviewer corrected some */
  again: { old: number; corrections: number; ids: number }
  /** A random part of what would be excluded. `most` is the upper end of the 95% interval of the share that is wrong */
  check: { status: '' | 'offer' | 'open' | 'done'; left: string[]; total: number; kept: number; others: number; most: number | null } | null
  practice: {
    status: '' | 'offer' | 'decide' | 'waiting' | 'compare'
    round: number
    can_start: boolean
    ai_left?: number
    items: { id: string; mine: Verdict | null; ai: Verdict | null }[]
  }
  paper_practice: {
    status: '' | 'offer' | 'fill' | 'ready' | 'compare'
    papers: { key: string; title: string; verified: number; read: boolean }[]
    rows: { key: string; title: string; field_id: string; field: string; description: string; text: boolean; mine: string | null; ai: string | null; quote: string | null; page: number | null; same: boolean }[]
  }
  job: Job
}

/** `ready` says what confirming records: the value, that the paper lacks it, or nothing yet. */
export type AutoField = Field & { ready: 'value' | 'absent' | '' }

export interface AutoTable {
  fields: string[]
  rows: { key: string; result: string | null; name: string; title: string; author: string; year: number | null; cells: ({ value: string; quote: string | null; page: number | null } | null)[] }[]
}

export interface FinalCheckData {
  /** Set when work was done under an earlier version of the protocol */
  fits: { version: number } | null
  /** `waiting` papers were added after the last look */
  online: { date: string | null; asked: string[]; failed: string[]; waiting: number; numbered: number }
  groups: { name: string; items: { must: boolean; text: string; why: string; view: string | null; papers: string[] }[]; passed: string[] }[]
}

export interface Amstar {
  rows: { id: string; text: string; critical: boolean; why: string; proposed: string | null; own: string | null; answer: string | null; answers: { id: string; name: string }[] }[]
  open: number
  rating: string
}

/** A picture or table that can be saved. `path` is below the address of the project */
export interface AccuracyResult {
  id: string; outcome: string; date: string; studies: number; people: [number, number]
  sensitivity: string; specificity: string; positive_ratio: string; negative_ratio: string; odds_ratio: string
  deeks?: { p?: number; slope?: number; k?: number; note?: string }
  sd: [number, number]; correlation: number | null; warnings: string[]; excluded: { label: string; reason: string }[]; outdated: string[]
  per_thousand: Record<'true_positive' | 'false_negative' | 'true_negative' | 'false_positive', string> | null
}

interface Rows<T> { rows: T[]; problem: string }
/** Null for a method that is turned off or has no meaning for this analysis */
export interface TsaData {
  kind: 'events' | 'means' | 'none'
  problem: string
  verdict?: string
  required?: number
  people?: number
  assumed?: string
  crossed?: string | null
  reached?: boolean
  looks?: { label: string; year: number; people: number; z: number; boundary: number }[]
}

export interface BayesData {
  problem: string
  suggested: number | null
  scale?: number
  pooled?: string
  predicted?: string
  tau?: string
  below?: number | null
  null?: string
  frequentist?: string
  frequentist_name?: string
}

export interface RveData { problem: string; result?: string; p?: number; df?: number; clusters?: number; effects?: number; few?: boolean; inverse_variance?: boolean }
export interface GoshData { problem: string; studies: string[]; every?: boolean }

export interface FurtherData {
  small_study: Rows<{ name: string; t: number; df: number; p: number }> | null
  influence: Rows<{ label: string; residual: number; dffits: number; cook: number; tau2_without: number; weight: number; marked: boolean }> | null
  plots: { id: string; name: string; about: string }[]
  cumulative: Rows<{ label: string; year: number; studies: number; result: string }> | null
  regression: {
    offered: { id: string; name: string; studies: number }[]
    saved: { id: string; names: string[]; studies: number; rows: { name: string; estimate: string; p: number; p_shuffled?: number | null }[]; p: number; r2: number | null; tau2: number; q_p: number; scale: string; warnings: string[]; bubble: boolean; outdated: boolean; permutation?: { p: number; shuffles: number; exact: boolean } | null }[]
  } | null
}

export interface DraftPart { text: string; source?: string; analysis?: string | null }

export interface FragilityData {
  problem: string
  index?: number | null
  significant?: boolean
  p_before?: number
  p_after?: number | null
  verdict?: string
  quotient?: number | null
  people?: number
  changes?: { study: string; group: string; events: number }[]
}
export interface DraftData {
  /** The last saved Word file, and what is different now */
  saved: { date: string; changed: { name: string; old: string | null; new: string | null }[] } | null
  lines: { style: string; parts?: DraftPart[]; rows?: DraftPart[][][] }[]
}

export interface ProjectFile {
  kind: 'picture' | 'table'
  title: string
  about: string
  path: string
  file: string
  old: boolean
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new Error('Murph is not running. Start it again, then reload this page.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new Error(data?.error ?? 'Something went wrong in Murph. Look at its terminal window for details.')
  return data
}

const post = <T,>(url: string, body: unknown) =>
  request<T>(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

const project = (pid: string) => `/api/projects/${pid}`
const paper = (pid: string, key: string) => `${project(pid)}/papers/${key}`

const shown = (result: string | null, reviewer = '') => {
  const asked = new URLSearchParams({ ...(result && { result }), ...(reviewer && { reviewer }) }).toString()
  return asked && `?${asked}`
}

export const api = {
  shareLessons: (body: { done: string[]; last?: string; notes?: unknown }) => post<{ done: string[]; last: string; notes?: import('./galaxy/progress').Notes }>('/api/galaxy', body),
  startChat: (text: string, consent: boolean) => post<{ id?: string; import?: string }>('/api/chats', { text, consent }),
  startBring: (body: { pid?: string; text?: string; files?: boolean }) => post<{ id: string }>('/api/imports', body),
  bring: (id: string) => request<Bringing>(`/api/imports/${id}`),
  changeBring: (id: string, changes: BringChange[]) => post<Bringing>(`/api/imports/${id}`, { changes }),
  bringFile: (id: string, file: File) => request<Bringing>(`/api/imports/${id}/file?${new URLSearchParams({ name: file.name })}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file }),
  bringZotero: (id: string, c: ZoteroCollection) => post<Bringing>(`/api/imports/${id}/zotero`, { library: c.library, key: c.key }),
  sayBring: (id: string, text: string, consent: boolean) => post<Bringing>(`/api/imports/${id}/say`, { text, consent }),
  lookBring: (id: string) => post<Bringing>(`/api/imports/${id}/say`, { look: true, consent: true }),
  lookUpBring: (id: string) => post<Bringing>(`/api/imports/${id}/look-up`, {}),
  confirmBring: (id: string, name: string) => post<{ pid: string }>(`/api/imports/${id}/confirm`, { name }),
  brought: (pid: string) => request<BroughtData>(`${project(pid)}/brought`),
  saveBefore: (pid: string, searches: Bringing['searches'], counts: Record<string, number | null>) => post<BroughtData>(`${project(pid)}/brought/numbers`, { searches, counts }),
  undoBring: (pid: string) => post<{ id: string }>(`${project(pid)}/brought/undo`, {}),
  compare: (pid: string) => request<CompareData>(`${project(pid)}/brought/compare`),
  comparePaper: (pid: string, key: string) => request<ComparePaper>(`${project(pid)}/brought/compare?paper=${key}`),
  chat: (pid: string) => request<ChatState>(`${project(pid)}/chat`),
  sendChat: (pid: string, body: object) => post<ChatState>(`${project(pid)}/chat`, body),
  confirmChat: (pid: string, plan: Plan, name: string) => post<{ view: string }>(`${project(pid)}/chat/confirm`, { plan, name }),
  changeKeyword: (pid: string, side: keyof Keywords, word: string, on: boolean) => post<Keywords>(`${project(pid)}/keywords`, { side, word, on }),
  citations: (pid: string) => request<Record<'final' | 'screened' | 'all', number>>(`${project(pid)}/citations`),
  citationsFile: (pid: string, format: string, set: string) => `${project(pid)}/citations/${format}?set=${set}`,
  ask: (pid: string, body: object) => post<{ reply: string; actions: AssistantAction[]; chat: string }>(`${project(pid)}/assistant`, body),
  applySuggestion: (pid: string, action: AssistantAction, consent: boolean) =>
    post<{ message: string; searches?: Record<string, string>; import?: string; analysis?: string; next?: AssistantAction }>(`${project(pid)}/assistant/apply`, { action, consent }),
  showExample: (on: boolean, again = false) => post<{ on: boolean }>('/api/example', { on, again }),
  checkConnection: () => post<Connection>('/api/connection', {}),
  auto: (pid: string) => request<AutoState>(`${project(pid)}/auto`),
  autoJob: (pid: string) => request<Job>(`${project(pid)}/auto/job`),
  autoRun: (pid: string, what: AutoWork, body: object = {}) => post<AutoState>(`${project(pid)}/auto/run`, { what, ...body }),
  advice: (pid: string) => request<AdviceData>(`${project(pid)}/advice`),
  sayAdvice: (pid: string, how: 'later' | 'never' | 'restore', id: string, text: string) => post<AdviceData>(`${project(pid)}/advice`, { how, id, text }),
  aiMode: (pid: string, mode: string, consent: boolean) => post<AdviceData>(`${project(pid)}/ai-mode`, { mode, consent }),
  prepare: (pid: string, again = false) => post<{ started: boolean }>(`${project(pid)}/prepare`, { again }),
  draftBias: (pid: string, id: string, tool: string, consent: boolean) => post<object>(`${project(pid)}/risk-of-bias/draft`, { id, tool, consent }),
  review: (pid: string) => request<Review | null>(`${project(pid)}/review`),
  prismaChecklist: (pid: string) => request<{ rows: PrismaRow[] }>(`${project(pid)}/prisma-checklist`),
  keepSentence: (pid: string, item: string, text: string) => post<{ rows: PrismaRow[] }>(`${project(pid)}/prisma-checklist`, { item, text }),
  autoStop: (pid: string) => post<AutoState>(`${project(pid)}/auto/stop`, {}),
  autoScreening: (pid: string, reviewer_id: string, decisions: { id: string; decision: Verdict }[], read: boolean, consent: boolean) =>
    post<AutoState>(`${project(pid)}/auto/screening`, { reviewer_id, decisions, read, consent }),
  autoValues: (pid: string, key: string) => request<{ fields: AutoField[]; results: string[] }>(`${project(pid)}/auto/papers/${key}`),
  autoConfirm: (pid: string, key: string, reviewer_id: string, seen: Record<string, string | null>, checked: string[]) =>
    post<{ fields: AutoField[] }>(`${project(pid)}/auto/papers/${key}`, { reviewer_id, seen, checked }),
  excludeCheck: (pid: string, body: object) => post<AutoState>(`${project(pid)}/auto/check`, body),
  doubts: (pid: string) => request<Doubt[]>(`${project(pid)}/doubts`),
  sureAbout: (pid: string, event: string) => post<Doubt[]>(`${project(pid)}/doubts`, { event }),
  weights: (pid: string) => request<Weight[]>(`${project(pid)}/weights`),
  setWeight: (pid: string, key: string, level: Level) => post<Weight[]>(`${project(pid)}/weights`, { key, level }),
  ownCheck: (pid: string, stage: string, reviewer: string) => request<OwnCheckState>(`${project(pid)}/own-check?stage=${stage}&reviewer=${encodeURIComponent(reviewer)}`),
  changeOwnCheck: (pid: string, body: object) => post<OwnCheckState>(`${project(pid)}/own-check`, body),
  screeningScore: (pid: string) => request<Record<'abstracts' | 'blind' | 'fulltext', SuggestionScore>>(`${project(pid)}/screening-score`),
  checkCriteria: (pid: string, id: string | null, consent: boolean) => post<object>(`${project(pid)}/fulltext/criteria`, { id, consent }),
  practice: (pid: string, body: object) => post<AutoState>(`${project(pid)}/auto/practice`, body),
  practicePapers: (pid: string, body: object) => post<AutoState>(`${project(pid)}/auto/practice-papers`, body),
  checkSearch: (pid: string, papers: string, searches: { source: string; query: string }[]) =>
    post<{ papers: KnownPaper[] }>(`${project(pid)}/known-papers`, { papers, searches }),
  autoTable: (pid: string) => request<AutoTable>(`${project(pid)}/auto/table`),
  library: (pid?: string) => request<Library>(`/api/library${pid ? `?project=${encodeURIComponent(pid)}` : ''}`),
  findCitations: (pid?: string) => post<Library>(`/api/library/citations${pid ? `?project=${encodeURIComponent(pid)}` : ''}`, {}),
  star: (which: Record<string, string>) => request<StarText>(`/api/library/paper?${new URLSearchParams(which)}`),
  addMissed: (pid: string, work: string) => post<{ id: string | null }>('/api/library/add', { project: pid, work }),
  references: () => request<References>('/api/references'),
  reference: (id: string) => request<ReferenceText>(`/api/references/paper?${new URLSearchParams({ id })}`),
  saveReference: (ids: string[], change: { note: string } | { tag: string; on: boolean }) => post<object>('/api/references/paper', { ids, ...change }),
  cite: (ids: string[], style: CiteStyle, how: { in_text?: boolean; numbered?: boolean } = {}) => post<{ text: string }>('/api/references/cite', { ids, style, ...how }),
  addNumbers: (text: string, to: { library?: string; project?: string }) => post<{ added: number; already: number; missing: string[]; ids: string[] }>('/api/references/add', { text, ...to }),
  editReference: (id: string, change: { values: Record<string, string> } | { undo: true }) => post<object>('/api/references/edit', { id, ...change }),
  duplicates: () => request<{ groups: string[][]; in_projects: number }>('/api/references/duplicates'),
  mergeReferences: (ids: string[], keep: string) => post<{ id: string }>('/api/references/merge', { ids, keep }),
  saveSearch: (name: string, look: Record<string, string>) => post<object>('/api/references/searches', { name, look }),
  removeSearch: (id: string) => post<object>('/api/references/searches', { remove: id }),
  findPdf: (id: string) => post<FoundText>('/api/references/find-pdf', { id }),
  takeDownload: (id: string) => post<FoundText>('/api/references/take-download', { id }),
  ownPdf: (id: string, file: File) => request<object>(`/api/references/own-pdf?${new URLSearchParams({ id })}`, { method: 'POST', headers: { 'Content-Type': 'application/pdf' }, body: file }),
  referencePdf: (pdf: { project: string; key: string }): string => (pdf.project ? api.pdfUrl(pdf.project, pdf.key) : `/api/references/own-pdf/${pdf.key}`),
  pdfsFile: (ids: string[]) => `/api/references/pdfs?${new URLSearchParams({ ids: ids.join(',') })}`,
  everyProject: () => request<ListedProject[]>('/api/projects?all=1'),
  changeProject: (pid: string, action: 'rename' | 'archive' | 'unarchive' | 'trash' | 'restore' | 'delete', name?: string) => post<object>(`${project(pid)}/state`, { action, name }),
  conversations: (pid?: string) => request<Conversation[]>(pid ? `${project(pid)}/conversations` : '/api/conversations'),
  conversation: (pid: string, id: string) => request<{ id: string; title: string; turns: SavedTurn[] }>(`${project(pid)}/conversations/${id}`),
  noteConversation: (pid: string, id: string, body: object) => post<object>(`${project(pid)}/conversations/${id}`, body),
  referencesFile: (format: string, which: Record<string, string>) => `/api/references/export/${format}?${new URLSearchParams(which)}`,
  changeLibrary: (body: { action: 'create' | 'rename' | 'duplicate' | 'delete'; id?: string; name?: string; project?: boolean }) => post<{ id: string }>('/api/libraries', body),
  filePapers: (body: { action: 'copy' | 'move' | 'remove' | 'trash' | 'restore' | 'delete'; ids: string[]; from?: string; to?: string; to_project?: boolean }) => post<{ added: number; already: number }>('/api/libraries/papers', body),
  importToLibrary: (library: string, file: File) =>
    request<{ added: number; already: number }>(`/api/libraries/import?${new URLSearchParams({ library, name: file.name })}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file }),
  keepPdf: (pid: string, id: string, file: File) =>
    request<{ key: string }>(`/api/references/pdf?${new URLSearchParams({ project: pid, id })}`, { method: 'POST', headers: { 'Content-Type': 'application/pdf' }, body: file }),
  missed: (pid: string) => request<{ count: number }>(`${project(pid)}/missed`),
  values: (pid: string) => request<AllValuesData>(`${project(pid)}/values`),
  extractedFile: (pid: string, kind: 'xlsx' | 'csv') => `${project(pid)}/extracted.${kind}`,
  autoTableFile: (pid: string) => `${project(pid)}/auto/table.csv`,
  addVariables: (pid: string, variables: AutoVariable[]) => post<{ created: number }>(`${project(pid)}/fields`, { variables }),
  fields: (pid: string) => request<FieldList>(`${project(pid)}/fields`),
  changeField: (pid: string, id: string, body: { name: string } | { remove: true } | { back: true }) => post<FieldList>(`${project(pid)}/fields/${id}`, body),
  preferences: () => request<Preferences>('/api/settings'),
  savePreferences: (body: object) => post<Preferences>('/api/settings', body),
  localAi: () => request<LocalAi>('/api/local-ai'),
  ready: () => request<Ready>('/api/ready'),
  screeningTest: () => request<ScreeningTest>('/api/screening-test'),
  changeScreeningTest: (action: 'start' | 'stop', model: string, consent: boolean) => post<ScreeningTest>('/api/screening-test', { action, model, consent }),
  changeReady: (action: 'test' | 'stop' | 'begin', consent = false) => post<Ready>('/api/ready', { action, consent }),
  changeLocalAi: (action: 'set_up' | 'cancel' | 'start' | 'remove', model = '') => post<LocalAi>('/api/local-ai', { action, model }),
  protocol: (pid: string) => request<Protocol>(`${project(pid)}/protocol`),
  saveProtocol: (pid: string, body: object) => post<Protocol>(`${project(pid)}/protocol`, body),
  search: (pid: string) => request<SearchData>(`${project(pid)}/search`),
  searchWords: (pid: string, change: { narrow?: boolean; skip?: string[] } = {}) => post<SearchData>(`${project(pid)}/search-words`, change),
  followCitations: (pid: string) => request<CitationLook>(`${project(pid)}/search/citations`),
  addCitations: (pid: string, ways: { back: boolean; forward: boolean }) => post<SearchData>(`${project(pid)}/search/citations`, ways),
  askPapers: (pid: string) => request<PaperQuestions>(`${project(pid)}/ask-papers`),
  askAllPapers: (pid: string, question: string, papers: string[] | null, consent: boolean) => post<PaperQuestions>(`${project(pid)}/ask-papers`, { question, papers, consent }),
  removeQuestion: (pid: string, id: string) => post<PaperQuestions>(`${project(pid)}/ask-papers/${id}/remove`, {}),
  startLooks: () => post<{ running: boolean }>('/api/search-looks', {}),
  looks: () => request<{ running: boolean }>('/api/search-looks'),
  putLookAside: (pid: string) => post<SearchData>(`${project(pid)}/search/look/aside`, {}),
  searchAgain: (pid: string, source: string) => post<SearchData>(`${project(pid)}/search/again`, { source }),
  likelyFirst: (pid: string, reviewer: string) => request<{ ids: string[]; learned: number }>(`${project(pid)}/screening/order?reviewer=${reviewer}`),
  searchStep: (pid: string, body: { source: string; query?: string; tried: { query: string; count: number }[]; consent: boolean }) => post<SearchStep>(`${project(pid)}/search/step`, body),
  paperNumbers: (pid: string, papers = '') => request<PaperNumbers>(`${project(pid)}/numbers${papers && `?papers=${papers}`}`),
  lookUpNumbers: (pid: string, papers = '') => post<PaperNumbers>(`${project(pid)}/numbers${papers && `?papers=${papers}`}`, {}),
  readReferences: (text: string) => post<ReferenceList>('/api/reference-check/read', { text }),
  readReferenceFile: (file: File) => request<ReferenceList>(`/api/reference-check/file?${new URLSearchParams({ name: file.name })}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file }),
  checkReferences: (entries: TypedReference[]) => post<{ results: CheckedReference[] }>('/api/reference-check', { entries }),
  keepReferences: (name: string, papers: FoundPaper[]) => post<{ library: string; added: number }>('/api/reference-check/keep', { name, papers }),
  runSearch: (pid: string, source: string, query: string, limit: number) => post<SearchData>(`${project(pid)}/search`, { source, query, limit }),
  editRun: (pid: string, rid: string, query: string, date: string) => post<SearchData>(`${project(pid)}/search/runs/${rid}`, { query, date }),
  importFile: (pid: string, source: string, file: File) =>
    request<SearchData>(`${project(pid)}/import?${new URLSearchParams({ source, name: file.name })}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: file,
    }),
  zotero: () => request<{ collections: ZoteroCollection[] }>('/api/zotero'),
  fromZotero: (pid: string, c: ZoteroCollection) =>
    post<{ search: SearchData; added: number; already: number; alone: number; pdfs: { id: string; files: string[] }[] }>(`${project(pid)}/zotero`, { library: c.library, key: c.key }),
  pdfFromZotero: (pid: string, library: string, paper: { id: string; files: string[] }) =>
    post<{ state: 'added' | 'missing' | 'has' }>(`${project(pid)}/zotero/pdf`, { library, ...paper }),
  settlePair: (pid: string, a: string, b: string, same: boolean) => post<object>(`${project(pid)}/duplicates`, { a, b, same }),
  analysis: (pid: string) => request<AnalysisData>(`${project(pid)}/analysis`),
  checkAnalysis: (pid: string, body: object) => post<AnalysisCheck>(`${project(pid)}/analysis/check`, body),
  dataset: (pid: string, outcome: string, type: string, standalone: boolean, choices: Record<string, string[]>) =>
    request<Dataset>(`${project(pid)}/dataset?${new URLSearchParams({ outcome, type, standalone: standalone ? '1' : '0', choices: JSON.stringify(choices) })}`),
  analyse: (pid: string, body: object) => post<{ id: string }>(`${project(pid)}/analysis`, body),
  result: (pid: string, id: string) => request<Result>(`${project(pid)}/analysis/${id}`),
  accuracy: (pid: string, id: string, prevalence = '') => request<AccuracyResult>(`${project(pid)}/accuracy/${id}?prevalence=${encodeURIComponent(prevalence)}`),
  modelForms: (pid: string) => request<ModelForm[]>(`${project(pid)}/models`),
  modelRows: (pid: string, kind: string, input: string, outcome: string) => request<{ rows: Record<string, string>[] }>(`${project(pid)}/models/rows?${new URLSearchParams({ kind, input, outcome })}`),
  runModel: (pid: string, body: object) => post<{ id: string }>(`${project(pid)}/models`, body),
  model: (pid: string, id: string) => request<ModelResult>(`${project(pid)}/models/${id}`),
  modelFile: (pid: string, id: string, name: string) => `${project(pid)}/models/${id}/${name}`,
  accuracyFile: (pid: string, id: string, name: string) => `${project(pid)}/accuracy/${id}/${name}`,
  further: (pid: string, id: string) => request<FurtherData>(`${project(pid)}/analysis/${id}/further`),
  rve: (pid: string, id: string) => request<RveData>(`${project(pid)}/analysis/${id}/rve`),
  fragility: (pid: string, id: string) => request<FragilityData>(`${project(pid)}/analysis/${id}/fragility`),
  gosh: (pid: string, id: string) => request<GoshData>(`${project(pid)}/analysis/${id}/gosh`),
  bayes: (pid: string, id: string, query: string) => request<BayesData>(`${project(pid)}/analysis/${id}/bayes?${query}`),
  tsa: (pid: string, id: string, query: string) => request<TsaData>(`${project(pid)}/analysis/${id}/tsa?${query}`),
  regression: (pid: string, id: string, covariates: string[]) => post<FurtherData>(`${project(pid)}/analysis/${id}/regression`, { covariates }),
  resultFile: (pid: string, id: string, name: string) => `${project(pid)}/analysis/${id}/${name}`,
  grade: (pid: string, id: string, body: object) => post<GradeData>(`${project(pid)}/analysis/${id}/grade`, body),
  samePeople: (pid: string, a: string, b: string, same: boolean, reviewer_id: string) => post<object>(`${project(pid)}/same-people`, { a, b, same, reviewer_id }),
  stillFits: (pid: string, version: number, reviewer_id: string) => post<object>(`${project(pid)}/still-fits`, { version, reviewer_id }),
  summary: (pid: string) => request<SummaryRow[]>(`${project(pid)}/summary`),
  summaryDocument: (pid: string) => `${project(pid)}/summary.docx`,
  setDirection: (pid: string, id: string, better: string | null, reviewer_id: string) => post<{ better: 'more' | 'less' | null }>(`${project(pid)}/analysis/${id}/direction`, { better, reviewer_id }),
  baseline: (pid: string, id: string, body: object) => post<SummaryRow[]>(`${project(pid)}/analysis/${id}/baseline`, body),
  summaryFile: (pid: string) => `${project(pid)}/summary.xlsx`,
  rob: (pid: string, outcome: string, reviewer: string, kind: RobKind) => request<RobData>(`${project(pid)}/risk-of-bias?outcome=${encodeURIComponent(outcome)}&reviewer=${reviewer}&kind=${kind}`),
  saveRob: (pid: string, body: object) => post<RobData>(`${project(pid)}/risk-of-bias`, body),
  suggestRob: (pid: string, body: object) => post<RobRules>(`${project(pid)}/risk-of-bias/suggest`, body),
  robFigure: (pid: string, tool: string, outcome: string) => `${project(pid)}/risk-of-bias/${tool}.svg?outcome=${encodeURIComponent(outcome)}`,
  finalCheck: (pid: string) => request<FinalCheckData>(`${project(pid)}/final-check`),
  checkPapers: (pid: string) => post<FinalCheckData>(`${project(pid)}/final-check/papers`, {}),
  amstar: (pid: string) => request<Amstar>(`${project(pid)}/amstar`),
  answerAmstar: (pid: string, id: string, answer: string) => post<Amstar>(`${project(pid)}/amstar`, { id, answer }),
  draft: (pid: string) => request<DraftData>(`${project(pid)}/draft`),
  files: (pid: string) => request<ProjectFile[]>(`${project(pid)}/files`),
  fileUrl: (pid: string, path: string) => `${project(pid)}/${path}`,
  double: (pid: string) => request<Double>(`${project(pid)}/double`),
  changeDouble: (pid: string, body: { on?: boolean; names?: string[]; bias?: boolean; values?: boolean; add?: 'values' }) => post<Double>(`${project(pid)}/double`, body),
  backupUrl: (pid: string) => `${project(pid)}/backup.murph`,
  lookAtBackup: (file: File) => request<BackupFile>('/api/backups', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file }),
  restoreBackup: (id: string, how: 'new' | 'replace' | 'merge') => post<{ id: string; kept: string | null; merged?: Merged }>(`/api/backups/${id}`, { replace: how === 'replace', merge: how === 'merge' }),
  dropBackup: (id: string) => post<object>(`/api/backups/${id}`, { cancel: true }),
  zipUrl: (pid: string, pictures: string[]) => `${project(pid)}/files.zip?png=${pictures.join(',')}`,
  keepPicture: (picture: Blob) => request<{ id: string }>('/api/pictures', { method: 'POST', headers: { 'Content-Type': 'image/png' }, body: picture }),
  pictureUrl: (id: string, name: string, mm = 0) => `/api/pictures/${id}/${encodeURIComponent(name)}${mm ? `?mm=${mm}` : ''}`,
  prismaUrl: (pid: string) => `${project(pid)}/prisma.svg`,
  projects: () => request<ProjectSummary[]>('/api/projects'),
  project: (pid: string) => request<Project>(project(pid)),
  paper: (pid: string, key: string, result: string | null, reviewer: string) => request<PaperData>(paper(pid, key) + shown(result, reviewer)),
  addResult: (pid: string, key: string, name: string, separate: boolean) => post<{ id: string }>(`${paper(pid, key)}/results`, { name, separate }),
  removeResult: (pid: string, key: string, id: string) => post<object>(`${paper(pid, key)}/results`, { remove: id }),
  findResults: (pid: string, key: string, consent: boolean) =>
    post<{ groups: { name: string; separate: boolean; quote: string; page: number }[] }>(`${paper(pid, key)}/results/find`, { consent }),
  pdfUrl: (pid: string, key: string) => `${paper(pid, key)}/pdf`,
  verify: (pid: string, key: string, result: string | null, body: { reviewer_id: string } & Record<string, unknown>) => post<PaperData>(`${paper(pid, key)}/verify${shown(result, body.reviewer_id)}`, body),
  figure: <T,>(pid: string, key: string, result: string | null, body: { reviewer_id: string } & Record<string, unknown>) => post<T>(`${paper(pid, key)}/figure${shown(result, body.reviewer_id)}`, body),
  convert: <T,>(pid: string, key: string, result: string | null, body: { reviewer_id: string } & Record<string, unknown>) => post<T>(`${paper(pid, key)}/convert${shown(result, body.reviewer_id)}`, body),
  propose: (pid: string, key: string, result: string | null, consent: boolean) => post<PaperData>(`${paper(pid, key)}/propose${shown(result)}`, { consent }),
  screening: (pid: string, reviewer: string) => request<StudyRecord[]>(`${project(pid)}/screening?reviewer=${reviewer}`),
  fulltext: (pid: string, reviewer: string) => request<FullText[]>(`${project(pid)}/fulltext?reviewer=${reviewer}`),
  decide: (pid: string, body: object) => post<StudyRecord>(`${project(pid)}/decisions`, body),
  retrieval: (pid: string, study_id: string, status: string, reason = '') =>
    post<object>(`${project(pid)}/retrieval`, { study_id, status, reason }),
  addFields: (pid: string, outcome: string, outcome_type: string) =>
    post<{ created: number }>(`${project(pid)}/fields`, { outcome, outcome_type }),
  addReviewer: (pid: string, name: string) => post<{ id: string; name: string }>(`${project(pid)}/reviewers`, { name }),
  today: (pid: string) => request<Today>(`${project(pid)}/today`),
  matchPdf: (pid: string, file: File) =>
    request<PdfMatch>(`${project(pid)}/pdfs/match?${new URLSearchParams({ name: file.name })}`, { method: 'POST', headers: { 'Content-Type': 'application/pdf' }, body: file }),
  upload: (pid: string, file: File, studyId: string | null) => {
    const query = new URLSearchParams(studyId ? { study_id: studyId } : { title: file.name.replace(/\.pdf$/i, '') })
    return request<{ key: string }>(`${project(pid)}/pdfs?${query}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/pdf' },
      body: file,
    })
  },
}

export const SOURCES: Record<string, string> = { pubmed: 'PubMed', openalex: 'OpenAlex', europepmc: 'Europe PMC', scopus: 'Scopus', wos: 'Web of Science', embase: 'Embase', clinicaltrials: 'ClinicalTrials.gov', ictrp: 'WHO ICTRP', central: 'Cochrane CENTRAL', cinahl: 'CINAHL', psycinfo: 'APA PsycInfo', lilacs: 'LILACS', scholar: 'Google Scholar', semantic: 'Semantic Scholar', arxiv: 'arXiv', crossref_search: 'Crossref', datacite: 'DataCite', library: 'Reference library' }

export const TYPES: Record<string, string> = {
  proportion: 'Proportion, one group',
  single_mean: 'Mean, one group',
  binary: 'Events, two groups',
  continuous: 'Means, two groups',
  time_to_event: 'Hazard ratio',
  rate: 'Rate with person-years, one group',
  rate_ratio: 'Rates with person-years, two groups',
  correlation: 'Correlation',
  accuracy: 'Accuracy of a test',
  adjusted: 'Result with its CI, as the paper gives it (adjusted)',
}

export const message = (error: unknown) => (error instanceof Error ? error.message : String(error))

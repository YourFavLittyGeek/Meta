import list from '../../meta_engine/core/frameworks.json'

export interface Framework {
  id: string
  name: string
  about: string
  ask: string
  elements: { field: string; letter: string; label: string }[]
  searched: string[]
  single: boolean
  pools: boolean
}

export const FRAMEWORKS: Framework[] = list
export const framework = (id: string) => FRAMEWORKS.find((f) => f.id === id) ?? FRAMEWORKS[0]

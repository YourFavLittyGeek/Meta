/** A small coloured square with the first letter. It keeps its colour, because that comes from the id. */
export const Tile = ({ id, title }: { id: string; title: string }) => (
  <i className="tile" data-tone={[...id].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 9973, 7) % 6} aria-hidden="true">{[...title.trim()][0]?.toUpperCase() ?? '·'}</i>
)

const TONES: Record<string, number> = { pubmed: 1, openalex: 4, europepmc: 2, scopus: 0, wos: 3, embase: 5, clinicaltrials: 5, ictrp: 4, central: 3, cinahl: 1, psycinfo: 0, lilacs: 2, scholar: 4, semantic: 0, arxiv: 5, crossref_search: 3, datacite: 1, library: 2 }
/** A database, each with a colour of its own */
export const SourceTile = ({ id, name }: { id: string; name: string }) => <i className="tile" data-tone={TONES[id] ?? 2} aria-hidden="true">{name[0]}</i>

# Corpus Redistribution Licence Audit

Audited all 26 downloaded Europe PMC XML files in `corpus/jats/` prior to publishing `testing/document-ingestion-p0`.

## Excluded from Git Push (6 files — CC BY-NC / CC BY-NC-ND)

Excluded via `research/document_ingestion_p0/.gitignore` because NonCommercial (`NC`) or NoDerivatives (`ND`) licences do not unambiguously permit redistribution inside this repository. Their metadata, DOIs, PMCIDs, source URLs, and SHA-256 hashes remain preserved in `manifest.json`.

| File | Licence |
| --- | --- |
| `corpus/jats/PMC11608469.xml` | `CC BY-NC-ND 4.0` |
| `corpus/jats/PMC11625435.xml` | `CC BY-NC 3.0` |
| `corpus/jats/PMC13770952.xml` | `CC BY-NC-ND 4.0` |
| `corpus/jats/PMC13855339.xml` | `CC BY-NC 4.0` |
| `corpus/jats/PMC13871218.xml` | `CC BY-NC-ND 4.0` |
| `corpus/jats/PMC13876743.xml` | `CC BY-NC 4.0` |

## Included in Git Push (20 files — CC BY 4.0 / CC BY)

`PMC11620559.xml`, `PMC11674304.xml`, `PMC11682608.xml`, `PMC11701459.xml`, `PMC11712119.xml`, `PMC11714742.xml`, `PMC11715344.xml`, `PMC11715386.xml`, `PMC11743465.xml`, `PMC11809628.xml`, `PMC12259690.xml`, `PMC13811682.xml`, `PMC13820110.xml`, `PMC13828998.xml`, `PMC13831379.xml`, `PMC13837105.xml`, `PMC13877138.xml`, `PMC13877157.xml`, `PMC13879942.xml`, `PMC13885525.xml`.

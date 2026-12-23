Scripts of the measurements. Run them from this folder's parent.

Two environments were used: `app` (DALIL's own packages with pypdf 7.4.2, pdfplumber 0.11.11, rapidocr 3.10.1, and PyMuPDF 2.3 for comparison only)
and `doc` (docling 2.159.2, torch 2.16.0 CPU, transformers 5.27.1, sentence-transformers 6.3.0). `runret.sh` expects them as `app/` and `doc/`,
and an existing `out/` folder. Computer: shared Linux virtual machine, 4 processor cores, 16 GB, no graphics chip.
The scripts import DALIL but do not change it. They download papers, one test set and small models (under 2 GB in total).

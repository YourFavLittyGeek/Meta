while pgrep -f code/tables_docling.py >/dev/null; do sleep 1; done
P=doc/bin/python; export OMP_NUM_THREADS=2 HF_HOME=$PWD/hfcache TOKENIZERS_PARALLELISM=false
$P code/encode.py out nfcorpus medcpt 0 2 & $P code/encode.py out nfcorpus medcpt 1 2 & wait
$P code/encode.py out nfcorpus bge 0 2 & $P code/encode.py out nfcorpus bge 1 2 & wait
$P code/retrieval.py out/nfcorpus.json nfcorpus & app/bin/python code/scale.py out & wait

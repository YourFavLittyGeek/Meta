P=doc/bin/python; export OMP_NUM_THREADS=2 HF_HOME=$PWD/hfcache TOKENIZERS_PARALLELISM=false
$P benchmark/encode.py out nfcorpus medcpt 0 2 & $P benchmark/encode.py out nfcorpus medcpt 1 2 & wait
$P benchmark/encode.py out nfcorpus bge 0 2 & $P benchmark/encode.py out nfcorpus bge 1 2 & wait
$P benchmark/retrieval.py out/nfcorpus.json nfcorpus & app/bin/python benchmark/scale.py out & wait

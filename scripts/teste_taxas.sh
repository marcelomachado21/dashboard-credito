set -x
rm -rf site/data && mkdir -p site/data raw out/shots
git fetch -q --depth 1 origin dados && git archive FETCH_HEAD | tar -x -C site/data
python3 -I scripts/atualiza_taxas.py raw site/data
cp site/data/taxas.json out/
pip install -q playwright && python3 -m playwright install --with-deps chromium > /dev/null 2>&1
(cd site && python3 -m http.server 8765 > /dev/null 2>&1 &) ; sleep 2
python3 scripts/teste_telas.py

set -x
rm -rf site/data && mkdir -p site/data raw out/shots
git fetch -q --depth 1 origin dados && git archive FETCH_HEAD | tar -x -C site/data
python3 -I scripts/atualiza_taxas.py raw site/data
cp site/data/taxas.json out/
git show origin/main:site/index.html > site/index_main.html 2>/dev/null || (git fetch -q --depth 1 origin main && git show FETCH_HEAD:site/index.html > site/index_main.html)
pip install -q playwright && python3 -m playwright install --with-deps chromium > /dev/null 2>&1
(cd site && python3 -m http.server 8765 > /dev/null 2>&1 &) ; sleep 2
python3 scripts/teste_telas.py

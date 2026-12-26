set -x
mkdir -p out/shots
pip install -q playwright && python3 -m playwright install --with-deps chromium > /dev/null 2>&1
python3 scripts/teste_ao_vivo.py

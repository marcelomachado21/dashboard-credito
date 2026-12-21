import subprocess,sys,json,os,shutil
os.environ["CONC_MINUTOS"]="25"
subprocess.run("mkdir -p site/data && git fetch -q --depth 1 origin dados && git archive FETCH_HEAD | tar -x -C site/data && (which pdftotext || (sudo apt-get -qq update && sudo apt-get -qq install -y poppler-utils))",shell=True,check=True)
r=subprocess.run([sys.executable,"-I","scripts/atualiza_tudo.py","--so=concentracao"],capture_output=True,text=True); print(r.stdout[-3000:],r.stderr[-2000:])
print(json.load(open("site/data/status.json"))["bases"].get("concentracao"))
for f in ("concentracao.json","concentracao_controle.json","baixas.json","status.json"): shutil.copy("site/data/"+f,"out/")

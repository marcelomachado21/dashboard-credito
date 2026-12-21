import os,subprocess,sys,json
os.makedirs("site/data",exist_ok=True)
subprocess.run("git fetch -q --depth 1 origin dados && git archive FETCH_HEAD | tar -x -C site/data",shell=True,check=True)
print(subprocess.run([sys.executable,"-I","scripts/atualiza_tudo.py","--so=clientes"],capture_output=True,text=True))
print(subprocess.run([sys.executable,"-I","scripts/atualiza_tudo.py","--so=clientes"],capture_output=True,text=True).stdout)
print(json.load(open("site/data/status.json"))["bases"].get("clientes"))
subprocess.run("cp site/data/clientes.json out/ || true",shell=True)

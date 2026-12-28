"""Teste: varre a base aberta "Consulta à Situação de Documentos" da Anvisa e guarda só as linhas de toxicologia de biológicos."""
import collections, concurrent.futures as cf, json, re, time, urllib.request
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
U = "https://dados.anvisa.gov.br/dados/CONSULTAS/DOCUMENTOS/TA_CONSULTA_SITUACAO_DOCUMENTO_TECNICO.CSV"
PROC = {p["processo"].encode() for p in json.load(open("dados/anvisa_toxicologia_bio.json"))["peticoes"]}
COD = re.compile(rb';"(?:5064|508[1-9]|5090|5138|5141)";')
def abre(q):
    for i in range(8):
        try: return urllib.request.urlopen(q, timeout=90)
        except Exception as e: print("tentativa", i + 1, e, flush=True); time.sleep(20)
    raise SystemExit("fonte não respondeu")
tam = int(abre(urllib.request.Request(U, headers=UA, method="HEAD")).headers["Content-Length"])
N = 48; passo = tam // N + 1
def bloco(k):
    a, b = k * passo, min(tam, (k + 1) * passo) - 1
    # lê até o fim da linha que começa neste bloco; a primeira linha incompleta é do bloco anterior
    fim = min(tam - 1, b + 20000)
    for tent in range(6):
        try:
            r = abre(urllib.request.Request(U, headers=UA | {"Range": f"bytes={a}-{fim}"})); d = r.read()
            if len(d) == fim - a + 1: break
        except Exception as e: print("bloco", k, e, flush=True)
        time.sleep(10)
    else: raise SystemExit(f"bloco {k} incompleto")
    ini = 0 if a == 0 else d.index(b"\n") + 1
    corte = b - a + 1
    f = d.find(b"\n", corte - 1) if b < tam - 1 else len(d)
    d = d[ini:f if f >= 0 else len(d)]
    achou, areas, n = [], collections.Counter(), 0
    for l in d.split(b"\n"):
        n += 1
        if l[1:18] in PROC or b';"08058357' in l or COD.search(l): achou.append(l.decode("latin-1").rstrip("\r"))
    return n, achou
t = time.time(); tot, L = 0, []
with cf.ThreadPoolExecutor(4) as ex:
    for i, (n, a) in enumerate(ex.map(bloco, range(N))):
        tot += n; L += a
        if i % 8 == 7: print(i + 1, "blocos", tot, "linhas", len(L), "achadas", round(time.time() - t), "s", flush=True)
open("registros.xlsx", "w", encoding="utf-8").write("\n".join(L))   # o fluxo de teste guarda este nome de arquivo no ramo
print("linhas", tot, "guardadas", len(L), "em", round(time.time() - t), "s")

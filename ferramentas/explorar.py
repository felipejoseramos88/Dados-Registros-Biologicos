"""Teste: cabeçalho e amostra da base aberta "Consulta à Situação de Documentos" da Anvisa."""
import json, time, urllib.request
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
U = "https://dados.anvisa.gov.br/dados/CONSULTAS/DOCUMENTOS/TA_CONSULTA_SITUACAO_DOCUMENTO_TECNICO.CSV"
def abre(q):
    for i in range(6):
        try: return urllib.request.urlopen(q, timeout=60)
        except Exception as e: print("tentativa", i + 1, e, flush=True); time.sleep(20)
    raise SystemExit("fonte não respondeu")
r = abre(urllib.request.Request(U, headers=UA, method="HEAD"))
print("HEAD", r.status, {k: v for k, v in r.headers.items() if k.lower() in ("content-length", "last-modified", "accept-ranges", "content-type", "etag")})
def faixa(a, b):
    q = abre(urllib.request.Request(U, headers=UA | {"Range": f"bytes={a}-{b}"})); return q.status, q.read()
st, b = faixa(0, 6000); print("faixa", st, len(b)); print(b.decode("latin-1")[:5000])
t = time.time(); st, b = faixa(3_000_000_000, 3_000_000_000 + 40_000_000); dt = time.time() - t
print("velocidade", round(len(b) / dt / 1e6, 1), "MB/s em", round(dt, 1), "s"); print(b.decode("latin-1").split("\n")[1][:1500])

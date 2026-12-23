"""Atualiza a fila consolidada (dados/ibama_fila_processos.json) com a leitura mais recente do painel do Ibama.

Entrada: dados/ibama_painel.json (gravado por ferramentas/painel_ibama_de_texto.py a cada leitura do painel público
Bioinsumos do Ibama, filas Biológicos e Fitorg) e a leitura anterior guardada em dados/ibama_painel/.

Regras, ligando sempre pelo número do processo no Ibama (nunca pelo nome):
1. Pedido já na fila consolidada e ainda aberto no Ibama: atualiza situação e posição.
2. Pedido que passou a "Concluído": vai para a etapa "mapa" (Ibama concluído, aguardando registro no MAPA).
3. Pedido que passou a "Indeferido" ou "Cancelado": sai dos pendentes e entra na contagem de "encerrado".
4. Pedido que aparece pela primeira vez no painel: entra na etapa conforme a situação (aberto → "ibama",
   concluído → "mapa", indeferido/cancelado → "encerrado"). "Primeira vez" é conferido contra a leitura anterior
   guardada; sem leitura anterior, só pedidos abertos são tratados como novos.
5. Pedido da fila consolidada que sumiu do painel: fica como estava e é listado em mudancas.sumiram para conferência.
6. Nomes parecidos com pedidos das listas ou filas do MAPA não são unidos aqui: aparecem em mudancas.possiveisPares
   e a ligação fica com o de-para diário (depara_registros.py), que liga pelo processo, nome e empresa.

A etapa "registrado" não muda aqui: quem tira da fila o que já foi registrado é o de-para diário, na plataforma.
Contagens que vêm direto do painel (concluídos, encerrados, situação da fila Fitorg) são recalculadas a cada leitura.
"""
import json, os, re, sys, glob, unicodedata, collections

D = sys.argv[1] if len(sys.argv) > 1 else "dados/"
ABERTA = {"Aguardando análise técnica", "Para análise da Coordenação", "Em exigência", "Em análise"}
FECHADA = {"Indeferido", "Cancelado"}


def iso(br): d, m, y = br.split("/"); return f"{y}-{m}-{d}"
def n(s): return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())


painel = json.load(open(D + "ibama_painel.json", encoding="utf-8"))
fila = json.load(open(D + "ibama_fila_processos.json", encoding="utf-8"))
lido = painel["lidoEm"]
if iso(lido) < iso(fila["lidoEm"]):
    sys.exit(f"leitura do painel ({lido}) mais antiga que a fila consolidada ({fila['lidoEm']}); nada feito")
if lido == fila["lidoEm"] and fila.get("painel", {}).get("lidoEm") == lido:
    print(f"leitura do painel de {lido} já aplicada à fila consolidada"); sys.exit(0)

# leitura anterior guardada (a mais recente antes desta)
hist = sorted(p for p in glob.glob(D + "ibama_painel/*.json") if os.path.basename(p)[:10] < painel["lidoIso"])
ant = json.load(open(hist[-1], encoding="utf-8")) if hist else None
vistos_antes = {r[4] for f in (ant or {}).get("filas", {}).values() for r in f["linhas"]}

cur = {}
for f in painel["filas"].values():  # contagens sempre a partir das linhas lidas
    f["contagens"] = dict(collections.Counter(r[3] for r in f["linhas"])); f["total"] = len(f["linhas"])
for nome, f in painel["filas"].items():
    for pos, prod, emp, sit, proc in f["linhas"]:
        cur[proc] = {"fila": nome, "posicao": pos, "produto": prod, "empresa": emp, "situacao": sit}

C = fila["colunas"]; I = {c: i for i, c in enumerate(C)}
mud = {"comparadoCom": (ant or {}).get("lidoEm") or fila["lidoEm"], "entraram": [], "mudaramSituacao": [],
       "concluidos": [], "encerrados": [], "sumiram": [], "possiveisPares": []}
pend, na_fila = [], set()
for r0 in fila["pendentes"]:
    r = list(r0); proc = r[I["processoIbama"]]
    if proc: na_fila.add(proc)
    p = cur.get(proc) if proc else None
    if r[0] not in ("ibama", "mapa") or not proc:
        pend.append(r); continue
    if p is None:
        mud["sumiram"].append([r[1], r[2], r[3], r[5], proc]); pend.append(r); continue
    antes = (r[I["situacaoIbama"]], r[I["posicao"]])
    if p["situacao"] in FECHADA:
        mud["encerrados"].append([r[1], r[2], p["fila"], antes[0], p["situacao"], proc]); continue
    if p["situacao"] == "Concluído":
        if r[0] == "ibama": mud["concluidos"].append([r[1], r[2], p["fila"], antes[0], proc])
        r[0], r[I["situacaoIbama"]], r[I["posicao"]] = "mapa", "Concluído", None
    else:
        if r[0] == "mapa": mud["mudaramSituacao"].append([r[1], r[2], p["fila"], antes[0], p["situacao"], proc])
        elif antes[0] != p["situacao"]: mud["mudaramSituacao"].append([r[1], r[2], p["fila"], antes[0], p["situacao"], proc])
        r[0], r[I["situacaoIbama"]], r[I["posicao"]] = "ibama", p["situacao"], p["posicao"]
    pend.append(r)

nomes_mapa = collections.defaultdict(list)
for r in pend:
    if r[0] in ("lista", "fmapa"): nomes_mapa[n(r[1])].append(r)
novos_encerrados = 0
for proc, p in cur.items():
    if proc in na_fila: continue
    novo = (proc not in vistos_antes) if ant else (p["situacao"] in ABERTA)
    if not novo: continue
    mud["entraram"].append([p["produto"], p["empresa"], p["fila"], p["situacao"], proc])
    if p["situacao"] in FECHADA: novos_encerrados += 1; continue
    etapa = "ibama" if p["situacao"] in ABERTA else "mapa"
    r = [""] * len(C)
    r[0], r[1], r[2], r[3] = etapa, p["produto"], p["empresa"], p["fila"]
    r[I["posicao"]] = p["posicao"] if etapa == "ibama" else None
    r[I["situacaoIbama"]], r[I["processoIbama"]], r[I["ano"]] = p["situacao"], proc, int(proc[-7:-3])
    r[I["posicaoMapa"]] = None
    pend.append(r)
    for m in nomes_mapa.get(n(p["produto"]), []):
        mud["possiveisPares"].append([p["produto"], p["empresa"], proc, m[0], m[1], m[2], m[I["processoMapa"]]])

ordem = {e[0]: i for i, e in enumerate(fila["etapas"])}
pend.sort(key=lambda r: (ordem.get(r[0], 99), {"Biológicos": 0, "Fitorg": 1}.get(r[3], 2),
                         r[I["posicao"]] if r[I["posicao"]] is not None else 10**6, n(r[1])))
cnt = collections.Counter(r[0] for r in pend)
encerrado = sum(f["contagens"].get(s, 0) for f in painel["filas"].values() for s in FECHADA)
etapas = []
for e, rot, v in fila["etapas"]:
    if e == "registrado": etapas.append([e, rot, v])
    elif e == "encerrado": etapas.append([e, rot, encerrado])
    else: etapas.append([e, rot, cnt.get(e, 0)])

concl = {nome: f["contagens"].get("Concluído", 0) for nome, f in painel["filas"].items()}
mapa_fila = collections.Counter(r[3] for r in pend if r[0] == "mapa" and r[3])
porFila = {}
for nome, f in painel["filas"].items():
    c = collections.Counter(r[0] for r in pend if r[3] == nome)
    porFila[nome] = [["ibama", c.get("ibama", 0)], ["mapa", c.get("mapa", 0)], ["lista", 0], ["fmapa", 0],
                     ["registrado", concl[nome] - mapa_fila.get(nome, 0)],
                     ["encerrado", sum(f["contagens"].get(s, 0) for s in FECHADA)]]
fit = painel["filas"].get("Fitorg", {})
reg_total = next(v for e, _, v in etapas if e == "registrado")
mudou = any(mud[k] for k in ("entraram", "mudaramSituacao", "concluidos", "encerrados", "sumiram"))

fila["lidoEm"] = lido
fila["fontes"] = [painel["fonte"]] + [f for f in fila["fontes"] if not f.startswith("Ibama · Painel Bioinsumos")]
fila["pendentes"], fila["etapas"] = pend, etapas
fila["painel"] = {
    "lidoEm": lido,
    "filas": {k: {"total": f["total"], "contagens": f["contagens"]} for k, f in painel["filas"].items()},
    "ibamaConcluidos": sum(concl.values()),
    "ibamaConcluidosRegistrados": sum(concl.values()) - sum(mapa_fila.values()),
    "porFila": porFila,
    "filaFitorg": sorted(([s, v] for s, v in fit.get("contagens", {}).items()), key=lambda x: -x[1]),
    "filaFitorgTotal": fit.get("total", 0),
    "aguardandoMapaEmLista": sum(1 for r in pend if r[0] == "mapa" and r[I["listas"]]),
    "total": len(pend) + reg_total + encerrado,
}
fila["mudancas"] = mud | {"semMudanca": not mudou}
leit = [x for x in fila.get("leituras", []) if x["lidoEm"] != lido]
leit.append({"lidoEm": lido, "comparadoCom": mud["comparadoCom"], "entraram": len(mud["entraram"]),
             "mudaramSituacao": len(mud["mudaramSituacao"]), "concluidos": len(mud["concluidos"]),
             "encerrados": len(mud["encerrados"]), "sumiram": len(mud["sumiram"])})
fila["leituras"] = leit[-60:]
fila["nota"] = ("Fila de bioinsumos do Ibama lida no painel público (Power BI, filas Biológicos e Fitorg) e ligada às listas "
                "de distribuição e filas do MAPA. Cada nova leitura do painel é gravada em dados/ibama_painel/ e aplicada "
                "aqui por montar_fila_ibama.py, sempre pelo número do processo no Ibama.")
json.dump(fila, open(D + "ibama_fila_processos.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"fila lida em {lido} (comparada com {mud['comparadoCom']}): {len(pend)} pendentes ·",
      ", ".join(f"{e} {v}" for e, _, v in etapas), "·",
      "sem mudança" if not mudou else {k: len(v) for k, v in mud.items() if isinstance(v, list) and v})

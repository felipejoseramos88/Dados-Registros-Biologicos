"""Monta a fila consolidada Ibama × MAPA (dados/ibama_fila_processos.json): um pedido por linha, sem repetição.

Entradas: dados/ibama_painel.json (gravado por ferramentas/painel_ibama_de_texto.py a cada leitura do painel público
Bioinsumos do Ibama, filas Biológicos e Fitorg), a leitura anterior guardada em dados/ibama_painel/, a fila consolidada
atual e os vínculos conferidos à mão (dados/depara_manual.json).

A. Leitura nova do painel, ligando sempre pelo número do processo no Ibama:
1. Pedido já na fila consolidada e ainda aberto no Ibama: atualiza situação e posição.
2. Pedido que passou a "Concluído": vai para a etapa "mapa" (Ibama concluído, aguardando registro no MAPA).
3. Pedido que passou a "Indeferido" ou "Cancelado": sai dos pendentes e entra em "encerrados".
4. Pedido que aparece pela primeira vez no painel: entra na etapa conforme a situação (aberto → "ibama",
   concluído → "mapa", indeferido/cancelado → "encerrados"). "Primeira vez" é conferido contra a leitura anterior
   guardada; sem leitura anterior, só pedidos abertos são tratados como novos.
5. Pedido da fila consolidada que sumiu do painel: fica como estava e é listado para conferência em mudancas.sumiram,
   na leitura em que some, e em mudancas.ausentes, enquanto não voltar.

B. Consolidação, refeita em toda execução (o resultado não muda se nada mudou nas entradas):
6. Nome do produto: o do painel do Ibama, pelo processo. Nas linhas que vêm só das listas do MAPA, a marca publicada
   para o mesmo processo (filas da CGAA ou Diário Oficial).
7. Ligação com processo do MAPA que a conferência mostrou ser de outro produto (desvinculos) é retirada.
8. O mesmo pedido em duas linhas, uma do Ibama e outra só do MAPA, vira uma linha: mesmo produto, mesma empresa, mesmo
   ano de protocolo e um único candidato de cada lado, ou vínculo manual. As uniões ficam listadas em "unioes"; nomes
   só parecidos continuam separados e vão para mudancas.possiveisPares.
9. "registrados": pedidos que a consolidação de 09/12/2026 já contava como registrados, um a um. O número, a data e a
   fonte de cada registro são conferidos todo dia pelo de-para (depara_registros.py).
10. "encerrados": indeferidos e cancelados do painel do Ibama, um a um.
11. painel.semMudancaDesde: data da leitura mais antiga a partir da qual nenhuma leitura trouxe mudança.
"""
import json, os, re, sys, glob, collections, difflib
from identidade import AGENTE, Empresas, ano_processo, n, processos, toks

D = sys.argv[1] if len(sys.argv) > 1 else "dados/"
ABERTA = {"Aguardando análise técnica", "Para análise da Coordenação", "Em exigência", "Em análise"}
FECHADA = {"Indeferido", "Cancelado"}
LISTAS = {"de 2026": {"agosto": "Ago/2026", "abril": "Abr/2026"}, "de 2025": {"novembro": "Nov/2025"}}


def iso(br): d, m, y = br.split("/"); return f"{y}-{m}-{d}"
def ler(nome, padrao=None):
    return json.load(open(D + nome, encoding="utf-8")) if os.path.exists(D + nome) else padrao


painel, fila = ler("ibama_painel.json"), ler("ibama_fila_processos.json")
manual = ler("depara_manual.json", {})
emp = Empresas(D)
antes = json.dumps(fila, ensure_ascii=False, sort_keys=True)
lido = painel["lidoEm"]
if iso(lido) < iso(fila["lidoEm"]):
    sys.exit(f"leitura do painel ({lido}) mais antiga que a fila consolidada ({fila['lidoEm']}); nada feito")
nova = not (lido == fila["lidoEm"] and fila.get("painel", {}).get("lidoEm") == lido)

C = fila["colunas"]; I = {c: i for i, c in enumerate(C)}
cur = {}
for f in painel["filas"].values():  # contagens sempre a partir das linhas lidas
    f["contagens"] = dict(collections.Counter(r[3] for r in f["linhas"])); f["total"] = len(f["linhas"])
for nome, f in painel["filas"].items():
    for pos, prod, empresa, sit, proc in f["linhas"]:
        cur[proc] = {"fila": nome, "posicao": pos, "produto": prod, "empresa": empresa, "situacao": sit}

# ------------------------------------------------------------------ registrados da consolidação de 09/12/2026 (uma vez)
CR = ["produto", "empresa", "filaIbama", "processoIbama", "ano", "processoMapa", "listas"]
if "registrados" not in fila:
    com_ibama = {r[I["processoIbama"]] for r in fila["pendentes"]}
    fila["registrados"] = [[p["produto"], p["empresa"], p["fila"], proc, ano_processo(proc), "", ""]
                           for proc, p in cur.items() if p["situacao"] == "Concluído" and proc not in com_ibama]
    fila["registrados"] += [[x["produto"], x["empresa"], "", "", ano_processo(x["processoMapa"]), x["processoMapa"], x.get("listas", "")]
                            for x in manual.get("registradosMapa", [])]
fila["colunasRegistrados"] = CR

# ------------------------------------------------------------------ A. leitura nova
if nova:
    hist = sorted(p for p in glob.glob(D + "ibama_painel/*.json") if os.path.basename(p)[:10] < painel["lidoIso"])
    ant = json.load(open(hist[-1], encoding="utf-8")) if hist else None
    vistos_antes = {r[4] for f in (ant or {}).get("filas", {}).values() for r in f["linhas"]}
    ja_registrados = {r[3] for r in fila["registrados"] if r[3]}
    mud = {"comparadoCom": (ant or {}).get("lidoEm") or fila["lidoEm"], "entraram": [], "mudaramSituacao": [],
           "concluidos": [], "encerrados": [], "sumiram": [], "ausentes": []}
    pend, na_fila = [], set()
    for r0 in fila["pendentes"]:
        r = list(r0); proc = r[I["processoIbama"]]
        if proc: na_fila.add(proc)
        p = cur.get(proc) if proc else None
        if r[0] not in ("ibama", "mapa") or not proc:
            pend.append(r); continue
        if p is None:   # "sumiram" = desde a leitura anterior; "ausentes" = todos os que não estão nesta leitura
            linha = [r[1], r[2], r[3], r[5], proc]
            mud["ausentes"].append(linha)
            if ant is None or proc in vistos_antes: mud["sumiram"].append(linha)
            pend.append(r); continue
        antes_sit = r[I["situacaoIbama"]]
        if p["situacao"] in FECHADA:
            mud["encerrados"].append([r[1], r[2], p["fila"], antes_sit, p["situacao"], proc]); continue
        if p["situacao"] == "Concluído":
            if r[0] == "ibama": mud["concluidos"].append([r[1], r[2], p["fila"], antes_sit, proc])
            r[0], r[I["situacaoIbama"]], r[I["posicao"]] = "mapa", "Concluído", None
        else:
            if r[0] == "mapa" or antes_sit != p["situacao"]:
                mud["mudaramSituacao"].append([r[1], r[2], p["fila"], antes_sit, p["situacao"], proc])
            r[0], r[I["situacaoIbama"]], r[I["posicao"]] = "ibama", p["situacao"], p["posicao"]
        pend.append(r)
    for proc, p in cur.items():
        if proc in na_fila or proc in ja_registrados: continue
        novo = (proc not in vistos_antes) if ant else (p["situacao"] in ABERTA)
        if not novo: continue
        mud["entraram"].append([p["produto"], p["empresa"], p["fila"], p["situacao"], proc])
        if p["situacao"] in FECHADA: continue
        etapa = "ibama" if p["situacao"] in ABERTA else "mapa"
        r = [""] * len(C)
        r[0], r[1], r[2], r[3] = etapa, p["produto"], p["empresa"], p["fila"]
        r[I["posicao"]] = p["posicao"] if etapa == "ibama" else None
        r[I["situacaoIbama"]], r[I["processoIbama"]], r[I["ano"]] = p["situacao"], proc, ano_processo(proc)
        r[I["posicaoMapa"]] = None
        pend.append(r)
    fila["pendentes"], fila["lidoEm"] = pend, lido
    fila["fontes"] = [painel["fonte"]] + [f for f in fila["fontes"] if not f.startswith("Ibama · Painel Bioinsumos")]
    fila["mudancas"] = mud | {"semMudanca": not any(mud[k] for k in ("entraram", "mudaramSituacao", "concluidos", "encerrados", "sumiram"))}
    leit = [x for x in fila.get("leituras", []) if x["lidoEm"] != lido]
    leit.append({"lidoEm": lido, "comparadoCom": mud["comparadoCom"], **{k: len(mud[k]) for k in ("entraram", "mudaramSituacao", "concluidos", "encerrados", "sumiram")}})
    fila["leituras"] = leit[-60:]

# ------------------------------------------------------------------ B. consolidação
pend = [list(r) for r in fila["pendentes"]]
P_IB, P_MA = I["processoIbama"], I["processoMapa"]

# 6. nomes: painel do Ibama pelo processo; nas linhas só do MAPA vindas de lista, a marca oficial do mesmo processo
marca_mapa = {}   # processo -> (marca, empresa)
texto_lista = {it["processo"]: it["descricao"] for l in ler("mapa_distribuicao.json", {}).get("listas", []) for it in l["itens"]}
GENERICAS = set("ltda sa s a do da dos das de e em cia companhia brasileira brasil holding industria comercio importacao exportacao "
                "agricola agricolas agronegocios biotecnologia tecnologia tecnologias fertilizantes insumos microbiologicos".split())


def nome_na_lista(texto, empresa):
    """Nome do produto no texto da lista de distribuição ('EMPRESA PRODUTO Agente, cepa'): sem o começo e sem o fim."""
    tk = re.sub(r"\s+", " ", texto or "").strip().split(" ")
    te = emp.tokens(empresa) | GENERICAS
    while len(tk) > 1 and all(x in te for x in toks(tk[0])): tk.pop(0)
    nome = " ".join(tk); m = AGENTE.search(nome)
    return (nome[:m.start()] if m and m.start() > 2 else nome).strip(" ,-")


dou = ler("dou_registros_cgaa.json", {})
for x in ler("mapa_filas_cgaa.json", {}).get("itens", []):
    for p in processos((x.get("processosTexto") or "") + " " + (x.get("processo") or "")):
        if x.get("marca"): marca_mapa.setdefault(p, (x["marca"].strip(), x["empresa"]))
for c in dou.get("concedidos", []):
    if c["processo"] and c["marca"]: marca_mapa.setdefault(c["processo"], (c["marca"], c["titular"]))
for c in dou.get("pleitos", []):
    marca_mapa.setdefault(c["processo"], (c["produto"], ""))
for r in pend:
    p = cur.get(r[P_IB]) if r[P_IB] else None
    if p and p["produto"] != r[1]:
        velho, novo_ = toks(r[1]), toks(p["produto"])
        resto = velho[len(novo_):] if velho[:len(novo_)] == novo_ else []
        # a palavra que estava no nome do produto volta para a empresa ('4BAC SC GREEN' + 'PLACE' -> '4BAC SC' + 'GREEN PLACE')
        if resto and toks(p["empresa"]) == resto + toks(r[2]): r[2] = p["empresa"]
        r[1] = p["produto"]
    if r[0] == "lista":
        marca, empresa = marca_mapa.get(r[P_MA], ("", ""))
        marca = marca or nome_na_lista(texto_lista.get(r[P_MA]) or r[1], r[2])   # sem marca publicada, o nome escrito na lista
        if marca and n(marca) != n(r[1]): r[1] = marca
        if r[2] in ("", "—") and empresa: r[2] = re.sub(r"\s+(LTDA|S/?A|S\.A\.?)\b.*$", "", empresa, flags=re.I)

# 7. ligações retiradas por conferência manual
for v in manual.get("desvinculos", []):
    for r in pend:
        if v["chave"] in (r[P_IB], r[P_MA]) and r[P_MA] == v["processoMapa"]:
            for c in ("processoMapa", "listas", "agente", "filaMapa", "situacaoMapa", "obs"): r[I[c]] = ""
            r[I["posicaoMapa"]] = None

# 8. o mesmo pedido em duas linhas vira uma. Primeiro, o mesmo processo do MAPA repetido em linhas só do MAPA
vistos_mapa, unicos = {}, []
for r in pend:
    if not r[P_IB] and r[P_MA]:
        ja = vistos_mapa.get(r[P_MA])
        if ja:   # o mesmo pedido em duas filas da CGAA: fica uma linha, e a outra fila vai na observação
            outra = f"também na fila {r[I['filaMapa']]}: {r[I['situacaoMapa']]}" + (f", {r[I['posicaoMapa']]}º" if r[I["posicaoMapa"]] else "")
            if r[I["filaMapa"]] != ja[I["filaMapa"]] and outra not in ja[I["obs"]]: ja[I["obs"]] = " · ".join(x for x in (ja[I["obs"]], outra) if x)
            continue
        vistos_mapa[r[P_MA]] = r
    unicos.append(r)
pend = unicos
# depois, o par Ibama + só MAPA
liga_manual = {v["chave"]: v["processoMapa"] for v in manual.get("vinculos", []) if v.get("processoMapa")}
unioes = {(u[2], u[3]): u for u in fila.get("unioes", [])}
R = {c: i for i, c in enumerate(CR)}
lado_ibama = [("p", r) for r in pend if r[P_IB] and not r[P_MA]] + [("r", r) for r in fila["registrados"] if r[3] and not r[5]]
lado_mapa = [r for r in pend if not r[P_IB] and r[P_MA]]
por_proc = {r[P_MA]: r for r in lado_mapa}


def ficha(r, prod, empresa, ano, *outros_nomes):
    nomes = set().union(*(emp.marcas(x, empresa) for x in (prod, *outros_nomes)))
    return {"r": r, "ano": ano, "empresa": empresa, "nomes": {x for x in nomes if len(x) >= 4}}


def candidatos(x, alvos):
    return [y for y in alvos if y["ano"] == x["ano"] and x["nomes"] & y["nomes"] and emp.mesma(x["empresa"], y["empresa"])]


alvo_m = [ficha(r, r[1], r[2], ano_processo(r[P_MA]), *([nome_na_lista(texto_lista[r[P_MA]], r[2])] if r[P_MA] in texto_lista else [])) for r in lado_mapa]
alvo_i = [ficha(r, r[1], r[2], r[I["ano"]]) if t == "p" else ficha(r, r[0], r[1], r[4]) for t, r in lado_ibama]
absorvidos = set()
for (t, r), eu in zip(lado_ibama, alvo_i):
    chave = r[P_IB] if t == "p" else r[3]
    m, regra = por_proc.get(liga_manual.get(chave)), "manual"
    if m is None and chave not in liga_manual:
        cand = candidatos(eu, alvo_m)
        if len(cand) == 1 and len(candidatos(cand[0], alvo_i)) == 1:
            m, regra = cand[0]["r"], "nome, empresa e ano"
    if m is None or id(m) in absorvidos: continue
    absorvidos.add(id(m))
    if t == "p":
        for c in ("processoMapa", "listas", "filaMapa", "posicaoMapa", "situacaoMapa"): r[I[c]] = m[I[c]]
        if not r[I["agente"]]: r[I["agente"]] = m[I["agente"]]
    else:
        r[5], r[6] = m[P_MA], m[I["listas"]]
    unioes[(chave, m[P_MA])] = [*(r[1:3] if t == "p" else r[:2]), chave, m[P_MA], regra]
pend = [r for r in pend if id(r) not in absorvidos]
fila["unioes"] = [unioes[k] for k in sorted(unioes)]
fila["colunasUnioes"] = ["produto", "empresa", "processoIbama", "processoMapa", "regra"]
for r in fila["registrados"]:   # vínculo manual de quem já estava registrado
    if r[3] in liga_manual and not r[5]: r[5] = liga_manual[r[3]]

# nomes parecidos, mesma empresa e mesmo ano: continuam separados e ficam listados para conferência
def parecidos(a, b):
    return any(x != y and (x.startswith(y) or y.startswith(x) or difflib.SequenceMatcher(None, x, y).ratio() >= 0.8) for x in a for y in b if min(len(x), len(y)) >= 3)


restam_i = [ficha(r, r[1], r[2], r[I["ano"]]) | {"todos": emp.marcas(r[1], r[2])} for r in pend if r[P_IB] and not r[P_MA] and r[P_IB] not in liga_manual]
restam_m = [ficha(r, r[1], r[2], ano_processo(r[P_MA])) | {"todos": emp.marcas(r[1], r[2])} for r in pend if not r[P_IB]]
pares = [[a["r"][1], a["r"][2], a["r"][P_IB], b["r"][0], b["r"][1], b["r"][2], b["r"][P_MA]] for a in restam_i for b in restam_m
         if a["ano"] == b["ano"] and emp.mesma(a["empresa"], b["empresa"]) and parecidos(a["todos"], b["todos"])]
fila["mudancas"]["possiveisPares"] = pares

# 10. indeferidos e cancelados do painel do Ibama
fila["encerrados"] = [[p["produto"], p["empresa"], p["fila"], proc, ano_processo(proc), p["situacao"]]
                      for proc, p in cur.items() if p["situacao"] in FECHADA]
fila["colunasEncerrados"] = ["produto", "empresa", "filaIbama", "processoIbama", "ano", "situacaoIbama"]

# ------------------------------------------------------------------ contagens
ordem_etapa = {e[0]: i for i, e in enumerate(fila["etapas"])}
pend.sort(key=lambda r: (ordem_etapa.get(r[0], 99), {"Biológicos": 0, "Fitorg": 1}.get(r[3], 2),
                         r[I["posicao"]] if r[I["posicao"]] is not None else 10**6, n(r[1])))
cnt = collections.Counter(r[0] for r in pend)
fila["pendentes"] = pend
fila["etapas"] = [[e, rot, len(fila["registrados"]) if e == "registrado" else len(fila["encerrados"]) if e == "encerrado" else cnt.get(e, 0)]
                  for e, rot, _ in fila["etapas"]]
porFila = {}
for nome, f in painel["filas"].items():
    c = collections.Counter(r[0] for r in pend if r[3] == nome)
    porFila[nome] = [["ibama", c.get("ibama", 0)], ["mapa", c.get("mapa", 0)], ["lista", 0], ["fmapa", 0],
                     ["registrado", sum(1 for r in fila["registrados"] if r[2] == nome)],
                     ["encerrado", sum(1 for r in fila["encerrados"] if r[2] == nome)]]
concl = sum(f["contagens"].get("Concluído", 0) for f in painel["filas"].values())
fit = painel["filas"].get("Fitorg", {})

# 11. desde quando o painel do Ibama não muda
CAMPOS = ("entraram", "mudaramSituacao", "concluidos", "encerrados", "sumiram")
desde, leituras = lido, sorted(fila["leituras"], key=lambda x: iso(x["lidoEm"]))
for x in reversed(leituras):
    if x["lidoEm"] != desde or any(x.get(k) for k in CAMPOS): break
    desde = x["comparadoCom"]
fila["painel"] = {
    "lidoEm": lido,
    "filas": {k: {"total": f["total"], "contagens": f["contagens"]} for k, f in painel["filas"].items()},
    "ibamaConcluidos": concl,
    "ibamaConcluidosRegistrados": concl - sum(1 for r in pend if r[0] == "mapa" and r[3]),
    "porFila": porFila,
    "filaFitorg": sorted(([s, v] for s, v in fit.get("contagens", {}).items()), key=lambda x: -x[1]),
    "filaFitorgTotal": fit.get("total", 0),
    "aguardandoMapaEmLista": sum(1 for r in pend if r[0] == "mapa" and r[I["listas"]]),
    "total": len(pend) + len(fila["registrados"]) + len(fila["encerrados"]),
    "semMudancaDesde": desde,
}
fila["nota"] = ("Fila de bioinsumos do Ibama lida no painel público (Power BI, filas Biológicos e Fitorg) e ligada às listas "
                "de distribuição e filas do MAPA, um pedido por linha. Cada nova leitura do painel é gravada em dados/ibama_painel/ "
                "e aplicada aqui por montar_fila_ibama.py, sempre pelo número do processo no Ibama.")
if json.dumps(fila, ensure_ascii=False, sort_keys=True) != antes:
    json.dump(fila, open(D + "ibama_fila_processos.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
mud = fila["mudancas"]
print(f"fila lida em {lido}" + (f" (comparada com {mud['comparadoCom']})" if nova else " (leitura já aplicada)") + f": {len(pend)} pendentes ·",
      ", ".join(f"{e} {v}" for e, _, v in fila["etapas"]), f"· {len(fila['unioes'])} uniões · sem mudança desde {desde}")

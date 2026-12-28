"""Blocos da aba Registros que antes eram preenchidos à mão e agora saem das bases a cada execução:

- biocaz: um registro por produto da BioCAZ em processo de registro (pedido novo ou alteração), com a situação em cada
  órgão, mais o portfólio já registrado. Produto novo aparece sozinho quando entra na planilha do Ibama, nas filas do MAPA
  ou no Diário Oficial, e passa para o portfólio quando o registro é publicado;
- ibama_detalhe: resumo da planilha do Ibama (pedidos, situação, tipo de produto, meses);
- cruzamento e divergencias: situação no MAPA dos pedidos de cada etapa e casos em que as bases não concordam;
- pos_registro_mapa: filas de pós-registro do MAPA, com o titular conferido no Agrofit.

Só entra o que está escrito nas fontes. Usado por montar_painel_registros.py.
"""
import collections, datetime, re
from identidade import AGENTE, grupo, n, ordem, processos
from blocos_sipeagro_anvisa import ORGANICOS_ANVISA, processo_anvisa

BIOCAZ = re.compile(r"\bbio\s?caz\b", re.I)
FECHADA = {"Indeferido", "Cancelado"}
FIM = FECHADA | {"Concluído"}
FILA_IBAMA = {"Fitorg": "Ibama · fitossanitários para agricultura orgânica", "Biológicos": "Ibama · biológicos"}
FILA_MAPA = {"Orgânicos": "MAPA · fila de orgânicos", "Bioinsumos": "MAPA · fila de bioinsumos"}
# ordem em que os registros de parceiros já apareciam na plataforma; os novos entram depois, por número
ORDEM_PARCEIROS = ["07622", "02821", "08320", "14120", "37122", "42524"]
num = lambda r: re.sub(r"\D", "", str(r or "")).lstrip("0")
# Anvisa: códigos de assunto das petições de registro de biológicos (o 5064 é o de uso aprovado para agricultura orgânica) e das de
# alteração, e distância máxima, em dias, entre a entrada na Anvisa e o protocolo no Ibama ou no MAPA para ligar a petição ao produto
REGISTRO_ANVISA = {"5064", "5081", "5082", "5083", "5084", "5086", "5087", "5089", "5090", "5141"}
POS_ANVISA, JANELA_ANVISA = "5138", 7


def _planilha(p, bloco):
    return [dict(zip(p["colunas"], l)) for l in bloco["linhas"]]


def _agente(ing):
    """'Metarhizium anisopliae, isolado IBCB 425' -> 'Metarhizium anisopliae · IBCB 425'."""
    return re.sub(r"\s*,\s*isolado\s*", " · ", re.sub(r"\s+", " ", ing or "")).strip()


def _titular(t):
    t = re.sub(r"\s*[-–]\s*[^-–]*/\s*[A-Z]{2}.*$", "", t or "")
    t = re.sub(r"\s+(Innovations|Ci[eê]ncia|Biotecnologia|Biotec|Ind[uú]stria|Com[eé]rcio|Agro\w*|Ltda|S\.?\s?A|S/A)\b.*$", "", t, flags=re.I)
    return t.strip(" .,-")


def _dias(a, b):
    d = lambda s: datetime.date(int(s[6:10]), int(s[3:5]), int(s[:2]))
    return abs((d(a) - d(b)).days)


def _ligar_anvisa(produtos, fila_anv, emp):
    """Petição de registro da BioCAZ na Anvisa -> produto. A Anvisa informa a empresa, não o produto: a ligação exige a mesma empresa, a mesma
    categoria (orgânico ou não) e a entrada a até JANELA_ANVISA dias do protocolo no Ibama ou no MAPA, e só vale quando há uma única petição
    possível para o produto e um único produto possível para a petição. Devolve {produto: petição} e as petições da fila sem produto."""
    na_fila = {(p["processo"], p["expediente"]): p for p in fila_anv}
    pets = []
    for p in (emp or {}).get("biocaz", []):
        if not p["principal"] or p["codigo"] not in REGISTRO_ANVISA: continue
        k = processo_anvisa(p["processo"]); f = na_fila.get((k, p["expediente"]))
        pets.append({"processo": k, "organico": p["codigo"] == "5064", "entrada": p["entrada"][:10], "situacao": (f or p)["situacao"], "publicacao": p["publicacao"],
                     "posicao": f"≈{f['posicao']}º de {f['aguardam']}" if f and f.get("posicao") else "", "naFila": bool(f)})
    cand = {}
    for i, (_, nome, linhas) in enumerate(produtos):
        organico = any("orgânic" in l[2] for l in linhas)
        cand[i] = [j for j, p in enumerate(pets) if p["organico"] == organico and any(l[6] and _dias(l[6], p["entrada"]) <= JANELA_ANVISA for l in linhas)]
    ligadas = {produtos[i][1]: pets[c[0]] for i, c in cand.items() if len(c) == 1 and sum(c[0] in x for x in cand.values()) == 1}
    usadas = {p["processo"] for p in ligadas.values()}
    return ligadas, [p for p in pets if p["naFila"] and p["processo"] not in usadas]


# ------------------------------------------------------------------ BioCAZ
# colunas de processos: produto, agente, órgão · fila, situação, posição, processo, protocolo e, no pós-registro do MAPA, o nº do registro
def biocaz(planilha, fila, depara, filas_mapa, dou, concedidos, registros, agrofit, datas, conferidas=(), fila_anv=(), emp=None):
    C = {c: i for i, c in enumerate(fila["colunas"])}
    ib = {x["processo"]: x | {"fila": nome} for nome, f in planilha["filas"].items() for x in _planilha(planilha, f)}
    aguardam = {nome: f["contagens"].get("Aguardando análise técnica", 0) for nome, f in planilha["filas"].items()}
    itens = filas_mapa.get("itens", [])
    na_fila = collections.Counter(x["fila"] for x in itens if x["status"] == "Fila")
    por_proc = {}
    for x in itens:
        for p in processos((x.get("processosTexto") or "") + " " + (x.get("processo") or "")): por_proc.setdefault(p, x)
    pedidos = {p["processo"]: p for p in dou.get("pedidos", []) if p["processo"]}
    sit_dp = {x[0]: x for x in depara["itens"]}

    def linha_mapa(x, nome, agente, proc, protocolo):
        pos = f'{x["posicao"]}º de {na_fila[x["fila"]]}' if str(x.get("posicao") or "").isdigit() and x["status"] == "Fila" else ""
        rot = FILA_MAPA.get(x["fila"]) or "MAPA · " + x["fila"][0].lower() + x["fila"][1:]
        return [nome, agente, rot, x["status"], pos, proc, protocolo] + ([str(x["registro"])] if x["fila"].startswith("Pós-registro") and x.get("registro") else [])

    # 1. pedidos de registro em andamento: fila consolidada, menos os que já têm registro ou cancelamento publicado
    produtos = []
    for r in fila["pendentes"]:
        dp = sit_dp.get(r[C["processoIbama"]] or r[C["processoMapa"]] or n(r[1]) + "|" + n(r[2]))
        if not (BIOCAZ.search(r[2]) or BIOCAZ.search(r[1])) or (dp and (dp[5] or dp[16])): continue
        nome, pi = r[1].upper(), r[C["processoIbama"]]
        pm = r[C["processoMapa"]] or (dp[13] if dp else "")
        x, ped, item = ib.get(pi) if pi else None, pedidos.get(pm) if pm else None, por_proc.get(pm) if pm else None
        ag = _agente((ped or {}).get("ingrediente") or (item or {}).get("ingrediente") or (x or {}).get("ingrediente"))
        prot = (ped or {}).get("protocolo") or ""
        linhas = []
        if x:
            pos = f'{x["posicao"]}º de {aguardam[x["fila"]]}' if x["posicao"] else ""
            linhas.append([nome, ag, FILA_IBAMA[x["fila"]], x["situacao"], pos, pi, x["protocolo"]])
        if item: linhas.append(linha_mapa(item, nome, ag, pm, prot))
        elif ped: linhas.append([nome, ag, "MAPA · Diário Oficial", "Pedido publicado", "", pm, prot])
        elif pm: linhas.append([nome, ag, "MAPA", r[C["situacaoMapa"]] or "Processo aberto", "", pm, prot])
        produtos.append((max([ordem(l[6]) for l in linhas] or [""]), nome, linhas))
    # indeferido ou cancelado no Ibama com o processo ainda na fila do MAPA: segue na tela, com a situação dos dois órgãos
    for r in fila["encerrados"]:
        item = por_proc.get(r[6]) if r[6] and not r[8] else None
        if item and (BIOCAZ.search(r[1]) or BIOCAZ.search(r[0])):
            ped = pedidos.get(r[6])
            ag = _agente((ped or {}).get("ingrediente") or item.get("ingrediente") or r[10])
            prot = ib.get(r[3], {}).get("protocolo") or ""
            produtos.append((ordem(prot), r[0].upper(), [[r[0].upper(), ag, FILA_IBAMA.get(r[2], "Ibama"), r[5], "", r[3], prot],
                                                         linha_mapa(item, r[0].upper(), ag, r[6], (ped or {}).get("protocolo") or "")]))
    for p in depara.get("pedidosSemFila", []):
        if BIOCAZ.search(p[2]) or BIOCAZ.search(p[3]):
            produtos.append((ordem(p[1] or p[0]), p[3].upper(), [[p[3].upper(), _agente(p[4]), "MAPA · Diário Oficial", "Pedido publicado", "", p[6], p[1]]]))
    produtos.sort(key=lambda x: (x[0], x[1]), reverse=True)   # protocolo mais recente primeiro
    anv, anv_soltas = _ligar_anvisa(produtos, fila_anv, emp)
    for _, nome, linhas in produtos:
        if nome in anv:
            p, i = anv[nome], sum(l[2].startswith("Ibama") for l in linhas)
            linhas.insert(i, [nome, linhas[0][1], "Anvisa · " + (ORGANICOS_ANVISA[0].lower() + ORGANICOS_ANVISA[1:] if p["organico"] else "registro de biológicos"),
                              p["situacao"], p["posicao"], p["processo"], p["entrada"]])

    # 2. alterações em produto já registrado, ainda em análise
    alteracoes = []
    aguarda_pos = planilha["posRegistro"]["contagens"].get("Aguardando análise técnica", 0)
    for x in _planilha(planilha, planilha["posRegistro"]):
        if (BIOCAZ.search(x["empresa"]) or BIOCAZ.search(x["produto"])) and x["situacao"] not in FIM:
            alteracoes.append([x["produto"].upper(), _agente(x["ingrediente"]), "Ibama · pós-registro de biológicos", x["situacao"],
                               f'{x["posicao"]}º de {aguarda_pos}' if x["posicao"] else "", x["processo"], x["protocolo"]])
    for x in itens:
        if x["fila"].startswith("Pós-registro") and (BIOCAZ.search(x["empresa"]) or BIOCAZ.search(x["marca"])):
            alteracoes.append(linha_mapa(x, x["marca"].upper(), _agente(x.get("ingrediente")), x["processo"], ""))

    # 3. registros próprios e marcas BioCAZ sobre registro de parceiro
    proprios = {}
    for p in registros.get("produtos", []):
        if BIOCAZ.search(p["empresa"]): proprios[num(p["registro"])] = [p["marca"].upper(), p["registro"], p["aprovacao"]]
    for c in concedidos:
        if BIOCAZ.search(c["titular"]): proprios.setdefault(num(c["registro"]), [c["marca"].upper(), c["registro"], c["publicacao"]])
    A = {c: i for i, c in enumerate(agrofit["colunas"])}
    parceiros = {}
    for p in agrofit["produtos"]:
        reg, tit = str(p[A["registro"]]), p[A["titular"]] or ""
        marcas = [m.strip() for m in (p[A["marca"]] or "").split(";") if BIOCAZ.search(m)]
        if BIOCAZ.search(tit): proprios.setdefault(num(reg), [marcas[0].upper() if marcas else "", reg, ""])
        else:
            for m in marcas:
                curta = re.sub(r"^\s*bio\s?caz\s+", "", m, flags=re.I)
                parceiros[(num(reg), n(m))] = [(m if AGENTE.fullmatch(curta) else curta) + " · " + reg, _titular(tit)]
    ord_par = {num(r): i for i, r in enumerate(ORDEM_PARCEIROS)}
    lista_par = [v for k, v in sorted(parceiros.items(), key=lambda kv: (ord_par.get(kv[0][0], 99), int(kv[0][0])))]
    lista_pro = [[f"{m} · registro {r}", d] for m, r, d in sorted(proprios.values(), key=lambda x: (ordem(x[2]), x[0]))]

    # 4. notas, sempre a partir dos dados
    # processo no Ibama de cada registro, pelo vínculo do de-para (registrados na consolidação e pedidos da fila já registrados)
    R = {c: i for i, c in enumerate(depara.get("colunasRegistrados") or [])}
    do_registro = {num(x[R["registro"]]): x[R["processoIbama"]] for x in depara.get("registrados", []) if x[R["processoIbama"]]} if R else {}
    for x in depara["itens"]:
        if x[7] and x[0] in ib: do_registro.setdefault(num(x[7]), x[0])
    notas, atual = [], {}
    for _, nome, linhas in produtos:
        curto = n(re.sub(BIOCAZ, "", nome))
        par = next((p for p in lista_par if n(p[0].split(" · ")[0]) == curto), None)
        x = None
        if par:
            reg = par[0].split(" · ")[1]
            notas.append(f"{nome}, hoje vendido sobre o registro {reg} da {par[1]}, tem pedido de registro próprio da BioCAZ em andamento.")
            x = ib.get(do_registro.get(num(reg)))
            # registro vendido hoje: marca, situação e processo dele na planilha do Ibama, que o traz com a marca original
            if x: atual[nome] = [reg, par[1], x["produto"].upper(), x["situacao"], x["processo"]]
        if not any(l[2].startswith("Ibama") for l in linhas):   # os concluídos também ficam na planilha
            notas.append(f"{nome}: o pedido próprio não aparece na planilha do Ibama lida em {planilha['lidoEm']}, nem entre os concluídos." if par else
                         f"{nome} não aparece na planilha do Ibama lida em {planilha['lidoEm']}, nem entre os concluídos.")
        if x: notas.append(f"{nome}: o registro {reg}, vendido hoje, está na planilha do Ibama com a marca {x['produto'].upper()}, da {par[1]}: {x['situacao'].lower()}, processo {x['processo']}.")
        if not any(l[2].startswith("MAPA") for l in linhas):
            prot = next((l[6] for l in linhas if l[6] and l[2].startswith("Ibama")), "")
            antes = f" (lista de {datas['mapa']})" if datas.get("mapa") else ""
            notas.append(f"{nome} ainda não aparece nas filas do MAPA{antes} nem nos pedidos do Diário Oficial lidos até {datas['dou']}"
                         + (f"; o protocolo no Ibama é de {prot}." if prot else "."))
    if emp:
        for _, nome, linhas in produtos:
            if nome in anv: notas.append(f"{nome}: petição {anv[nome]['processo']} na Anvisa, com entrada em {anv[nome]['entrada']}, ligada pela empresa e pela data, "
                                         "porque a Anvisa não informa o produto.")
            else: notas.append(f"{nome}: nenhuma petição de registro da BioCAZ na Anvisa a até {JANELA_ANVISA} dias do protocolo de {next((l[6] for l in linhas if l[6]), '')}.")
        for p in anv_soltas: notas.append(f"Anvisa: petição de registro {p['processo']}, da BioCAZ, com entrada em {p['entrada']}, ainda sem produto identificado.")
        for p in emp.get("biocaz", []):
            if p["codigo"] == POS_ANVISA:
                notas.append(f"Anvisa: alteração de produto já registrado da BioCAZ, processo {processo_anvisa(p['processo'])}, com entrada em {p['entrada'][:10]}: "
                             f"{p['situacao'].lower()}. A base não informa o produto.")
    # pedido da BioCAZ encerrado não some da tela sem explicação
    for r in fila["encerrados"]:
        if BIOCAZ.search(r[1]) or BIOCAZ.search(r[0]):
            fim_ = f"cancelado no Diário Oficial em {r[8]}" if r[8] else f"{r[5].lower()} no Ibama" + (f" em {r[7]}" if r[7] else "")
            notas.append(f"{r[0].upper()}: pedido de registro {fim_} (processo {r[3]}).")
    for x in depara["itens"]:
        if x[16] and (BIOCAZ.search(x[1] or "") or any(BIOCAZ.search(r[2]) for r in fila["pendentes"] if x[0] in (r[C["processoIbama"]], r[C["processoMapa"]]))):
            nm = next((r[1] for r in fila["pendentes"] if x[0] in (r[C["processoIbama"]], r[C["processoMapa"]])), "")
            notas.append(f"{nm.upper()}: pedido de registro cancelado no Diário Oficial em {x[16]}.")
    # notas conferidas à mão (depara_manual.json, notasBiocaz), enquanto o produto não aparecer de novo com aquele processo
    vistos = {l[5] for l in alteracoes} | {l[5] for _, _, ls in produtos for l in ls}
    notas += [v["nota"] for v in conferidas if v.get("processo") not in vistos and not any(l[0] == v.get("produto") for l in alteracoes)]
    return {"lidoEm": planilha["lidoEm"], "processos": [l for _, _, linhas in produtos for l in linhas] + alteracoes,
            "proprios": lista_pro, "parceiros": lista_par, "registroAtual": atual, "notas": notas,
            **({"anvisa": {"arquivoDe": emp["arquivoDe"], "semProduto": [p["processo"] for p in anv_soltas]}} if emp else {}),
            "fontes": [f"{planilha['fonte']}, lida em {planilha['lidoEm']}", f"MAPA · filas conjuntas CGAA{', lista de ' + datas['mapa'] if datas.get('mapa') else ''}",
                       f"Diário Oficial da União, lido até {datas['dou']}", "MAPA · planilha de registros e Agrofit",
                       *([f"Anvisa · fila de avaliação toxicológica e Consulta à Situação de Documentos, arquivo de {emp['arquivoDe']}"] if emp else [])]}


# ------------------------------------------------------------------ resumo da planilha do Ibama
def ibama_detalhe(p):
    L = [x for f in p["filas"].values() for x in _planilha(p, f)]
    prot = sorted((x["protocolo"] for x in L if x["protocolo"]), key=ordem)
    fim = sum(x["situacao"] in FIM for x in L)
    tipos = collections.Counter(x["tipo"] if re.match(r"[A-Za-zÀ-ÿ]", x["tipo"] or "") else "Sem tipo na planilha" for x in L)
    sem = tipos.pop("Sem tipo na planilha", 0)
    mes = collections.Counter(int(x["protocolo"][3:5]) for x in L if x["protocolo"])
    por_sit = lambda b: sorted(([s, v] for s, v in b["contagens"].items()), key=lambda x: -x[1])
    return {"atualizadoEm": p["arquivoDe"][:10], "lidoEm": p["lidoEm"], "fonte": f"{p['fonte']}, lida em {p['lidoEm']}",
            "total": len(L), "periodo": f"{prot[0]} a {prot[-1]}", "finalizados": fim, "pctFinal": round(100 * fim / len(L)), "aguardando": len(L) - fim,
            "tipos": [list(x) for x in tipos.most_common()] + ([["Sem tipo na planilha", sem]] if sem else []),
            "demandaMes": [mes.get(m, 0) for m in range(1, 13)],
            "fila": por_sit(p["filas"]["Biológicos"]), "filaTotal": p["filas"]["Biológicos"]["total"], "posRegistro": por_sit(p["posRegistro"])}


# ------------------------------------------------------------------ etapa no Ibama x situação no MAPA
SITUACOES = ["Na fila", "Em análise", "Em exigência", "EPA emitido", "Cancelado pela empresa"]


def cruzamento(fila, depara, filas_mapa, datas):
    """Tabela etapa x situação no MAPA. As etapas em andamento são refeitas na página, depois do de-para."""
    C = {c: i for i, c in enumerate(fila["colunas"])}
    sit = {}
    for x in filas_mapa.get("itens", []):
        if x["fila"].startswith("Pós-registro"): continue
        for p in processos((x.get("processosTexto") or "") + " " + (x.get("processo") or "")):
            sit.setdefault(p, (x["fila"], {"Fila": "Na fila"}.get(x["status"], x["status"])))
    conta = lambda etapa, S: [etapa, len(S), *[sum(1 for s in S if s == k) for k in SITUACOES], sum(1 for s in S if s not in SITUACOES)]
    E = {c: i for i, c in enumerate(fila["colunasEncerrados"])}
    linhas = [conta(e, [r[C["situacaoMapa"]] for r in fila["pendentes"] if r[0] == e]) for e in ("ibama", "mapa", "lista", "fmapa")]
    linhas.append(conta("registrado", [sit.get(x[4], ("", ""))[1] for x in depara["registrados"]]))
    linhas.append(conta("encerrado", [sit.get(r[E["processoMapa"]], ("", ""))[1] for r in fila["encerrados"]]))
    div = []
    for r in fila["encerrados"]:
        f, s = sit.get(r[E["processoMapa"]], ("", ""))
        if s: div.append(["encerrado", r[0], r[1], r[E["situacaoIbama"]], f, s, f"encerrado no Ibama, mas segue na fila do MAPA ({s})"])
    for x in depara["registrados"]:
        f, s = sit.get(x[4], ("", ""))
        if s: div.append(["registrado", x[0], x[1], "Concluído", f, s, f"registrado e ainda listado na fila de {f} ({s})"])
    for r in fila["pendentes"]:
        m = re.search(r"marca já consta no Agrofit \([^)]*\)(?: · titular diferente)?", r[C["obs"]] or "")
        if m: div.append([r[0], r[1], r[2], r[C["situacaoIbama"]], r[C["filaMapa"]], r[C["situacaoMapa"]], m.group(0)])
    lista = f"planilha de {datas['mapa']}" if datas.get("mapa") else f"planilha lida em {filas_mapa.get('lidoEm')}"
    return ({"situacoes": SITUACOES, "linhas": linhas,
             "nota": f"Situação de cada pedido nas filas conjuntas CGAA/MAPA (bioinsumos e orgânicos, {lista}). Ligação pelo número do processo MAPA. "
                     "'—' = não localizado nas filas: já saiu da fila, ainda não entrou nela ou está em outra fila do MAPA."}, div)


# ------------------------------------------------------------------ filas de pós-registro do MAPA
def pos_registro_mapa(filas_mapa, agrofit):
    A = {c: i for i, c in enumerate(agrofit["colunas"])}
    por_reg = {num(p[A["registro"]]): p for p in agrofit["produtos"]}
    linhas, no_agrofit = [], 0
    for x in filas_mapa.get("itens", []):
        m = re.match(r"Pós-registro (Bioinsumos|Orgânicos)$", x["fila"])
        if not m: continue
        a = por_reg.get(num(x.get("registro")))
        no_agrofit += bool(a)
        tit = re.sub(r"\s*[-–]\s*[^-–]*/\s*[A-Z]{2}.*$", "", a[A["titular"]] or "") if a else x["empresa"]
        linhas.append([m.group(1), int(x["posicao"]) if str(x.get("posicao") or "").isdigit() else None, x["marca"], str(x.get("registro") or ""),
                       re.sub(r"\s+", " ", tit)[:60], {"Fila": "Na fila"}.get(x["status"], x["status"]), x["processo"],
                       (a[A["grupo"]] if a else "") or ""])
    linhas.sort(key=lambda l: (l[0], l[1] is None, l[1] or 0))
    return {"total": len(linhas), "noAgrofit": no_agrofit, "situacoes": [list(x) for x in collections.Counter(l[5] for l in linhas).most_common()], "linhas": linhas,
            "nota": "Pedidos de alteração de produtos já registrados nas filas de pós-registro do MAPA; número de registro e titular conferidos no Agrofit "
                    "quando a planilha traz o registro."}

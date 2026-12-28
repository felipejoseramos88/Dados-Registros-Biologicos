"""Monta a fila consolidada Ibama × MAPA (dados/ibama_fila_processos.json): um pedido por linha, sem repetição.

Entradas: dados/ibama_planilha.json (planilha pública de andamento de processos do Ibama, baixada todo dia por
coleta_ibama.py), dados/mapa_filas_cgaa.json e dados/mapa_distribuicao.json (filas conjuntas e listas de distribuição do
MAPA, coleta_mapa.py), os registros e cancelamentos já publicados (Diário Oficial e planilha de registros do MAPA), a
fila consolidada atual e os vínculos conferidos à mão (dados/depara_manual.json). Produto novo em qualquer uma dessas
fontes entra sozinho, sem lista feita à mão.

A. Ibama, ligando sempre pelo número do processo:
1. Pedido já na fila consolidada e ainda aberto no Ibama: atualiza situação e posição.
2. Pedido que passou a "Concluído": vai para a etapa "mapa" (Ibama concluído, aguardando registro no MAPA).
3. Pedido que passou a "Indeferido" ou "Cancelado": sai dos pendentes e entra em "encerrados".
4. Pedido que aparece pela primeira vez na planilha, ou que foi reaberto: entra na etapa conforme a situação.
5. Pedido aberto que saiu da planilha: com processo na fila do MAPA, continua como pedido só do MAPA; sem ele, vai para
   "encerrados" como "Saiu da planilha do Ibama". Se voltar à planilha, volta à fila. Fica listado em mudancas.sumiram,
   no dia em que sai, e em mudancas.ausentes, enquanto não voltar. O já concluído que sai da planilha continua concluído.

B. MAPA, pelo número do processo:
6. Fila, posição e situação de cada pedido vêm sempre do arquivo atual das filas conjuntas da CGAA. Pedido que sai do
   arquivo sem registro nem cancelamento publicado fica com a situação "Fora da lista do MAPA", para conferência.
7. Pedido novo nas filas de registro entra na etapa "fmapa", se ainda não foi registrado nem cancelado e se o mesmo
   produto da empresa não foi indeferido ou cancelado no Ibama.

C. Consolidação, refeita em toda execução (o resultado não muda se nada mudou nas entradas):
8. Nome do produto: o da planilha do Ibama, pelo processo. Nas linhas que vêm só das listas do MAPA, a marca publicada
   para o mesmo processo (filas da CGAA ou Diário Oficial).
9. Ligação com processo do MAPA que a conferência mostrou ser de outro produto (desvinculos) é retirada.
10. O mesmo pedido em duas linhas, uma do Ibama e outra só do MAPA, vira uma linha: vínculo manual ou mesmo produto e
   mesma empresa, com um único candidato de cada lado, no mesmo ano de protocolo ou, sem par no mesmo ano, no ano
   anterior ou seguinte (o protocolo no Ibama às vezes é feito meses depois do MAPA; vale só entre pedidos em andamento).
   As uniões ficam listadas em "unioes", com a regra; nomes só parecidos continuam separados e vão para mudancas.possiveisPares.
11. "registrados": pedidos que a consolidação de 09/12/2026 já contava como registrados, um a um. O número, a data e a
   fonte de cada registro são conferidos todo dia pelo de-para (depara_registros.py).
12. "encerrados": indeferidos e cancelados da planilha do Ibama, um a um, e os que saíram dela.
13. painel.semMudancaDesde: data da última mudança de situação escrita pelo próprio Ibama nas duas filas de registro.
"""
import json, os, re, sys, collections, difflib
from identidade import AGENTE, Empresas, ano_processo, grupo, n, processos, toks

D = sys.argv[1] if len(sys.argv) > 1 else "dados/"
ABERTA = {"Aguardando análise técnica", "Para análise da Coordenação", "Em exigência", "Em análise"}
FECHADA = {"Indeferido", "Cancelado"}
SUMIU = "Saiu da planilha do Ibama"
FORA_MAPA = "Fora da lista do MAPA"
MES = dict(zip("janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(),
               "Jan Fev Mar Abr Mai Jun Jul Ago Set Out Nov Dez".split()))


def iso(br): d, m, y = br.split("/"); return f"{y}-{m}-{d}"
def ler(nome, padrao=None):
    return json.load(open(D + nome, encoding="utf-8")) if os.path.exists(D + nome) else padrao


planilha, fila = ler("ibama_planilha.json"), ler("ibama_fila_processos.json")
manual = ler("depara_manual.json", {})
dou, lac, regs_mapa = ler("dou_registros_cgaa.json", {}), ler("dou_registros_lacuna.json", {}), ler("mapa_registros_concedidos_bio.json", {})
filas_mapa, dist_mapa = ler("mapa_filas_cgaa.json", {}), ler("mapa_distribuicao.json", {})
listas_mapa = dist_mapa.get("listas", [])
emp = Empresas(D)
antes = json.dumps(fila, ensure_ascii=False, sort_keys=True)
lido = planilha["lidoEm"]
if iso(lido) < iso(fila["lidoEm"]):
    sys.exit(f"planilha do Ibama ({lido}) mais antiga que a fila consolidada ({fila['lidoEm']}); nada feito")

C = fila["colunas"]; I = {c: i for i, c in enumerate(C)}
P_IB, P_MA = I["processoIbama"], I["processoMapa"]
CP = {c: i for i, c in enumerate(planilha["colunas"])}
cur = {l[CP["processo"]]: {"fila": nome, **{c: l[i] for c, i in CP.items()}} for nome, f in planilha["filas"].items() for l in f["linhas"]}
contagens = {nome: dict(collections.Counter(l[CP["situacao"]] for l in f["linhas"])) for nome, f in planilha["filas"].items()}
CR = ["produto", "empresa", "filaIbama", "processoIbama", "ano", "processoMapa", "listas"]
fila["colunasRegistrados"] = CR

# o nome curto que a fila já usa para a mesma empresa; empresa nova entra sem "LTDA", "S.A." e afins
rotulos = collections.Counter(r[2] for r in fila["pendentes"]) + collections.Counter(r[1] for r in fila["registrados"])


def rotulo(nome):
    curto = re.sub(r"[\s,.-]*(?<![A-Za-zÀ-ÿ])(LTDA|S\s?/\s?A|S\.\s?A|SA|EIRELI|EPP)\.?(?![A-Za-zÀ-ÿ]).*$", "", nome or "", flags=re.I).strip(" ,.-") or nome
    if curto in rotulos: return curto
    iguais = [e for e, _ in rotulos.most_common() if emp.mesma(e, nome)]
    return iguais[0] if iguais else curto


# ------------------------------------------------------------------ A. planilha do Ibama
# processos vistos na leitura anterior; na primeira vez, os do painel do Ibama usado até 28/12/2026
vistos = set(fila.get("ibamaVistos") or [l[4] for f in ler("ibama_painel.json", {"filas": {}})["filas"].values() for l in f["linhas"]])
m0 = fila.get("mudancas") or {}
mesmo_dia = m0.get("lidoEm") == lido   # mais de uma leitura no dia: as mudanças do dia se somam
CAMPOS = ("entraram", "mudaramSituacao", "concluidos", "encerrados", "sumiram")
mud = {"lidoEm": lido, "comparadoCom": m0.get("comparadoCom") if mesmo_dia else fila["lidoEm"],
       **{k: list(m0.get(k, [])) if mesmo_dia else [] for k in CAMPOS}, "ausentes": []}


def anotar(campo, linha):   # um processo aparece uma vez por lista; vale a última anotação do dia
    mud[campo] = [x for x in mud[campo] if x[-1] != linha[-1]] + [linha]


def linha_nova(**campos):
    r = [""] * len(C)
    r[I["posicao"]] = r[I["posicaoMapa"]] = None
    for c, v in campos.items(): r[I[c]] = v
    return r


pend, fora = [], {x[3]: x for x in fila.get("foraDaPlanilha", []) if x[3] not in cur}
mapa_de = {r[3]: r[6] for r in fila.get("encerrados", []) if len(r) > 6 and r[6]} | {u[2]: u[3] for u in fila.get("unioes", [])}   # processo no Ibama -> no MAPA
ja_registrados = {r[3] for r in fila["registrados"] if r[3]}
for r0 in fila["pendentes"]:
    r = list(r0); proc = r[P_IB]; p = cur.get(proc) if proc else None
    if not proc:
        pend.append(r); continue
    antes_sit = r[I["situacaoIbama"]]
    if p is None:
        if r[0] == "mapa":
            pend.append(r); continue
        if r[0] == "ibama": anotar("sumiram", [r[1], r[2], r[3], antes_sit, proc])
        mud["ausentes"].append([r[1], r[2], r[3], proc])
        r[0], r[I["situacaoIbama"]], r[I["posicao"]] = "fmapa", SUMIU, None
        pend.append(r)   # sem processo no MAPA depois da consolidação, sai para "encerrados"
        continue
    if p["situacao"] in FECHADA:
        if r[P_MA]: mapa_de[proc] = r[P_MA]
        anotar("encerrados", [r[1], r[2], p["fila"], antes_sit, p["situacao"], proc]); continue
    if p["situacao"] == "Concluído":
        if r[0] == "ibama": anotar("concluidos", [r[1], r[2], p["fila"], antes_sit, proc])
        r[0], r[I["situacaoIbama"]], r[I["posicao"]] = "mapa", "Concluído", None
    else:
        if r[0] != "ibama" or antes_sit != p["situacao"]:
            anotar("mudaramSituacao", [r[1], r[2], p["fila"], antes_sit, p["situacao"], proc])
        r[0], r[I["situacaoIbama"]], r[I["posicao"]] = "ibama", p["situacao"], p["posicao"]
    pend.append(r)
na_fila = {r[P_IB] for r in pend if r[P_IB]}
for proc, p in cur.items():
    if proc not in vistos: anotar("entraram", [p["produto"], rotulo(p["empresa"]), p["fila"], p["situacao"], proc])
    if proc in na_fila or proc in ja_registrados or p["situacao"] in FECHADA: continue
    aberto = p["situacao"] != "Concluído"
    pend.append(linha_nova(etapa="ibama" if aberto else "mapa", produto=p["produto"], empresa=rotulo(p["empresa"]), filaIbama=p["fila"],
                           posicao=p["posicao"] if aberto else None, situacaoIbama=p["situacao"], processoIbama=proc, ano=ano_processo(proc),
                           agente=grupo(p["ingrediente"])))
fila["ibamaVistos"], fila["lidoEm"] = sorted(cur), lido
fila["fontes"] = [f"{planilha['fonte']}, arquivo de {planilha['arquivoDe']}, lida em {lido}",
                  f"MAPA · filas conjuntas CGAA de bioinsumos, orgânicos e pós-registro, lidas em {filas_mapa.get('lidoEm', '')}",
                  f"MAPA · listas de distribuição de processos, lidas em {dist_mapa.get('lidoEm', '')}"]

# ------------------------------------------------------------------ B. filas e listas do MAPA, pelo número do processo
itens_mapa = collections.defaultdict(list)
for x in filas_mapa.get("itens", []):
    if x["fila"].startswith("Pós-registro"): continue
    for p in processos((x.get("processosTexto") or "") + " " + (x.get("processo") or "")): itens_mapa[p].append(x)
sit_mapa = lambda x: {"Fila": "Na fila"}.get(x["status"], x["status"])
pos_mapa = lambda x: int(x["posicao"]) if str(x.get("posicao") or "").isdigit() else None


def aplicar_mapa(r):
    """Fila, posição e situação do arquivo atual do MAPA. O mesmo processo em duas filas fica numa linha, com a outra na observação."""
    obs = [o for o in r[I["obs"]].split(" · ") if o and not o.startswith("também na fila ")]
    itens = itens_mapa.get(r[P_MA], [])
    if itens:
        x = itens[0]
        r[I["filaMapa"]], r[I["posicaoMapa"]], r[I["situacaoMapa"]] = x["fila"], pos_mapa(x), sit_mapa(x)
        obs += [f"também na fila {y['fila']}: {sit_mapa(y)}" + (f", {pos_mapa(y)}º" if pos_mapa(y) else "") for y in itens[1:] if y["fila"] != x["fila"]]
    elif r[I["filaMapa"]]:
        r[I["posicaoMapa"]], r[I["situacaoMapa"]] = None, FORA_MAPA
    r[I["obs"]] = " · ".join(obs)


for r in pend:
    if r[P_MA] and itens_mapa: aplicar_mapa(r)
feitos = ({c["processo"] for c in dou.get("concedidos", []) + lac.get("concedidos", [])} | {p["processo"] for p in regs_mapa.get("produtos", [])}
          | {p["processo"] for p in dou.get("pleitos", []) if p["tipo"] == "Cancelamento" and not p.get("semEfeito")})
conhecidos = {r[P_MA] for r in pend} | {r[5] for r in fila["registrados"]} | {u[3] for u in fila.get("unioes", [])} | feitos
fechados = [p | {"proc": proc} for proc, p in cur.items() if p["situacao"] in FECHADA]
liga_manual = {v["chave"]: v["processoMapa"] for v in manual.get("vinculos", []) if v.get("processoMapa")}
conhecidos |= {liga_manual[p["proc"]] for p in fechados if p["proc"] in liga_manual} | set(mapa_de.values())
novos_mapa = []
for proc, itens in itens_mapa.items():
    x = itens[0]
    if proc in conhecidos or x["status"] == "Cancelado pela empresa": continue
    nomes = {y for y in emp.marcas(x["marca"], x["empresa"]) if len(y) >= 3}
    fim = [p for p in fechados if nomes & emp.marcas(p["produto"], p["empresa"]) and emp.mesma(p["empresa"], x["empresa"]) and ano_processo(proc) <= ano_processo(p["proc"])]
    if fim:   # o mesmo pedido, já indeferido ou cancelado no Ibama
        mesmo_ano = [p for p in fim if ano_processo(p["proc"]) == ano_processo(proc)] or fim
        if len(mesmo_ano) == 1: mapa_de.setdefault(mesmo_ano[0]["proc"], proc)
        continue
    r = linha_nova(etapa="fmapa", produto=re.sub(r"\s+", " ", x["marca"]).strip(), empresa=rotulo(x["empresa"]), ano=ano_processo(proc),
                   processoMapa=proc, agente=grupo(x.get("ingrediente")))
    aplicar_mapa(r); pend.append(r); novos_mapa.append([r[1], r[2], x["fila"], sit_mapa(x), proc])
mud["entraramMapa"] = [x for x in (m0.get("entraramMapa", []) if mesmo_dia else []) if x[-1] not in {y[-1] for y in novos_mapa}] + novos_mapa
# lista de distribuição nova: o mês dela entra nos pedidos que já estão na fila
for l in listas_mapa:
    m = re.search(r"([a-zç]+) de (\d{4})", l["titulo"].lower())
    if not m or m.group(1) not in MES: continue
    rot, procs = f"{MES[m.group(1)]}/{m.group(2)}", {i["processo"] for i in l["itens"]}
    for r in pend:
        if r[P_MA] in procs and rot not in r[I["listas"]]: r[I["listas"]] = "; ".join(x for x in (r[I["listas"]], rot) if x)

# ------------------------------------------------------------------ C. consolidação
# 8. nomes: planilha do Ibama pelo processo; nas linhas só do MAPA vindas de lista, a marca oficial do mesmo processo
marca_mapa = {}   # processo -> (marca, empresa)
texto_lista = {it["processo"]: it["descricao"] for l in listas_mapa for it in l["itens"]}
GENERICAS = set("ltda sa s a do da dos das de e em cia companhia brasileira brasil holding industria comercio importacao exportacao "
                "agricola agricolas agronegocios biotecnologia tecnologia tecnologias fertilizantes insumos microbiologicos".split())


def nome_na_lista(texto, empresa):
    """Nome do produto no texto da lista de distribuição ('EMPRESA PRODUTO Agente, cepa'): sem o começo e sem o fim."""
    tk = re.sub(r"\s+", " ", texto or "").strip().split(" ")
    te = emp.tokens(empresa) | GENERICAS
    while len(tk) > 1 and all(x in te for x in toks(tk[0])): tk.pop(0)
    nome = " ".join(tk); m = AGENTE.search(nome)
    return (nome[:m.start()] if m and m.start() > 2 else nome).strip(" ,-")


for x in filas_mapa.get("itens", []):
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
    if r[0] in ("lista", "fmapa") and not r[P_IB]:
        marca, empresa = marca_mapa.get(r[P_MA], ("", ""))
        if not marca and r[0] == "lista": marca = nome_na_lista(texto_lista.get(r[P_MA]) or r[1], r[2])   # sem marca publicada, o nome escrito na lista
        if marca and n(marca) != n(r[1]): r[1] = marca
        if r[2] in ("", "—") and empresa: r[2] = re.sub(r"\s+(LTDA|S/?A|S\.A\.?)\b.*$", "", empresa, flags=re.I)

# 9. ligações retiradas por conferência manual
for v in manual.get("desvinculos", []):
    for r in pend:
        if v["chave"] in (r[P_IB], r[P_MA]) and r[P_MA] == v["processoMapa"]:
            for c in ("processoMapa", "listas", "agente", "filaMapa", "situacaoMapa", "obs"): r[I[c]] = ""
            r[I["posicaoMapa"]] = None

# 10. o mesmo pedido em duas linhas vira uma. Primeiro, o mesmo processo do MAPA repetido em linhas só do MAPA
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
unioes = {(u[2], u[3]): u for u in fila.get("unioes", [])}
R = {c: i for i, c in enumerate(CR)}
lado_ibama = [("p", r) for r in pend if r[P_IB] and not r[P_MA]] + [("r", r) for r in fila["registrados"] if r[3] and not r[5]]
lado_mapa = [r for r in pend if not r[P_IB] and r[P_MA]]
por_proc = {r[P_MA]: r for r in lado_mapa}


def ficha(r, prod, empresa, ano, *outros_nomes):
    nomes = set().union(*(emp.marcas(x, empresa) for x in (prod, *outros_nomes)))
    return {"r": r, "ano": ano, "empresa": empresa, "nomes": {x for x in nomes if len(x) >= 4}}


def candidatos(x, alvos, folga):
    return [y for y in alvos if y["ano"] and x["ano"] and abs(y["ano"] - x["ano"]) <= folga and id(y["r"]) not in absorvidos | ligados
            and x["nomes"] & y["nomes"] and emp.mesma(x["empresa"], y["empresa"])]


alvo_m = [ficha(r, r[1], r[2], ano_processo(r[P_MA]), *([nome_na_lista(texto_lista[r[P_MA]], r[2])] if r[P_MA] in texto_lista else [])) for r in lado_mapa]
alvo_i = [ficha(r, r[1], r[2], r[I["ano"]]) if t == "p" else ficha(r, r[0], r[1], r[4]) for t, r in lado_ibama]
absorvidos, ligados = set(), set()
# primeiro o vínculo manual, depois o mesmo ano e, para quem ficou sem par, o ano anterior ou o seguinte
for passo, folga, regra in (("manual", 0, "manual"), ("nome", 0, "nome, empresa e ano"), ("nome", 1, "nome e empresa, em anos seguidos")):
    for (t, r), eu in zip(lado_ibama, alvo_i):
        chave = r[P_IB] if t == "p" else r[3]
        if id(r) in ligados or (folga and t == "r"): continue
        m = por_proc.get(liga_manual.get(chave)) if passo == "manual" else None
        if passo == "nome" and chave not in liga_manual:
            cand = candidatos(eu, alvo_m, folga)
            if len(cand) == 1 and len(candidatos(cand[0], alvo_i, folga)) == 1: m = cand[0]["r"]
        if m is None or id(m) in absorvidos: continue
        absorvidos.add(id(m)); ligados.add(id(r))
        if t == "p":
            for c in ("processoMapa", "listas", "filaMapa", "posicaoMapa", "situacaoMapa"): r[I[c]] = m[I[c]]
            if not r[I["agente"]]: r[I["agente"]] = m[I["agente"]]
            r[I["obs"]] = " · ".join(dict.fromkeys(o for x in (r, m) for o in x[I["obs"]].split(" · ") if o))
        else:
            r[5], r[6] = m[P_MA], m[I["listas"]]
        unioes[(chave, m[P_MA])] = [*(r[1:3] if t == "p" else r[:2]), chave, m[P_MA], regra]
pend = [r for r in pend if id(r) not in absorvidos]
# pedido aberto que saiu da planilha do Ibama e não está no MAPA: deixa de contar em andamento, com a última situação conhecida
for r in [r for r in pend if r[I["situacaoIbama"]] == SUMIU and not r[P_MA]]:
    fora[r[P_IB]] = [r[1], r[2], r[3], r[P_IB], r[I["ano"]], SUMIU]
pend = [r for r in pend if not (r[I["situacaoIbama"]] == SUMIU and not r[P_MA])]
fila["foraDaPlanilha"] = [fora[k] for k in sorted(fora)]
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

# 12. indeferidos e cancelados da planilha do Ibama, e os que saíram dela
fila["colunasEncerrados"] = ["produto", "empresa", "filaIbama", "processoIbama", "ano", "situacaoIbama", "processoMapa", "decididoEm", "canceladoEm", "canceladoFonte", "ingrediente"]
canc_dou = {p["processo"]: p for p in dou.get("pleitos", []) if p["tipo"] == "Cancelamento" and not p.get("semEfeito")}
fila["encerrados"] = []
for x in [[p["produto"], rotulo(p["empresa"]), p["fila"], proc, ano_processo(proc), p["situacao"], mapa_de.get(proc, ""), p["atualizadoEm"]]
          for proc, p in cur.items() if p["situacao"] in FECHADA] + [f[:6] + [mapa_de.get(f[3], ""), ""] for f in fila["foraDaPlanilha"]]:
    c = canc_dou.get(x[6])
    fila["encerrados"].append(x + ([c["publicacao"], f'Diário Oficial · ato nº {c["ato"]}, item {c["item"]}'] if c else ["", ""]) + [(cur.get(x[3]) or {}).get("ingrediente", "")[:120]])

# ------------------------------------------------------------------ contagens
ordem_etapa = {e[0]: i for i, e in enumerate(fila["etapas"])}
pend.sort(key=lambda r: (ordem_etapa.get(r[0], 99), {"Biológicos": 0, "Fitorg": 1}.get(r[3], 2),
                         r[I["posicao"]] if r[I["posicao"]] is not None else 10**6, n(r[1])))
cnt = collections.Counter(r[0] for r in pend)
fila["pendentes"] = pend
ROTULO = {"lista": "Na lista de distribuição do MAPA, sem par na planilha do Ibama",
          "fmapa": "Somente nas filas do MAPA (bioinsumos e orgânicos), sem par no Ibama nem nas listas"}
fila["etapas"] = [[e, ROTULO.get(e, rot), len(fila["registrados"]) if e == "registrado" else len(fila["encerrados"]) if e == "encerrado" else cnt.get(e, 0)]
                  for e, rot, _ in fila["etapas"]]
porFila = {}
for nome in planilha["filas"]:
    c = collections.Counter(r[0] for r in pend if r[3] == nome)
    porFila[nome] = [["ibama", c.get("ibama", 0)], ["mapa", c.get("mapa", 0)], ["lista", 0], ["fmapa", c.get("fmapa", 0)],
                     ["registrado", sum(1 for r in fila["registrados"] if r[2] == nome)],
                     ["encerrado", sum(1 for r in fila["encerrados"] if r[2] == nome)]]
concl = sum(c.get("Concluído", 0) for c in contagens.values())
por_situacao = lambda c: sorted(([s, v] for s, v in c.items()), key=lambda x: -x[1])

# 13. mudanças do dia e desde quando a planilha do Ibama não muda
mud["semMudanca"] = not any(mud[k] for k in CAMPOS)
mud["possiveisPares"] = sorted(pares)
fila["mudancas"] = mud
fila["leituras"] = ([x for x in fila.get("leituras", []) if x["lidoEm"] != lido]
                    + [{"lidoEm": lido, "comparadoCom": mud["comparadoCom"], **{k: len(mud[k]) for k in CAMPOS}}])[-60:]
pos = planilha["posRegistro"]
fila["painel"] = {
    "lidoEm": lido,
    "arquivoDe": planilha["arquivoDe"],
    "filas": {k: {"total": sum(c.values()), "contagens": c} for k, c in contagens.items()},
    "ibamaConcluidos": concl,
    "ibamaConcluidosRegistrados": concl - sum(1 for r in pend if r[0] == "mapa" and r[3]),
    "porFila": porFila,
    "filaFitorg": por_situacao(contagens.get("Fitorg", {})),
    "filaFitorgTotal": sum(contagens.get("Fitorg", {}).values()),
    "posRegistro": por_situacao(pos["contagens"]),
    "posRegistroTotal": pos["total"],
    "aguardandoMapaEmLista": sum(1 for r in pend if r[0] == "mapa" and r[I["listas"]]),
    "total": len(pend) + len(fila["registrados"]) + len(fila["encerrados"]),
    "semMudancaDesde": planilha["ultimaMudanca"],
}
fila["painel"]["porFila"] = porFila
fila["nota"] = ("Fila de bioinsumos do Ibama lida todo dia na planilha pública de andamento de processos (abas Biológicos e Fitorg) e "
                "ligada às filas e listas de distribuição do MAPA, um pedido por linha, por montar_fila_ibama.py.")
fila.pop("metodo", None)
if json.dumps(fila, ensure_ascii=False, sort_keys=True) != antes:
    json.dump(fila, open(D + "ibama_fila_processos.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"planilha do Ibama de {planilha['arquivoDe']}, lida em {lido}: {len(pend)} pendentes ·", ", ".join(f"{e} {v}" for e, _, v in fila["etapas"]),
      f"· {len(fila['unioes'])} uniões · última mudança no Ibama em {planilha['ultimaMudanca']}")
print("mudanças do dia:", {k: len(v) for k, v in mud.items() if isinstance(v, list)})
for x in mud["entraram"] + mud["entraramMapa"]: print("  entrou:", " · ".join(str(y) for y in x))

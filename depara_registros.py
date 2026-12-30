"""De-para dos pedidos de registro de biológicos entre as bases públicas.

Liga cada pedido da fila consolidada (Ibama × listas do MAPA, dados/ibama_fila_processos.json) às bases
que o repositório atualiza todo dia: filas conjuntas da CGAA (mapa_filas_cgaa.json), Diário Oficial
(dou_registros_cgaa.json e dou_registros_lacuna.json) e planilha de registros concedidos do MAPA
(mapa_registros_concedidos_bio.json). Nada é estimado: um vínculo só existe quando uma regra abaixo é
satisfeita, e cada vínculo guarda a regra e a fonte.

Regras, nesta ordem:
  processo  · o número do processo no MAPA é idêntico nas duas bases;
  nome      · mesmo produto, mesma empresa e mesmo ano de protocolo, com um único candidato. O nome é comparado
              sem acento, espaço e pontuação, marca a marca, e sem o sufixo com o nome da empresa que o Ibama costuma
              acrescentar. Quando os dois nomes de empresa se resolvem no cadastro por raiz de CNPJ, a raiz tem de ser
              a mesma. Com dois ou mais candidatos, fica como "ambíguo" e não é ligado;
  manual    · vínculo conferido à mão e registrado em dados/depara_manual.json (com data e motivo);
  pós-registro · o Ibama repete o número do processo do pedido na aba de pós-registro, com a marca de hoje ("BTP 170-21" virou
              "Quorum"), e essa marca tem um único número de registro, do ano do protocolo em diante: na planilha do MAPA,
              no Diário Oficial ou no Agrofit, com a mesma empresa, ou em ato de pós-registro do MAPA. Estar na aba de
              pós-registro não basta, porque pedido ainda em análise também recebe alteração.

Um pedido aparece como registrado quando uma dessas regras o liga a um registro publicado no Diário Oficial, na
planilha do MAPA ou, pela regra do pós-registro, no Agrofit. A data da leitura do Ibama não entra na regra: um registro continua valendo quando sai leitura nova.
Mesmo produto e mesma empresa com outro ano de protocolo, ou com outro processo no MAPA, vai para "divergencias" e
não é aplicado.

Um pedido cancelado no Diário Oficial (ato de pós-registro que cancela o "pleito de registro") sai de andamento, mesmo
que ainda esteja aberto no Ibama. Item tornado sem efeito por ato posterior não vale.

Pedidos que a consolidação de 09/12/2026 já contava como registrados ("registrados") são conferidos um a um pelas
mesmas regras. Quando o nome da empresa muda entre as bases, ou o ano de protocolo é outro, a regra usada fica escrita
no próprio item (nome e ano; nome e empresa; Agrofit), porque a prova é menos direta.

Saída: dados/depara_registros.json. Roda no workflow de cruzamento, depois de montar_fila_ibama.py e antes de
montar_painel_registros.py.
"""
import json, os, re, sys
from identidade import Empresas, ano_processo, grupo, n, ordem, processos, tokset

D = sys.argv[1] if len(sys.argv) > 1 else "dados/"
def L(nome, padrao=None):
    return json.load(open(D + nome, encoding="utf-8")) if os.path.exists(D + nome) else padrao

fila = L("ibama_fila_processos.json")
if not fila:
    raise SystemExit("dados/ibama_fila_processos.json ausente")
emp = Empresas(D)
filas_mapa = (L("mapa_filas_cgaa.json") or {}).get("itens", [])
dou = L("dou_registros_cgaa.json") or {"concedidos": [], "pedidos": []}
lac = L("dou_registros_lacuna.json") or {}
planilha = L("mapa_registros_concedidos_bio.json") or {}
conferidos = L("depara_manual.json") or {}
manual = {v["chave"]: v for v in conferidos.get("vinculos", [])}
agro = L("agrofit_bio_produtos.json") or {"colunas": [], "produtos": []}
lido_ibama = fila["lidoEm"]
num = lambda r: re.sub(r"\D", "", str(r or "")).lstrip("0")
AG = {c: i for i, c in enumerate(agro["colunas"])}
titular_agrofit = {num(p[AG["registro"]]): re.sub(r"\s*[-–]\s*[^-–]*/\s*[A-Z]{2}.*$", "", p[AG["titular"]]).strip(" .,") for p in agro["produtos"]}

# ------------------------------------------------------------------ registros e pedidos de cada base
fontes = []   # base, processos, nomes, empresas, dados
def fonte(base, procs, marca, empresas, dados):
    empresas = [e for e in dict.fromkeys(empresas) if e]
    nomes = set().union(*(emp.marcas(marca, e) for e in empresas)) if empresas else emp.marcas(marca, "")
    fontes.append({"base": base, "procs": set(procs) - {""}, "nomes": {x for x in nomes if len(x) >= 3}, "empresas": empresas, "marca": marca, "dados": dados})

for x in filas_mapa:
    fonte("filas", processos((x.get("processosTexto") or "") + " " + (x.get("processo") or "")), x.get("marca") or "", [x["empresa"]],
          {"ingrediente": x.get("ingrediente") or "", "situacao": f'{x["fila"]} · {x["status"]}' + (f' · {x["posicao"]}º' if str(x.get("posicao") or "").isdigit() else "")})
for p in dou.get("pedidos", []):
    if p.get("biologico"):
        fonte("pedido", {p["processo"]}, p.get("marca") or "", [p["requerente"]],
              {"ingrediente": p.get("ingrediente") or "", "protocolo": p.get("protocolo"), "publicacao": p["publicacao"], "ato": p["ato"], "processo": p["processo"]})
for c in dou.get("concedidos", []) + lac.get("concedidos", []):
    if c.get("biologico"):   # produtos técnicos entram aqui: o pedido deles também está na fila do Ibama
        fonte("concedido", {c["processo"]}, c.get("marca") or "", [c["titular"], titular_agrofit.get(num(c["registro"]), "")],
              {"ingrediente": c.get("agente") or "", "registro": c["registro"], "data": c["publicacao"], "ato": c["ato"], "processo": c["processo"],
               "fonte": "Diário Oficial" + (" (conferência manual)" if "manual" in (c.get("fonte") or "") else "")})
for p in planilha.get("produtos", []):
    fonte("planilha", {p["processo"]}, p.get("marca") or "", [p["empresa"], titular_agrofit.get(num(p["registro"]), "")],
          {"ingrediente": p.get("ingrediente") or "", "registro": p["registro"], "data": p["aprovacao"], "ato": "", "processo": p["processo"],
           "fonte": "Planilha de registros do MAPA"})
POR_BASE = {b: [f for f in fontes if f["base"] == b] for b in ("pedido", "filas", "concedido", "planilha")}
REGISTRO = ("concedido", "planilha")

# pedidos cancelados e marcas trocadas no Diário Oficial, pelo número do processo do pedido
cancelados, marcas_novas = {}, {}
for p in sorted(dou.get("pleitos", []), key=lambda p: (ordem(p["publicacao"]), p["item"])):
    if p.get("semEfeito"): continue
    if p["tipo"] == "Cancelamento": cancelados[p["processo"]] = p
    elif p["tipo"] == "Troca de marca" and n(p["marcaNova"]) != n(p["produto"]): marcas_novas[p["processo"]] = p


def nomes_de(prod, empresa, *outros):
    return {x for t in (prod, *outros) for x in emp.marcas(t, empresa) if len(x) >= 4}


def mesma_empresa(f, empresa):
    return any(emp.mesma(e, empresa) for e in f["empresas"])


def marca_registro(f, nomes):
    """Marca que está no registro, só quando nenhum dos nomes dela é o do pedido (outra grafia ou outra marca)."""
    return "" if nomes & f["nomes"] else re.sub(r"\s+", " ", f["marca"]).strip(" ;")[:120]


def alvo(f):
    return (f["base"] in REGISTRO, tuple(sorted(f["procs"])))


def chave(r):
    return r[6] or r[8] or (n(r[1]) + "|" + n(r[2]))


# ------------------------------------------------------------------ 1ª passada: candidatos de cada pedido em cada base
def buscar(nomes, empresa, ano, proc):
    """Candidatos em cada base: pelo processo e, sem ele, pelo nome, empresa e ano."""
    out = {}
    for base, lista in POR_BASE.items():
        hit = [f for f in lista if proc and proc in f["procs"]]
        if hit: out[base] = ("processo", hit[0], []); continue
        iguais = [f for f in lista if nomes & f["nomes"] and mesma_empresa(f, empresa)]
        mesmo_ano = [f for f in iguais if not proc and any(ano_processo(p) == ano for p in f["procs"])]
        if len({alvo(f) for f in mesmo_ano}) == 1: out[base] = ("nome", mesmo_ano[0], [])
        elif mesmo_ano: out[base] = ("ambiguo", None, mesmo_ano)
        else: out[base] = ("", None, iguais)
    return out


linhas = []
for r in fila["pendentes"]:
    v = manual.get(chave(r)) or (manual.get(r[6]) if r[6] else None)
    proc = r[8] or (v or {}).get("processoMapa") or ""
    troca = marcas_novas.get(proc)
    nomes = nomes_de(r[1], r[2], *([troca["marcaNova"]] if troca else []))
    cc = buscar(nomes, r[2], r[7], proc)
    # o pedido publicado ou a fila da CGAA, ligados pelo nome, dizem o processo; ele vale para achar o registro
    via = next((cc[b][1] for b in ("pedido", "filas") if cc[b][0] == "nome"), None)
    if via and not proc and len(via["procs"]) == 1:
        for b in REGISTRO:
            hit = [f for f in POR_BASE[b] if via["procs"] & f["procs"]]
            if hit and cc[b][0] != "nome": cc[b] = ("nome", hit[0], [])
    linhas.append({"r": r, "manual": v, "proc": proc, "cc": cc, "troca": troca, "nomes": nomes})

REGS = [{"c": dict(zip(fila["colunasRegistrados"], x))} for x in fila.get("registrados", [])]
for x in REGS:
    c = x["c"]; x["proc"] = c["processoMapa"]
    x["nomes"] = nomes_de(c["produto"], c["empresa"]) or {y for y in emp.marcas(c["produto"], c["empresa"]) if len(y) >= 3}
    x["cc"] = buscar(x["nomes"], c["empresa"], c["ano"], x["proc"])

# o mesmo produto, da mesma empresa e do mesmo ano, com dois processos no Ibama: é um pedido só, e vale o primeiro processo
primeiro = {}
for x in REGS:
    k = (frozenset(x["nomes"]), emp.resolver(x["c"]["empresa"]) or n(x["c"]["empresa"]), x["c"]["ano"])
    x["repetido"] = primeiro.get(k, "")
    primeiro.setdefault(k, x["c"]["processoIbama"])
UNICOS = [x for x in REGS if not x["repetido"]]

# um registro ligado pelo processo não pode ser ligado pelo nome a outro pedido; disputado por dois pelo nome, fica ambíguo
por_proc, uso_nome = set(), {}
for x in linhas + UNICOS:
    for regra, f, _ in x["cc"].values():
        if regra == "processo": por_proc.add(alvo(f))
    for a in {alvo(f) for regra, f, _ in x["cc"].values() if regra == "nome"}: uso_nome[a] = uso_nome.get(a, 0) + 1


def valido(regra, f):
    return regra == "processo" or (regra == "nome" and alvo(f) not in por_proc and uso_nome.get(alvo(f), 0) == 1)


# ------------------------------------------------------------------ registro pela marca que o Ibama mostra no pós-registro
planilha_ibama = L("ibama_planilha.json") or {}
CI = {c: i for i, c in enumerate(planilha_ibama.get("colunas") or [])}
ingrediente_ibama = {l[CI["processo"]]: l[CI["ingrediente"]] for f in planilha_ibama.get("filas", {}).values() for l in f["linhas"] if l[CI["ingrediente"]]}
marcas_no_pos = {}   # processo do pedido -> marcas com que ele aparece no pós-registro
for l in (planilha_ibama.get("posRegistro") or {}).get("linhas", []):
    if l[CI["processo"]] and l[CI["produto"]]: marcas_no_pos.setdefault(l[CI["processo"]], []).append(re.sub(r"[\s*]+$", "", l[CI["produto"]]))
numero_em_ato = {}   # marca -> {número de registro: item do ato de pós-registro do MAPA}
for p in dou.get("posRegistro", []):
    if p.get("semEfeito") or p["tipo"] == "Cancelamento" or not p["registro"].isdigit(): continue   # "TC..." é produto técnico
    for m in re.split(r"[,;]", p["produto"]):
        if len(n(m)) >= 4: numero_em_ato.setdefault(n(m), {}).setdefault(num(p["registro"]), p)
sem_local = lambda t: re.sub(r"\s*[-–]\s*[^-–]*/\s*[A-Z]{2}.*$", "", t or "")
ano_registro = lambda k: 2000 + int(k[-2:])
ja_ligados = {num(f["dados"]["registro"]) for x in linhas + UNICOS for b in REGISTRO for g, f, _ in [x["cc"][b]] if f and valido(g, f)}


def registro_pelo_pos(r):
    """Registro de um pedido cujo processo já está no pós-registro do Ibama, ou {} quando a marca não leva a um número só."""
    marcas = marcas_no_pos.get(r[6]) if r[6] else None
    if not marcas: return {}
    nomes, cand = nomes_de(r[1], r[2], *marcas), {}
    for p in agro["produtos"]:
        if nomes & emp.marcas(re.sub(r"\((?:Alt|Rep)\)", "", p[AG["marca"]]), p[AG["titular"]]) and (emp.mesma(sem_local(p[AG["titular"]]), r[2]) or tokset(r[2]) & tokset(p[AG["titular"]])):
            cand[num(p[AG["registro"]])] = {"fonte": "Agrofit, produto em vigor", "ingrediente": p[AG["ingrediente ativo"]]}
    for m in nomes:
        for k, p in numero_em_ato.get(m, {}).items():
            if k not in titular_agrofit or k in cand: cand.setdefault(k, {"fonte": f'Pós-registro no Diário Oficial, ato nº {p["ato"]} de {p["publicacao"]}', "ingrediente": ""})
    for b in REGISTRO:   # a planilha e o ato de concessão têm a data e o processo; valem mais que as outras fontes
        for f in POR_BASE[b]:
            k = num(f["dados"]["registro"])
            if k in cand or (nomes & f["nomes"] and mesma_empresa(f, r[2])): cand[k] = dict(f["dados"])
    cand = {k: v for k, v in cand.items() if k not in ja_ligados and ano_registro(k) >= (r[7] or 0)}
    if len(cand) != 1: return {}
    k, d = next(iter(cand.items()))
    outras = [m for m in marcas if not nomes_de(m, r[2]) & nomes_de(r[1], r[2])]
    return {"data": "", "ato": "", "processo": "", **d, "registro": k, "regra": "pós-registro", "marca": outras[0] if outras else ""}


for x in linhas:
    tem = any(f and valido(g, f) for b in REGISTRO for g, f, _ in [x["cc"][b]])
    x["pos"] = {} if tem else registro_pelo_pos(x["r"])
disputa = [x["pos"]["registro"] for x in linhas if x["pos"]]
for x in linhas:
    if x["pos"] and disputa.count(x["pos"]["registro"]) > 1: x["pos"] = {}   # o mesmo registro para dois pedidos: não liga nenhum


# ------------------------------------------------------------------ 2ª passada: pedidos da fila
saida, diverg, ambig = [], [], []
pedidos_ligados, dono = set(), {}   # dono: processo do registro -> pedido que já o usa
cont = {"total": 0, "agenteJaInformado": 0, "agentePreenchido": 0, "semAgente": 0,
        "registradoAposLeitura": 0, "registradoAntesDaLeitura": 0, "canceladoNoDiarioOficial": 0, "marcaTrocada": 0,
        "regras": {"processo": 0, "nome": 0, "manual": 0, "pós-registro": 0}}
FONTE_AG = {"pedido": "Diário Oficial (pedido de registro)", "filas": "Filas conjuntas da CGAA",
            "concedido": "Diário Oficial (registro concedido)", "planilha": "Planilha de registros do MAPA"}
for x in linhas:
    r, cc = x["r"], x["cc"]
    cont["total"] += 1
    prod, empresa, agente = r[1], r[2], r[10]
    k = chave(r)
    ag = {"grupo": agente, "detalhe": "", "fonte": "Listas de distribuição do MAPA" if agente else "", "regra": "processo" if agente else ""}
    ligacoes, ped, reg, procs = [], {}, {}, {x["proc"]} - {""}
    for base in ("pedido", "filas", "concedido", "planilha"):
        regra, f, resto = cc[base]
        if regra == "ambiguo" or (regra == "nome" and not valido(regra, f)):
            ambig.append([prod, empresa, base]); continue
        if not f: continue
        if x["manual"] and regra == "processo" and x["proc"] == x["manual"].get("processoMapa"): regra = "manual"
        dados = f["dados"]
        ligacoes.append([base, regra]); procs |= f["procs"]
        if base == "pedido":
            ped = {"publicacao": dados["publicacao"], "protocolo": dados.get("protocolo") or "", "processo": dados["processo"]}
            pedidos_ligados.add(dados["processo"])
        cont["regras"][regra] += 1
        if dados.get("ingrediente") and not ag["detalhe"]:
            g = grupo(dados["ingrediente"])
            if not ag["grupo"] and g:
                ag = {"grupo": g, "detalhe": dados["ingrediente"][:140], "fonte": FONTE_AG[base], "regra": regra}
            elif ag["grupo"]:
                ag["detalhe"] = dados["ingrediente"][:140]
        if base in REGISTRO and not reg:
            reg = {**dados, "regra": regra, "marca": marca_registro(f, x["nomes"])}
            dono[(dados["processo"])] = r[6] or r[8]
    if x["pos"]:
        reg = x["pos"]; cont["regras"]["pós-registro"] += 1
        if reg["processo"]: dono[reg["processo"]] = r[6]
    if not ag["grupo"] and grupo(ingrediente_ibama.get(r[6])):   # nenhuma base do MAPA diz o agente: vale o ingrediente da planilha do Ibama, pelo processo
        ag = {"grupo": grupo(ingrediente_ibama[r[6]]), "detalhe": ingrediente_ibama[r[6]][:140], "fonte": "Planilha do Ibama", "regra": "processo"}
    if agente: cont["agenteJaInformado"] += 1
    elif ag["grupo"]: cont["agentePreenchido"] += 1
    else: cont["semAgente"] += 1
    st = ""
    if reg:   # "apos" = publicado depois da leitura do Ibama; "antes" = já registrado antes dela
        st = "apos" if reg["data"] and ordem(reg["data"]) > ordem(lido_ibama) else "antes"
        cont["registradoAposLeitura" if st == "apos" else "registradoAntesDaLeitura"] += 1
    canc = None if reg else next((cancelados[p] for p in sorted(procs) if p in cancelados), None)
    if canc: cont["canceladoNoDiarioOficial"] += 1
    if x["troca"]: cont["marcaTrocada"] += 1
    x["reg"], x["canc"] = reg, canc
    saida.append([k, ag["grupo"], ag["detalhe"], ag["fonte"], ag["regra"], st, reg.get("data", ""), reg.get("registro", ""),
                  reg.get("fonte", ""), reg.get("regra", ""), "+".join(f"{b}:{g}" for b, g in ligacoes),
                  ped.get("publicacao", ""), ped.get("protocolo", ""), ped.get("processo", ""),
                  reg.get("ato", ""), reg.get("processo", ""),
                  canc["publicacao"] if canc else "", f'Diário Oficial · ato nº {canc["ato"]}, item {canc["item"]}' if canc else "", canc["processo"] if canc else "",
                  x["troca"]["marcaNova"] if x["troca"] else "", f'Diário Oficial de {x["troca"]["publicacao"]} · ato nº {x["troca"]["ato"]}, item {x["troca"]["item"]}' if x["troca"] else "", reg.get("marca", "")])

# ------------------------------------------------------------------ pedidos já registrados na consolidação: a prova de cada um
TODOS_REG = POR_BASE["concedido"] + POR_BASE["planilha"]
usados = {p for x in linhas if x["reg"] for p in [x["reg"]["processo"]]}
for x in UNICOS:   # processo, manual, nome + empresa + ano
    regra, f, _ = next(((g, f, o) for g, f, o in (x["cc"]["concedido"], x["cc"]["planilha"]) if f and valido(g, f)), ("", None, None))
    if f:
        x["f"], x["regra"] = f, "manual" if regra == "processo" and x["c"]["processoIbama"] in manual else regra
        usados |= f["procs"]
def livres(teste):
    return lambda x: [f for f in TODOS_REG if x["nomes"] & f["nomes"] and not f["procs"] & usados and teste(x, f)]
REGRAS_MENOS_DIRETAS = [
    ("nome e ano", livres(lambda x, f: any(ano_processo(p) == x["c"]["ano"] for p in f["procs"]))),
    ("nome e empresa", livres(lambda x, f: mesma_empresa(f, x["c"]["empresa"]) and any((ano_processo(p) or 0) != x["c"]["ano"] for p in f["procs"]))),
]
for nome_regra, busca in REGRAS_MENOS_DIRETAS:
    for x in UNICOS:
        if x.get("f"): continue
        cand = {alvo(f): f for f in busca(x)}
        if len(cand) == 1:
            x["f"], x["regra"] = next(iter(cand.values())), nome_regra
            usados |= x["f"]["procs"]
regs_usados = {num(x["f"]["dados"]["registro"]) for x in REGS if x.get("f")} | {num(x["reg"]["registro"]) for x in linhas if x["reg"]}
registrados, sem_registro = [], []
for x in REGS:
    c, f = x["c"], x.get("f")
    if x["repetido"]: sem_registro.append(x); continue
    if f:
        d = f["dados"]
        outra = next((e for e in f["empresas"]), "") if x["regra"] == "nome e ano" else ""
        registrados.append([c["produto"], c["empresa"], c["filaIbama"], c["processoIbama"], d["processo"], d["data"], d["registro"], d["fonte"], d["ato"], x["regra"], d["ingrediente"][:120], outra, marca_registro(f, x["nomes"])])
        continue
    cand = [p for p in agro["produtos"] if x["nomes"] & emp.marcas(re.sub(r"\((?:Alt|Rep)\)", "", p[AG["marca"]]), p[AG["titular"]]) and num(p[AG["registro"]]) not in regs_usados]
    exatos = [p for p in cand if emp.mesma(re.sub(r"\s*[-–]\s*[^-–]*/\s*[A-Z]{2}.*$", "", p[AG["titular"]]), c["empresa"]) or tokset(c["empresa"]) & tokset(p[AG["titular"]])]
    if len(exatos) == 1:
        p = exatos[0]; regs_usados.add(num(p[AG["registro"]])); x["regra"] = "Agrofit"
        registrados.append([c["produto"], c["empresa"], c["filaIbama"], c["processoIbama"], c["processoMapa"], "", num(p[AG["registro"]]), "Agrofit, produto em vigor", "", "Agrofit", p[AG["ingrediente ativo"]][:120], "", ""])
    else: sem_registro.append(x)
for x in registrados:
    if x[4]: dono.setdefault(x[4], x[3] or x[4])

# ------------------------------------------------------------------ casos para conferência
for x in linhas:
    if x["reg"] or x["canc"]: continue
    r = x["r"]
    vistos = set()
    for base in REGISTRO:
        for f in x["cc"][base][2] if x["cc"][base][0] == "" else []:
            d = f["dados"]
            if num(d["registro"]) in vistos: continue
            vistos.add(num(d["registro"]))
            outro = dono.get(d["processo"])
            motivo = (f"o registro é de outro pedido da empresa ({outro})" if outro else
                      "ano de protocolo diferente" if any(ano_processo(p) != r[7] for p in f["procs"]) else "outro processo no MAPA")
            diverg.append([r[1], r[2], r[0], d["registro"], d["data"], d["fonte"], motivo, r[6] or r[8], d["processo"], d["ato"]])

# concluídos no Ibama que a consolidação contava como registrados e que não têm registro próprio: o registro do produto é
# de outro processo da empresa. Não contam como registrados nem como pedido em andamento.
for x in sem_registro:
    c = x["c"]
    f = next((f for f in TODOS_REG if x["nomes"] & f["nomes"] and mesma_empresa(f, c["empresa"])), None)
    d = f["dados"] if f else {}
    outro = x["repetido"] or dono.get(d.get("processo", ""), "")
    motivo = (f"segundo processo no Ibama para o mesmo produto; o registro é do pedido {outro}" if outro else "registro não localizado nas bases")
    diverg.append([c["produto"], c["empresa"], "registrado", d.get("registro", ""), d.get("data", ""), d.get("fonte", ""), motivo,
                   c["processoIbama"] or c["processoMapa"], d.get("processo", ""), d.get("ato", "")])
if any(not x[3] for x in diverg): print("atenção: registro não localizado para", [x[0] for x in diverg if not x[3]])

# pedidos publicados no Diário Oficial que não se ligam a nenhum pedido da fila consolidada e ainda não têm registro
fechados = {c["processo"] for c in dou.get("concedidos", []) + lac.get("concedidos", [])} | {p["processo"] for p in planilha.get("produtos", [])} | set(cancelados) \
    | {r[6] for r in fila.get("encerrados", []) if len(r) > 6 and r[6]}
na_fila = {p for x in linhas for p in [x["proc"]] if p} | {x[4] for x in registrados if x[4]}
pedidos_sem_fila = [[p["publicacao"], p.get("protocolo") or "", p["requerente"], p["marca"], p.get("ingrediente") or "", p.get("classe") or "",
                     p["processo"], p["ato"], grupo(p.get("ingrediente"))]
                    for p in dou.get("pedidos", []) if p.get("biologico") and p["processo"] not in pedidos_ligados | fechados | na_fila]
cont["pedidosSemFila"] = len(pedidos_sem_fila)
emps_fila = {r[2] for r in fila["pendentes"]}
cont["empresasDaFilaComCnpj"] = sum(1 for e in emps_fila if emp.resolver(e))
cont["empresasDaFila"] = len(emps_fila)
cont["registradosNaConsolidacao"] = len(registrados)
cont["registradosPorRegra"] = {}
for x in registrados: cont["registradosPorRegra"][x[9]] = cont["registradosPorRegra"].get(x[9], 0) + 1
cont["semRegistroProprio"] = len(sem_registro)
doc = {"lidoIbama": lido_ibama, "regras": re.sub(r"\n +", "\n", re.sub(r"\n {8,}", " ", __doc__.split("Regras, nesta ordem:")[1].split("Um pedido aparece")[0].strip())),
       "resumo": cont, "divergencias": diverg, "ambiguos": ambig, "parecidos": (fila.get("mudancas") or {}).get("possiveisPares") or [],
       "colunas": ["chave", "agente", "agenteDetalhe", "agenteFonte", "agenteRegra", "registro", "registroData",
                   "registroNumero", "registroFonte", "registroRegra", "ligacoes", "pedidoPublicado", "pedidoProtocolo", "pedidoProcesso",
                   "registroAto", "registroProcesso", "canceladoEm", "canceladoFonte", "canceladoProcesso", "marcaNova", "marcaFonte", "registroMarca"],
       "colunasDivergencias": ["produto", "empresa", "etapa", "registro", "data", "fonte", "motivo", "processoDoPedido", "processoDoRegistro", "ato"],
       "colunasRegistrados": ["produto", "empresa", "filaIbama", "processoIbama", "processoMapa", "data", "registro", "fonte", "ato", "regra", "agente", "empresaNaFonte", "marcaNaFonte"],
       "registrados": registrados,
       "colunasManuais": ["chave", "motivo", "conferidoEm"],
       "manuais": [[v["chave"], v["motivo"], v["conferidoEm"]] for v in conferidos.get("vinculos", []) + conferidos.get("desvinculos", [])],
       "pedidosSemFila": pedidos_sem_fila,
       "itens": saida}
json.dump(doc, open(D + "depara_registros.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(json.dumps(cont, ensure_ascii=False), "· divergências", len(diverg), "· ambíguos", len(ambig))

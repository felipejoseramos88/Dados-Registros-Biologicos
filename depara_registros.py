"""De-para dos pedidos de registro de biológicos entre as bases públicas.

Liga cada pedido da fila consolidada (Ibama × listas do MAPA, dados/ibama_fila_processos.json) às bases
que o repositório atualiza todo dia: filas conjuntas da CGAA (mapa_filas_cgaa.json), Diário Oficial
(dou_registros_cgaa.json e dou_registros_lacuna.json) e planilha de registros concedidos do MAPA
(mapa_registros_concedidos_bio.json). Nada é estimado: um vínculo só existe quando uma regra abaixo é
satisfeita, e cada vínculo guarda a regra e a fonte.

Regras, nesta ordem:
  processo  · o número do processo no MAPA é idêntico nas duas bases;
  nome      · nome do produto idêntico depois de normalizado (sem acento, espaço e pontuação, e sem o
              sufixo com o nome da empresa que o Ibama costuma acrescentar) E mesma empresa: quando os
              dois nomes de empresa se resolvem no cadastro por raiz de CNPJ (coleta_cnpj.py), a raiz tem
              de ser a mesma; sem isso, um nome normalizado precisa começar pelo outro (mínimo 4 letras).
              Só vale se houver um único candidato; com dois ou mais, fica como "ambíguo" e não é ligado;
  manual    · vínculo conferido à mão e registrado em dados/depara_manual.json (com data e motivo).

Quando um pedido aparece registrado (Diário Oficial ou planilha do MAPA) pela regra do processo, ou
pela regra do nome com data posterior à leitura do Ibama, ele sai de "em andamento" na plataforma.
Pela regra do nome com data anterior à leitura do Ibama, o caso vai para a lista de divergências,
para conferência, e não é usado (pode ser outro pedido com a mesma marca).

Saída: dados/depara_registros.json. Roda no workflow de cruzamento, antes de montar_painel_registros.py.
"""
import json, os, re, sys, unicodedata

D = sys.argv[1] if len(sys.argv) > 1 else "dados/"
def L(n, padrao=None):
    return json.load(open(D + n, encoding="utf-8")) if os.path.exists(D + n) else padrao

def n(t):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower())

def toks(t):
    return [x for x in re.split(r"[^a-z0-9]+", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()) if x]

def ordem(d):
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", d or "")
    return f"{m.group(3)}{m.group(2)}{m.group(1)}" if m else ""

GENEROS = [("Beauveria", r"beauveria"), ("Metarhizium", r"metarhizium"), ("Trichoderma", r"trichoderma"),
           ("Bacillus", r"bacillus|priestia|paenibacillus"), ("Cordyceps / Isaria", r"cordyceps|isaria"),
           ("Pseudomonas", r"pseudomonas"), ("Purpureocillium / Paecilomyces", r"purpureocillium|paecilomyces|pochonia"),
           ("Vírus", r"v[ií]rus|nucleopoliedrov|granulov|baculov"),
           ("Macrobiológicos", r"trichogramma|tetrastichus|cotesia|neoseiulus|phytoseiulus|stratiolaelaps|amblyseius|"
                               r"anisopteromalus|palmistichus|tetratichus|chrysoperla|telenomus|orius|euborellia|cryptolaemus|ageniaspis|"
                               r"steinernema|heterorhabditis")]

def grupo(ing):
    t = unicodedata.normalize("NFKD", ing or "").encode("ascii", "ignore").decode().lower()
    achados = [g for g, rx in GENEROS if re.search(rx, t)]
    if len(achados) > 1: return "Combinação de agentes"
    if achados: return achados[0]
    return "Extratos e outros" if t.strip() else ""

# Cadastro de empresas por raiz de CNPJ (coleta_cnpj.py): nomes publicados com CNPJ no Diário Oficial e no SIPEAGRO
# e, quando disponível, razão social e nomes fantasia do cadastro aberto da Receita Federal.
STOP = set("ltda ltd sa s a eireli me epp industria comercio de do da dos das e em produtos produto inc co corp limited holding".split())
def tokset(t):
    return {x for x in toks(t) if x not in STOP and len(x) >= 2}
_ALIAS = []   # (raiz, tokens, nome normalizado)
def _carrega_cadastro():
    vis = L("cnpj_vistos.json", {}).get("empresas", {})
    rec = L("cnpj_receita.json", {}).get("empresas", {})
    for r_ in set(vis) | set(rec):
        nomes = [x["nome"] for x in vis.get(r_, [])]
        if r_ in rec: nomes += [rec[r_].get("razao", "")] + rec[r_].get("fantasias", [])
        for nm in nomes:
            if tokset(nm): _ALIAS.append((r_, tokset(nm), n(nm)))
_cache_res = {}
def resolver(nome):
    """Raiz de CNPJ de um nome de empresa: nome idêntico a um nome do cadastro, ou todas as palavras do nome contidas
    nos nomes de uma única empresa do cadastro. Sem resposta única, não resolve."""
    if nome in _cache_res: return _cache_res[nome]
    nn, ts, res = n(nome), tokset(nome), None
    if ts:
        ex = {a[0] for a in _ALIAS if a[2] == nn}
        if len(ex) == 1: res = ex.pop()
        else:
            sub = {a[0] for a in _ALIAS if ts <= a[1]}
            if len(sub) == 1: res = sub.pop()
    _cache_res[nome] = res
    return res
def tokens_empresa(emp):
    r_ = resolver(emp)
    t = set(toks(emp))
    if r_:
        for a in _ALIAS:
            if a[0] == r_: t |= a[1]
    return t

def nome_produto(prod, emp):
    """Nome do produto normalizado, sem o sufixo com palavras do nome da empresa (ex.: 'BT 03 BEM DA' / 'BEM DA TERRA' -> bt03)."""
    tk, te = toks(prod), tokens_empresa(emp)
    while len(tk) > 1 and tk[-1] in te:
        tk.pop()
    return "".join(tk)

def emp_ok(a, b):
    ra, rb = resolver(a), resolver(b)
    if ra and rb: return ra == rb
    a, b = n(a), n(b)
    if len(a) < 4 or len(b) < 4: return False
    return a.startswith(b) or b.startswith(a)

_carrega_cadastro()
fila = L("ibama_fila_processos.json")
if not fila:
    raise SystemExit("dados/ibama_fila_processos.json ausente")
filas_mapa = (L("mapa_filas_cgaa.json") or {}).get("itens", [])
dou = L("dou_registros_cgaa.json") or {"concedidos": [], "pedidos": []}
lac = L("dou_registros_lacuna.json") or {}
pl = (L("mapa_registros_concedidos_bio.json") or {}).get("produtos", [])
manual = (L("depara_manual.json") or {}).get("vinculos", [])
lido_ibama = fila["lidoEm"]

# índices das bases diárias
fontes = []   # (base, processo, nome normalizado, empresa, dados)
for x in filas_mapa:
    procs = set(re.findall(r"\d{5}\.\d{6}/\d{4}-\d{2}", (x.get("processosTexto") or "") + " " + (x.get("processo") or "")))
    for m in re.split(r"[,;/]", x.get("marca") or ""):
        fontes.append(("filas", procs, nome_produto(m, x["empresa"]), x["empresa"],
                       {"ingrediente": x.get("ingrediente") or "", "situacao": f'{x["fila"]} · {x["status"]}' + (f' · {x["posicao"]}º' if str(x.get("posicao") or "").isdigit() else "")}))
for p in dou.get("pedidos", []):
    if not p.get("biologico"): continue
    for m in re.split(r"[,;/]", p.get("marca") or ""):
        fontes.append(("pedido", {p["processo"]}, nome_produto(m, p["requerente"]), p["requerente"],
                       {"ingrediente": p.get("ingrediente") or "", "protocolo": p.get("protocolo"), "publicacao": p["publicacao"], "ato": p["ato"], "processo": p["processo"]}))
for c in dou.get("concedidos", []) + lac.get("concedidos", []):
    if not c.get("biologico") or c.get("tecnico"): continue
    for m in re.split(r"[,;/]", c.get("marca") or ""):
        fontes.append(("concedido", {c["processo"]}, nome_produto(m, c["titular"]), c["titular"],
                       {"ingrediente": c.get("agente") or "", "registro": c["registro"], "data": c["publicacao"], "ato": c["ato"],
                        "fonte": "Diário Oficial" + (" (conferência manual)" if "manual" in (c.get("fonte") or "") else "")}))
for p in pl:
    for m in re.split(r"[,;/]", p.get("marca") or ""):
        fontes.append(("planilha", {p["processo"]}, nome_produto(m, p["empresa"]), p["empresa"],
                       {"ingrediente": p.get("ingrediente") or "", "registro": p["registro"], "data": p["aprovacao"], "fonte": "Planilha de registros do MAPA"}))

def busca(base, proc_mapa, prod, emp):
    """Devolve (dados, regra) ou (None, 'ambiguo'|None)."""
    cand = [f for f in fontes if f[0] == base]
    if proc_mapa:
        hit = [f for f in cand if proc_mapa in f[1]]
        if hit: return hit[0][4], "processo", (base, tuple(sorted(hit[0][1])))
    nm = nome_produto(prod, emp)
    if len(nm) < 4: return None, None, None
    hit = [f for f in cand if f[2] == nm and emp_ok(f[3], emp)]
    procs = {tuple(sorted(f[1])) for f in hit}
    if len(procs) == 1: return hit[0][4], "nome", (base, list(procs)[0])
    if len(procs) > 1: return None, "ambiguo", None
    return None, None, None

def chave(r):
    return r[6] or r[8] or (n(r[1]) + "|" + n(r[2]))

saida, diverg, ambig = [], [], []
pedidos_ligados = set()
cont = {"total": 0, "agenteJaInformado": 0, "agentePreenchido": 0, "semAgente": 0,
        "registradoAposLeitura": 0, "registradoAntesDaLeitura": 0, "regras": {"processo": 0, "nome": 0, "manual": 0}}
man = {}
for v in manual:
    man[v.get("chave") or v.get("processoIbama")] = v

# 1ª passada: candidatos de cada pedido em cada base; um alvo ligado por processo não pode ser ligado por nome a
# outro pedido, e um alvo que dois pedidos disputam por nome fica ambíguo para os dois.
cands, por_proc, uso_nome = [], set(), {}
for r in fila["pendentes"]:
    vm = man.get(chave(r)) or (man.get(r[6]) if r[6] else None)
    pm = (vm or {}).get("processoMapa") or r[8]
    cc = {}
    for base in ("pedido", "filas", "concedido", "planilha"):
        dados, regra, alvo = busca(base, pm, r[1], r[2])
        cc[base] = (dados, regra, alvo)
        if regra == "processo": por_proc.add(alvo)
        if regra == "nome": uso_nome[alvo] = uso_nome.get(alvo, 0) + 1
    cands.append((vm, cc))

for r, (vm, cc) in zip(fila["pendentes"], cands):
    cont["total"] += 1
    etapa, prod, emp, proc_ib, proc_mapa, agente = r[0], r[1], r[2], r[6], r[8], r[10]
    k = chave(r)
    reg = {}
    ag = {"grupo": agente, "detalhe": "", "fonte": "Listas de distribuição do MAPA" if agente else "", "regra": "processo" if agente else ""}
    ligacoes = []
    ped = {}
    for base in ("pedido", "filas", "concedido", "planilha"):
        dados, regra, alvo = cc[base]
        if regra == "nome" and (alvo in por_proc or uso_nome.get(alvo, 0) > 1):
            regra, dados = "ambiguo", None
        if regra == "ambiguo":
            ambig.append([prod, emp, base]); continue
        if not dados: continue
        if vm and regra == "processo" and not proc_mapa: regra = "manual"
        # vínculo por nome com registro anterior à leitura do Ibama: vai para conferência e não é usado
        if regra == "nome" and base in ("concedido", "planilha") and ordem(dados["data"]) <= ordem(lido_ibama):
            diverg.append([prod, emp, etapa, dados["registro"], dados["data"], dados["fonte"], "nome"]); continue
        ligacoes.append([base, regra])
        if base == "pedido" and not ped:
            ped = {"publicacao": dados["publicacao"], "protocolo": dados.get("protocolo") or "", "processo": dados["processo"]}
            pedidos_ligados.add(dados["processo"])
        cont["regras"][regra] += 1
        if dados.get("ingrediente") and not ag["detalhe"]:
            g = grupo(dados["ingrediente"])
            if not ag["grupo"] and g:
                ag = {"grupo": g, "detalhe": dados["ingrediente"][:140],
                      "fonte": {"pedido": "Diário Oficial (pedido de registro)", "filas": "Filas conjuntas da CGAA",
                                "concedido": "Diário Oficial (registro concedido)", "planilha": "Planilha de registros do MAPA"}[base],
                      "regra": regra}
            elif ag["grupo"]:
                ag["detalhe"] = dados["ingrediente"][:140]
        if base in ("concedido", "planilha") and not reg:
            reg = {"data": dados["data"], "registro": dados["registro"], "fonte": dados["fonte"], "regra": regra, "ato": dados.get("ato", "")}
    if agente: cont["agenteJaInformado"] += 1
    elif ag["grupo"]: cont["agentePreenchido"] += 1
    else: cont["semAgente"] += 1
    st = ""
    if reg:
        # registro ligado por processo (ou manual), ou por nome com data posterior à leitura do Ibama: o pedido
        # deixa de estar em andamento. "apos" = publicado depois da leitura; "antes" = já registrado antes dela.
        if ordem(reg["data"]) > ordem(lido_ibama):
            st = "apos"; cont["registradoAposLeitura"] += 1
        else:
            st = "antes"; cont["registradoAntesDaLeitura"] += 1
    saida.append([k, ag["grupo"], ag["detalhe"], ag["fonte"], ag["regra"], st, reg.get("data", ""), reg.get("registro", ""),
                  reg.get("fonte", ""), reg.get("regra", ""), "+".join(f"{b}:{g}" for b, g in ligacoes),
                  ped.get("publicacao", ""), ped.get("protocolo", ""), ped.get("processo", "")])

# pedidos publicados no Diário Oficial que não se ligam a nenhum pedido da fila consolidada e ainda não têm registro
registrados = {c["processo"] for c in dou.get("concedidos", []) + lac.get("concedidos", [])} | {p["processo"] for p in pl}
pedidos_sem_fila = [[p["publicacao"], p.get("protocolo") or "", p["requerente"], p["marca"], p.get("ingrediente") or "", p.get("classe") or "",
                     p["processo"], p["ato"], grupo(p.get("ingrediente"))]
                    for p in dou.get("pedidos", []) if p.get("biologico") and p["processo"] not in pedidos_ligados and p["processo"] not in registrados]
cont["pedidosSemFila"] = len(pedidos_sem_fila)
emps_fila = {r[2] for r in fila["pendentes"]}
cont["empresasDaFilaComCnpj"] = sum(1 for e in emps_fila if resolver(e))
cont["empresasDaFila"] = len(emps_fila)
doc = {"lidoIbama": lido_ibama, "regras": __doc__.split("Regras, nesta ordem:")[1].split("Quando um pedido")[0].strip(),
       "resumo": cont, "divergencias": diverg, "ambiguos": ambig,
       "colunas": ["chave", "agente", "agenteDetalhe", "agenteFonte", "agenteRegra", "registro", "registroData",
                   "registroNumero", "registroFonte", "registroRegra", "ligacoes", "pedidoPublicado", "pedidoProtocolo", "pedidoProcesso"],
       "pedidosSemFila": pedidos_sem_fila,
       "itens": saida}
json.dump(doc, open(D + "depara_registros.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(json.dumps(cont, ensure_ascii=False), "· divergências", len(diverg), "· ambíguos", len(ambig))

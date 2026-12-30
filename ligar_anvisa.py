"""Liga cada pedido de registro de biológico à petição de avaliação toxicológica na Anvisa.

A Anvisa publica, em duas bases abertas, a empresa (com CNPJ), o tipo da petição, a data de entrada e a situação, mas em nenhuma delas o
nome do produto. O nome só sai no Diário Oficial, ao lado do número do processo, quando ela publica o resultado (extrair_resolucoes_anvisa.py).

Primeiro, o nome (regra "nome"): o processo publicado com a marca vai para o pedido da mesma empresa com a mesma marca, e o resultado e a data
passam a ser os da resolução. Quando as bases escrevem marcas a mais ("EMC/NT 5-24" e "EMC"), a data também tem de combinar. Petição que já
tem nome oficial, no registro ou em alteração posterior, não é ligada por data a outro produto.

Para as petições ainda sem nome publicado, a ligação é feita pela empresa, pela categoria e pela data, e só vale quando não deixa dúvida:

  1. mesma empresa: mesma raiz de CNPJ; sem CNPJ no cadastro, o nome da base do Ibama ou do MAPA tem de ser o começo do nome na Anvisa;
  2. mesma categoria: petição de "uso aprovado para agricultura orgânica" só com pedido da fila de orgânicos, e as demais só com as outras
     filas; e tipo de petição compatível com o ingrediente (petição de semioquímico não se liga a produto microbiológico);
  3. data: entrada na Anvisa a até 7 dias do protocolo no Ibama ou no MAPA. Sem solução em 7 dias, tenta-se de novo com 30 dias, com a mesma
     exigência de par único dentro desse prazo maior;
  4. par único: uma só petição possível para o pedido e um só pedido possível para a petição, contando também os pedidos já registrados e os
     encerrados (regra "par"). Quando há mais de uma petição da empresa no prazo e todas estão na mesma situação, em número suficiente para
     os pedidos envolvidos, a situação é certa e o número do processo não (regra "grupo");
  5. petição indeferida, encerrada ou cancelada só vale se a empresa não tiver aberto outra depois, na mesma categoria.

Fora disso o pedido fica sem situação da Anvisa, com o motivo: "empresa" (a empresa não tem petição de registro de biológico na Anvisa), "data"
(nenhuma base informa a data do protocolo), "categoria" (as petições da empresa são de outra categoria ou tipo), "longe" (nenhuma petição da
empresa a até 30 dias), "duvida" (mais de uma petição possível, com situações diferentes, ou menos petições que pedidos), "outra" (a petição
da data foi negada ou encerrada e há outra depois) ou "outronome" (a petição da data saiu no Diário Oficial com nome parecido, mas não igual).

A regra das datas é posta à prova a cada execução, de dois jeitos: nos produtos que já têm registro, a petição ligada tem de estar aprovada
antes dele; e, em todo processo com nome publicado pela Anvisa (Diário Oficial e PROVA_OFICIAL), a ligação feita só pelas datas tem de dar o
mesmo produto.

Entradas: dados/anvisa_toxicologia_bio.json (fila do dia), dados/anvisa_empresas.json (empresa, CNPJ, entrada e situação), a fila consolidada,
o de-para dos pedidos, a planilha do Ibama, o Diário Oficial, a planilha e as filas do MAPA e o Agrofit.
Saída: dados/depara_anvisa.json. Roda no cruzamento, depois de depara_registros.py e antes de montar_painel_registros.py.
"""
import collections, datetime, difflib, json, os, re, sys

# assunto da petição de registro -> tipo de produto (o 5064 é o de produto para agricultura orgânica, sem tipo informado)
REGISTRO = {"5064": "", "5081": "macrobiológico", "5082": "macrobiológico", "5083": "bioquímico", "5084": "bioquímico", "5086": "microbiológico",
            "5087": "microbiológico", "5089": "semioquímico", "5090": "semioquímico", "5141": "microbiológico"}
ORGANICO = "5064"
JANELAS = (7, 30)
NEGADA = re.compile(r"indefer|encerrad|desist|cancel", re.I)
APROVADA = re.compile(r"^(publicado deferimento|conclu[íi]da an[áa]lise)$", re.I)
SAIU = "Saiu da fila, resultado ainda não lido"
# processo -> marca, como a Anvisa publicou nas resoluções de avaliação toxicológica do Diário Oficial (RE nº 223, de 20/01/2025, e RE nº 1.804, de
# 12/05/2025; tabelas da AgriBrasilis, conferidas em 28/12/2026). Não entram na ligação: servem só para conferir a regra
PROVA_OFICIAL = {"25351.080614/2024-93": "TURIN", "25351.188914/2024-10": "BIO FURÃO", "25351.147326/2024-26": "SOFERO FALL FEROMÔNIO", "25351.280702/2024-93": "GNC006C",
                 "25351.151979/2024-18": "BIOTRINSIC N465 WP", "25351.204589/2024-40": "P&D009", "25351.142338/2024-64": "SBAC5", "25351.458310/2024-46": "FORBLEND FS PREMIUM",
                 "25351.449780/2024-19": "MATRI TABLETS"}
MOTIVOS = ("empresa", "data", "categoria", "longe", "duvida", "outra", "outronome")
RESULTADO = {"aprovado": "Publicado deferimento", "reprovado": "Publicado indeferimento", "desistencia": "Desistência a pedido"}

# tipo de produto pelo ingrediente; só os termos que não deixam dúvida. Sem tipo reconhecido, qualquer petição é compatível
MICRO = re.compile(r"bacillus|priestia|trichoderma|tricoderma|beau?v[ea]ria|metarhiz|methariz|cordyceps|isaria|purpureocil|paecilomyces|pochonia|pseudomonas|"
                   r"streptomyces|clonostachys|burkholderia|chromobacterium|lecanicillium|akanthomyces|aspergillus|hirsutella|nucleopol|granulovirus|baculovirus|npv\b", re.I)
MACRO = re.compile(r"trichogramma|tetras?tichus|cotesia|neoseiulus|phytoseiulus|stratiolaelaps|amblyseius|anisopteromalus|palmistichus|chrysoperla|telenomus|"
                   r"trissolcus|orius|euborellia|cryptolaemus|steinernema|heterorhabditis|ageniaspis|deladenus", re.I)
SEMIO = re.compile(r"acetato de \(|dodecen|tetradecen|hexadecen|octadecen|feromon|rincoforol|sordidin|gossyplure|codlemone|trimedlure", re.I)


def tipo_produto(ing):
    from identidade import _ascii
    t = _ascii(ing)
    return "microbiológico" if MICRO.search(t) else "macrobiológico" if MACRO.search(t) else "semioquímico" if SEMIO.search(t) else ""


def compativel(tipo, codigo):
    """O macrobiológico (inseto, ácaro ou nematoide) tem petição própria, "agente biológico de controle"; por segurança, esse tipo de petição
    só é recusado para semioquímico, porque já foi usado também para microrganismo."""
    pet = REGISTRO.get(codigo, "")
    if not tipo or not pet: return True
    if pet == "macrobiológico": return tipo != "semioquímico"
    return tipo == pet


def _dia(s):
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    try: return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
    except ValueError: return None


def data_do_processo(data, processo):
    """Data de protocolo, só se combinar com o ano do número do processo (com 31 dias de folga na virada do ano). A planilha do MAPA traz, por
    exemplo, protocolo em 28/06/2025 para um processo aberto em 2024: é erro de digitação, e a data não serve para ligar nada."""
    d, m = _dia(data), re.search(r"/(\d{4})-\d{2}$", processo or "")
    if not d or not m: return d
    a, folga = int(m.group(1)), datetime.timedelta(31)
    return d if datetime.date(a, 1, 1) - folga <= d <= datetime.date(a, 12, 31) + folga else None


# ------------------------------------------------------------------ a regra
def cabem_todos(P, cand):
    """Há uma petição diferente para cada pedido do grupo? (emparelhamento por caminhos de aumento)"""
    dono = {}

    def tenta(a, visto):
        for j in cand[a]:
            if j in visto: continue
            visto.add(j)
            if j not in dono or tenta(dono[j], visto): dono[j] = a; return True
        return False
    return all(tenta(a, set()) for a in P)


def ligar(pedidos, pets, da_empresa):
    """pedidos: [{"datas": [date], "organico": True|False|None, "tipo": str}]; pets: [{"dia": date, "codigo": str, "organico": bool, "situacao": str}].
    da_empresa(pedido, petição) diz se são da mesma empresa. Devolve, para cada pedido, (regra, prazo em dias, petições possíveis para ele, petições
    do grupo todo) ou (motivo, distância, [], [])."""
    perto, outra = [], []
    for p in pedidos:
        da_mesma = [j for j, q in enumerate(pets) if da_empresa(p, q)]
        validas = [j for j in da_mesma if pets[j]["dia"] and p["organico"] in (None, pets[j]["organico"]) and compativel(p["tipo"], pets[j]["codigo"])]
        outra.append(bool(da_mesma))
        perto.append({j: min(abs((pets[j]["dia"] - d).days) for d in p["datas"]) for j in validas} if p["datas"] else {})
    saida = [None] * len(pedidos)
    for prazo in JANELAS:
        cand = [[j for j, d in x.items() if d <= prazo] for x in perto]
        donos = collections.defaultdict(list)
        for i, c in enumerate(cand):
            for j in c: donos[j].append(i)
        visto = set()
        for inicio in range(len(pedidos)):
            if inicio in visto or not cand[inicio]: continue
            P, Q, pilha = set(), set(), [inicio]   # pedidos e petições que se misturam entre si
            while pilha:
                a = pilha.pop()
                if a in P: continue
                P.add(a)
                for j in cand[a]:
                    if j not in Q: Q.add(j); pilha += donos[j]
            visto |= P
            regra = "par" if len(P) == len(Q) == 1 else "grupo" if len({pets[j]["situacao"] for j in Q}) == 1 and cabem_todos(P, cand) else ""
            for a in P:
                if saida[a] is None and regra: saida[a] = (regra, prazo, sorted(cand[a]), sorted(Q))
                elif saida[a] is None and prazo == JANELAS[-1]: saida[a] = ("duvida", None, [], [])
    def depois(q): return any(x["dia"] and x["dia"] > q["dia"] and x["raiz"] == q["raiz"] and x["organico"] == q["organico"] for x in pets)
    for i, p in enumerate(pedidos):
        s = saida[i]
        if s and s[2] and NEGADA.search(pets[s[2][0]]["situacao"]) and any(depois(pets[j]) for j in s[3]): saida[i] = ("outra", None, [], [])
        elif s is None:
            saida[i] = (("empresa", None) if not outra[i] else ("data", None) if not p["datas"] else ("longe", min(perto[i].values())) if perto[i] else ("categoria", None)) + ([], [])
    return saida


# ------------------------------------------------------------------ nome publicado no Diário Oficial
def mesmo_nome(marca, produto):
    """"igual" quando a marca publicada é a do pedido (ou uma das marcas dele, separadas por vírgula); "parte" quando um dos nomes é um dos lados
    da barra do outro ("EMC" e "EMC/NT 5-24"). Em "NM 02/23" e "NM 02/03" a barra faz parte do código: são nomes diferentes."""
    from identidade import n
    partes = lambda t, sep: {n(x) for x in re.split(sep, t or "") if len(n(x)) >= 3}
    a, b = n(marca), n(produto)
    if a and (a == b or partes(marca, "[,;]") & partes(produto, "[,;]")): return "igual"
    return "parte" if a in partes(produto, "/") or b in partes(marca, "/") else ""


def resultado_publicado(pets, itens):
    """Leva para cada petição o nome, o resultado e a data da resolução publicada (a mais nova, se houver mais de uma). A alteração de produto já
    registrado usa o mesmo processo do registro: ela também diz de quem é o processo, mas não muda a situação e não serve para pedido em andamento."""
    por, pos = collections.defaultdict(list), collections.defaultdict(dict)
    for x in itens:
        if x["fase"] == "registro" and x["resultado"] in RESULTADO: por[x["processo"]].append(x)
        elif x["fase"] == "pos" and x["marca"]: pos[x["processo"]][x["marca"]] = 1
    for q in pets:
        x = max(por.get(q["processo"], []), key=lambda x: _dia(x["data"]), default=None)
        q["nome"], q["ato"] = (x["marca"], x["ato"]) if x else ("; ".join(pos.get(q["processo"], {})), "")
        if x: q["situacao"], q["publicacao"], q["posicao"] = RESULTADO[x["resultado"]], x["data"], ""
    return pets


def distancia(p, q):
    return min(abs((q["dia"] - d).days) for d in p["datas"]) if p["datas"] and q["dia"] else None


def ligar_por_nome(pedidos, pets, da_empresa):
    """Pedido -> petição com o nome dele publicado. Em produto já registrado, só vale a aprovação publicada até a data do registro."""
    saida = {}
    for i, p in enumerate(pedidos):
        cand, reg = [], _dia(p.get("registro"))
        for j, q in enumerate(pets):
            if not q.get("nome") or not da_empresa(p, q) or (not q["ato"] and p["estado"] != "registrado"): continue
            tipo, d = mesmo_nome(q["nome"], p["produto"]), distancia(p, q)
            if not (tipo == "igual" or (tipo == "parte" and d is not None and d <= JANELAS[-1])): continue
            if p["estado"] == "registrado" and q["ato"] and not (APROVADA.search(q["situacao"]) and (not reg or _dia(q["publicacao"]) <= reg)): continue
            cand.append(j)
        if cand: saida[i] = max(cand, key=lambda j: (bool(pets[j]["ato"]), _dia(pets[j]["publicacao"]) or datetime.date.min))
    return saida


def nome_parecido(p, pets, da_empresa, de_outro=()):
    """Nome oficial da petição da data, quando só ele, e por pouco, difere do nome do pedido: caso para conferir, não para ligar.
    de_outro: petições cujo nome já é o de outro pedido."""
    from identidade import n
    perto = [q for j, q in enumerate(pets) if q.get("nome") and j not in de_outro and da_empresa(p, q) and p["organico"] in (None, q["organico"]) and compativel(p["tipo"], q["codigo"])
             and (distancia(p, q) if distancia(p, q) is not None else 999) <= JANELAS[-1] and difflib.SequenceMatcher(None, n(q["nome"]), n(p["produto"])).ratio() >= 0.8]
    return perto[0] if len(perto) == 1 else None


# ------------------------------------------------------------------ petições e pedidos
def peticoes(emp, fila):
    """Petições de registro de biológicos, da última leitura da base de documentos, com a situação de hoje quando ainda estão na fila.
    fila: saída de blocos_sipeagro_anvisa.fila_anvisa()."""
    from blocos_sipeagro_anvisa import processo_anvisa
    hoje = {(p["processo"], p["expediente"]): p for p in fila}
    bloco, out = emp.get("registro") or {"colunas": [], "linhas": []}, []
    for l in bloco["linhas"]:
        r = dict(zip(bloco["colunas"], l)); k = processo_anvisa(r["processo"]); f = hoje.get((k, r["expediente"]))
        sit = f["situacao"] if f else r["situacao"] if APROVADA.search(r["situacao"]) or NEGADA.search(r["situacao"]) else SAIU
        out.append({"processo": k, "expediente": r["expediente"], "codigo": r["codigo"], "organico": r["codigo"] == ORGANICO, "empresa": r["empresa"],
                    "raiz": re.sub(r"\D", "", r["cnpj"])[:8], "dia": _dia(r["entrada"]), "entrada": r["entrada"][:10], "publicacao": r["publicacao"], "situacao": sit,
                    "posicao": f'{f["posicao"]}/{f["aguardam"]}' if f and f.get("posicao") else "", "naFila": bool(f)})
    return out


def cadastro(E, pets):
    """Acrescenta ao cadastro de empresas os nomes com CNPJ da base da Anvisa e devolve a comparação usada na ligação."""
    from identidade import n, tokset
    for raiz, nome in sorted({(q["raiz"], q["empresa"]) for q in pets}):
        if tokset(nome): E.alias.append((raiz, tokset(nome), n(nome)))
    E._cache = {}

    def da_empresa(p, q):
        for e in p["empresas"]:
            r = E.resolver(e)
            if r:
                if r == q["raiz"]: return True
                continue
            a, b = n(e), n(q["empresa"])
            if len(a) >= 4 and len(b) >= 4 and (b.startswith(a) or a.startswith(b)): return True
        return False
    return da_empresa


def pedidos_conhecidos(L):
    """Todos os pedidos de registro que as bases mostram: em andamento, só no Diário Oficial, já registrados e encerrados. Os que não estão mais
    em andamento entram para que a petição deles não seja atribuída a outro produto."""
    from identidade import n, processos
    fila, dep, ib, dou = L("ibama_fila_processos.json"), L("depara_registros.json"), L("ibama_planilha.json"), L("dou_registros_cgaa.json")
    lac, pl, agro = L("dou_registros_lacuna.json") or {}, L("mapa_registros_concedidos_bio.json")["produtos"], L("agrofit_bio_produtos.json")
    num = lambda r: re.sub(r"\D", "", str(r or "")).lstrip("0")
    A = {c: i for i, c in enumerate(agro["colunas"])}
    titular = {num(p[A["registro"]]): re.sub(r"\s*[-–]\s*[^-–]*/\s*[A-Z]{2}.*$", "", p[A["titular"]] or "").strip(" .,") for p in agro["produtos"]}
    no_ibama = {l["processo"]: l for f in ib["filas"].values() for l in (dict(zip(ib["colunas"], x)) for x in f["linhas"])}
    pedido = {p["processo"]: p for p in dou["pedidos"] if p["processo"]}
    concedido = {c["processo"]: c for c in dou["concedidos"] + lac.get("concedidos", []) if c["processo"]}
    planilha = {p["processo"]: p for p in pl if p["processo"]}
    na_fila = {}
    for x in (L("mapa_filas_cgaa.json") or {}).get("itens", []):
        for p in processos((x.get("processosTexto") or "") + " " + (x.get("processo") or "")): na_fila.setdefault(p, x)
    U = []

    def novo(estado, etapa, chave, produto, empresas, organico, pi, pm, registro=""):
        x, q, p, c, f = no_ibama.get(pi, {}), pedido.get(pm, {}), planilha.get(pm, {}), concedido.get(pm, {}), na_fila.get(pm, {})
        datas = [data_do_processo(x.get("protocolo"), pi), data_do_processo(q.get("protocolo"), pm), data_do_processo(p.get("protocolo"), pm), data_do_processo(c.get("protocolo"), pm)]
        if organico is None and f.get("fila") in ("Orgânicos", "Bioinsumos"): organico = f["fila"] == "Orgânicos"
        ing = q.get("ingrediente") or p.get("ingrediente") or f.get("ingrediente") or c.get("agente") or x.get("ingrediente") or ""
        nomes = [*empresas, q.get("requerente"), c.get("titular"), f.get("empresa") if not (f.get("fila") or "").startswith("Pós") else ""]
        U.append({"estado": estado, "etapa": etapa, "chave": chave, "produto": produto, "empresas": [e for e in dict.fromkeys(nomes) if e], "organico": organico, "tipo": tipo_produto(ing),
                  "datas": sorted({d for d in datas if d}), "ibama": pi or "", "mapa": pm or "", "registro": registro})
    C, de_para = {c: i for i, c in enumerate(fila["colunas"])}, {x[0]: x for x in dep["itens"]}
    for r in fila["pendentes"]:
        k = r[C["processoIbama"]] or r[C["processoMapa"]] or n(r[1]) + "|" + n(r[2])
        x = de_para.get(k) or [""] * 22
        organico = r[C["filaIbama"]] == "Fitorg" if r[C["filaIbama"]] else "rgânico" in r[C["filaMapa"]] if r[C["filaMapa"]] else None
        novo("registrado" if x[5] else "cancelado" if x[16] else "andamento", r[0], k, r[1], [r[2]], organico, r[C["processoIbama"]], r[C["processoMapa"]] or x[13] or x[15] or x[18], x[6])
    for p in dep["pedidosSemFila"]: novo("andamento", "dou", p[6], p[3], [p[2]], None, "", p[6])
    R = {c: i for i, c in enumerate(dep["colunasRegistrados"])}
    for x in dep["registrados"]:
        novo("registrado", "registrado", x[R["processoIbama"]], x[R["produto"]], [x[R["empresa"]], x[R["empresaNaFonte"]], titular.get(num(x[R["registro"]]), "")], x[R["filaIbama"]] == "Fitorg",
             x[R["processoIbama"]], x[R["processoMapa"]], x[R["data"]])
    F = {c: i for i, c in enumerate(fila["colunasEncerrados"])}
    for r in fila["encerrados"]:
        novo("encerrado", "encerrado", r[F["processoIbama"]], r[F["produto"]], [r[F["empresa"]]], r[F["filaIbama"]] == "Fitorg", r[F["processoIbama"]], r[F["processoMapa"]])
    ja = {u["mapa"] for u in U if u["mapa"]}
    for p in pl:   # registrados que não passaram pela fila consolidada
        if p["processo"] not in ja and (_dia(p["protocolo"]) or datetime.date(1900, 1, 1)).year >= 2020:
            ja.add(p["processo"]); novo("registrado", "planilha", p["processo"], p["marca"], [p["empresa"], titular.get(num(p["registro"]), "")], p["tipo"].lower() == "bio/org", "", p["processo"], p["aprovacao"])
    for c in concedido.values():
        if c.get("biologico") and not c.get("tecnico") and c["processo"] not in ja:
            ja.add(c["processo"]); novo("registrado", "diario", c["processo"], c["marca"], [c["titular"]], None, "", c["processo"], c["publicacao"])
    return U


COLUNAS = ["chave", "produto", "empresa", "etapa", "situacao", "posicao", "processo", "entrada", "publicacao", "regra", "peticoes", "organico"]


def linha(u, s, pets):
    """Linha do de-para. regra: "nome|RE nº 4.207", "par7", "par30", "grupo7", "grupo30" ou o motivo ("longe" leva a distância em dias da petição mais
    próxima; "outronome", o nome e o processo publicados)."""
    regra, prazo, _, Q = s
    base = [u["chave"], u["produto"], u["empresas"][0] if u["empresas"] else "", u["etapa"]]
    if not Q: return base + ["", "", "", "", "", regra + (str(prazo) if regra == "longe" and prazo is not None else "|" + prazo if regra == "outronome" else ""), 0, 0]
    q, pub = pets[Q[0]], {pets[j]["publicacao"] for j in Q}
    if regra == "nome": return base + [q["situacao"], "", q["processo"], q["entrada"], q["publicacao"], "nome|" + q["ato"], 1, int(q["organico"])]
    if regra == "par": return base + [q["situacao"], q["posicao"], q["processo"], q["entrada"], q["publicacao"], f"par{prazo}", 1, int(q["organico"])]
    return base + [q["situacao"], "", "", "", pub.pop() if len(pub) == 1 else "", f"grupo{prazo}", len(Q), int(q["organico"])]


def main(D="dados/"):
    from identidade import Empresas, n
    from blocos_sipeagro_anvisa import fila_anvisa
    L = lambda nome: json.load(open(D + nome, encoding="utf-8")) if os.path.exists(D + nome) else None
    emp, fila = L("anvisa_empresas.json"), L("anvisa_toxicologia_bio.json")
    if not (emp and emp.get("registro")):
        print("a base de empresas da Anvisa ainda não traz as petições de registro; nada a ligar"); return
    pets = peticoes(emp, fila_anvisa(fila, emp))
    U, da_empresa = pedidos_conhecidos(L), cadastro(Empresas(D), pets)
    # 1º, só pelas datas, para medir o acerto da regra contra os nomes publicados
    so_datas = ligar(U, pets, da_empresa)
    doe = L("dou_anvisa_toxicologia.json") or {"itens": []}
    resultado_publicado(pets, doe["itens"])
    # 2º, pelo nome publicado; as petições com nome e os pedidos ligados a elas saem da conta, e o resto vai pelas datas
    nomes = ligar_por_nome(U, pets, da_empresa)
    livres_u, livres_p = [i for i in range(len(U)) if i not in nomes], [j for j, q in enumerate(pets) if not q["nome"]]
    S = [None] * len(U)
    for i, j in nomes.items(): S[i] = ("nome", None, [j], [j])
    # o mesmo pedido pode estar nas duas listas com grafias diferentes; quando a outra é a que só aparece no MAPA, a semelhança ainda interessa
    de_outro = {j for i, j in nomes.items() if U[i]["etapa"] not in ("fmapa", "lista")}
    for i, s in zip(livres_u, ligar([U[i] for i in livres_u], [pets[j] for j in livres_p], da_empresa)):
        S[i] = (s[0], s[1], [livres_p[j] for j in s[2]], [livres_p[j] for j in s[3]])
        if not s[3]:
            q = nome_parecido(U[i], pets, da_empresa, de_outro)
            if q: S[i] = ("outronome", q["nome"] + "|" + q["processo"], [], [])
            elif s[0] == "empresa" and any(da_empresa(U[i], q) for q in pets if q["nome"]): S[i] = ("duvida" if U[i]["datas"] else "data", None, [], [])
    # prova da regra: produto já registrado tem de cair em petição aprovada antes do registro
    prova = {"par": [0, 0], "grupo": [0, 0]}; falhas = []
    for u, s in zip(U, so_datas):
        dia = _dia(u["registro"])
        if u["estado"] != "registrado" or not s[2] or not dia: continue
        ok = any(APROVADA.search(pets[j]["situacao"]) and (not pets[j]["publicacao"] or _dia(pets[j]["publicacao"]) <= dia) for j in s[2])
        prova[s[0]][0] += 1; prova[s[0]][1] += ok
        if not ok: falhas.append([u["produto"], u["empresas"][0], u["registro"], *[f'{pets[j]["processo"]} · {pets[j]["situacao"]} {pets[j]["publicacao"]}'.strip() for j in s[2][:3]]])
    # produto que a regra ligou a cada processo da amostra oficial ("" quando ela não ligou nenhum, que também é resposta certa)
    par_de = {pets[s[2][0]]["processo"]: u["produto"] for u, s in zip(U, so_datas) if s[0] == "par"}
    publicados = {**PROVA_OFICIAL, **{q["processo"]: q["nome"] for q in pets if q["ato"]}}   # no pós-registro a marca já pode ser outra: não serve de prova
    oficial = [[p, m, par_de.get(p, "")] for p, m in publicados.items() if any(q["processo"] == p for q in pets)]
    errados = [x for x in oficial if x[2] and not mesmo_nome(x[1], x[2]) and n(x[1]) not in n(x[2])]
    vivos = [(u, s) for u, s in zip(U, S) if u["estado"] in ("andamento", "encerrado", "cancelado")]
    usadas = {pets[j]["processo"] for _, s in zip(U, S) if s[0] in ("nome", "par") for j in s[2]}
    andam = [(u, s) for u, s in vivos if u["estado"] == "andamento"]
    cont = collections.Counter(s[0] for _, s in andam)
    doc = {"filaDe": fila["lidoEm"], "arquivoDe": emp["arquivoDe"], "diarioAte": doe.get("lidoAte", ""),
           "regras": "Primeiro, o nome" + __doc__.split("Primeiro, o nome")[1].split("A regra das datas é posta")[0].rstrip("\n"),
           "resumo": {"emAndamento": len(andam), "ligados": cont["nome"] + cont["par"] + cont["grupo"], "nome": cont["nome"], "par": cont["par"], "grupo": cont["grupo"],
                      "semSituacao": {m: cont[m] for m in MOTIVOS},
                      "situacoes": dict(collections.Counter(pets[s[2][0]]["situacao"] for _, s in andam if s[2]).most_common()),
                      "prova": {**{k: {"registrados": v[0], "coerentes": v[1]} for k, v in prova.items()},
                                "nomeOficial": {"processos": len(oficial), "ligados": sum(bool(x[2]) for x in oficial), "errados": errados}}},
           "colunas": COLUNAS, "pedidos": [linha(u, s, pets) for u, s in vivos],
           # mesmo pedido pelo número do processo no Ibama e no MAPA, para as telas que partem de um deles
           "processos": {p: i for i, (u, _) in enumerate(vivos) for p in (u["ibama"], u["mapa"]) if p},
           "naFilaSemProduto": [[q["processo"], q["empresa"], q["entrada"], q["situacao"]] for q in pets if q["naFila"] and q["processo"] not in usadas],
           "falhasDaProva": falhas}
    json.dump(doc, open(D + "depara_anvisa.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(json.dumps(doc["resumo"], ensure_ascii=False))
    for f in falhas: print("  registro sem petição aprovada antes:", f)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dados/")

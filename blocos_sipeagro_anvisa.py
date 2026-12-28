"""Blocos de inoculantes e biofertilizantes (SIPEAGRO) e da fila toxicológica (Anvisa) da aba Registros.

Antes eram montados à mão; agora saem de dados/sipeagro_produtos_bio.json e dados/anvisa_toxicologia_bio.json a cada
cruzamento. O SIPEAGRO publica o microrganismo no meio da lista de componentes do produto: a separação usa as duas
tabelas abaixo. Componente que não está em nenhuma delas não é adivinhado: vai para `aClassificar`, e o teste de
qualidade avisa. Usado por montar_painel_registros.py.
"""
import collections, re

# gêneros de microrganismos já vistos nos registros do SIPEAGRO
GENEROS = {"Azospirillum", "Bacillus", "Bradyrhizobium", "Claroideoglomus", "Curtobacterium", "Frateuria", "Gluconacetobacter", "Lactobacillus",
           "Lysinibacillus", "Mesorhizobium", "Methylobacterium", "Nitrospirillum", "Pantoea", "Paraburkholderia", "Pochonia", "Priestia",
           "Pseudomonas", "Rhizobium", "Rhizoglomus", "Rhizophagus", "Rhodopseudomonas", "Saccharomyces", "Sinorhizobium", "Sphingobium", "Trichoderma",
           # outros gêneros usados em inoculantes, ainda sem registro lido
           "Azorhizobium", "Azotobacter", "Burkholderia", "Cupriavidus", "Ensifer", "Glomus", "Herbaspirillum", "Paenibacillus", "Penicillium", "Serratia",
           "Streptomyces", "Beauveria", "Metarhizium", "Purpureocillium"}
# grafia do SIPEAGRO -> nome correto
GRAFIA = {"bacilus amyloliquefacies": "Bacillus amyloliquefaciens", "bradyrhizobium elkanni": "Bradyrhizobium elkanii",
          "frauteria aurantia": "Frateuria aurantia"}
# componentes que não são microrganismos (meio de cultura, veículo, nutrientes, aditivos)
COMPONENTES = set("""acetato de zinco|acido acetico|acido borico|acido citrico|acido cloridrico|acido fosforico|acido fosforoso|acido glutâmico|
acido nitrilotriacetico|acidos carboxilicos|acidos humicos|agente acidificante|agente alcalinizante|agente oxidante|agua|alcool polivinilico (pva)|
amilaceos|aminoacido|antiespumante|bagaco de cana|betaina|carbonato de calcio e magnesio|carboximetilcelulose|caulim|cinzas|citrato de sodio|
cloreto de amonio|cloreto de calcio|cloreto de cobalto|cloreto de magnesio|cloreto de manganes|cloreto de niquel|cloreto de potassio|cloreto de sodio|
cloreto de sodio p/ inoculantes|cloreto ferrico|cloreto ferroso|conservante|copolimeros poliacrilamida e acrilatos|dextrose|dispersante|
edta (etilenodiaminotetracetico)|emulsificante|espessante tixotropico|estabilizante|extrato de leveduras|fosfato diamonico (dap)|
fosfato diamonico cristal - dap cristal|fosfato dipotassico p/ inoculantes|fosfato monoamonico (map)|fosfato monopotassico|fosfito de amônio|
fosfito de manganês|fosfito de potassio|glicerina|glicerol p/ inoculantes|goma guar|goma xantana|hidrogenofosfato de diamonio|hidroxido de potassio|
hidroxido de sodio|lecitina|maltodextrina|manitol|molibdato de amonio|molibdato de sodio|nitrato de calcio|nitrato de manganes|nitrato de potassio|
oleos minerais e ou vegetais|oleos vegetais|oxido de magnesio|peptona bacteriológica|poliflavonoides|polietilenoglicol|polimeros vegetais|poliois|
polissacarideos|polivinilpirrolidona|propilenoglicol|proteinas hidrolizadas|quelato de ferro|quelato de manganes|
residuo de fermentacao de glutamato monossodico|sacarideos|silica|silicato de magnesio|sorbato de potassio|sorbitol|substancias humicas|
sulfato de amonio|sulfato de cobre|sulfato de magnesio|sulfato de manganes|sulfato de manganes monohidratado|sulfato de zinco|sulfato ferrico|
sulfato manganoso|surfactantes anionicos|tensoativo/surfactante|tensoativos anionicos|terra diatomacea|torta vegetal|trealose|turfa|turfa de sphagno|
tween 20|tween 80|ureia|vermiculita|ácidos fúlvicos""".replace("\n", "").split("|"))
# nome científico -> nome comum das culturas mais usadas; as demais ficam com o nome científico
CULTURA = {"ZEA MAYS": "Milho", "GLYCINE MAX": "Soja", "PHASEOLUS VULGARIS": "Feijão", "VIGNA UNGUICULATA": "Feijão-caupi", "ARACHIS HYPOGAEA": "Amendoim",
           "SACCHARUM OFFICINARUM": "Cana-de-açúcar", "MEDICAGO SATIVA": "Alfafa", "PISUM SATIVUM": "Ervilha", "CICER ARIETINUM": "Grão-de-bico",
           "TRITICUM SPP": "Trigo", "GOSSYPIUM HIRSUTUM": "Algodão", "SOLANUM TUBEROSUM": "Batata"}
limpa = lambda t: re.sub(r"\s+", " ", str(t or "")).strip()
frase = lambda t: limpa(t)[:1].upper() + limpa(t)[1:].lower()
ordem = lambda d: "".join(reversed((d or "").split("/"))) if re.match(r"\d{2}/\d{2}/\d{4}$", d or "") else ""


def organismos(lista):
    """Separa os microrganismos dos demais componentes e devolve também o que não está em nenhuma tabela."""
    nomes, fora = [], []
    for t in lista or []:
        k = limpa(t).lower()
        nome = GRAFIA.get(k) or frase(k)
        nome = re.sub(r"\(=bacillus", "(=Bacillus", nome)
        if nome.split(" ")[0] in GENEROS: nomes.append(nome)
        elif k and k not in COMPONENTES: fora.append(k)
    return list(dict.fromkeys(nomes)), fora


cultura = lambda t: CULTURA.get(limpa(t).upper()) or ("Braquiária" if limpa(t).upper().startswith("BRACHIARIA ") else frase(t))
COLUNAS = ["dataRegistro", "empresa", "cnpj", "uf", "municipio", "registro", "categoria", "microrganismos", "estirpe", "garantia", "culturas", "aplicacao",
           "situacao", "natureza", "solicitacao"]
DICIONARIO = [c for c in COLUNAS if c not in ("dataRegistro", "registro", "solicitacao")]   # valores repetidos vão por índice nas partes
NOTA_INO = ("Produtos registrados no MAPA nas categorias inoculante e biofertilizante, com microrganismo, estirpe da coleção oficial, garantia e cultura. "
            "O SIPEAGRO publica só registros concedidos (situação Registrado ou Vencido): não há fila nem posição pública para pedidos de registro de "
            "inoculantes. O painel não traz a marca comercial; o produto é identificado pelo número de registro.")


def _genero(t):
    return t if t in ("—", "Não informado") else " + ".join(sorted({p.strip().split(" ")[0] for p in t.split(";")}))


def _embrapa(produtos, emb):
    """Texto da conferência com o catálogo da Embrapa, refeito com os números de registro das duas listas."""
    if not emb or not emb.get("registros"): return ""
    norma = lambda r: re.sub(r"\s+", "-", limpa(r).upper())
    vigor = {norma(p["registro"]): p for p in produtos if p["categoria"] == "INOCULANTE" and p["situacao"] == "Registrado"}
    todos, lista = {norma(p["registro"]) for p in produtos}, {norma(r["registro"]): r for r in emb["registros"]}
    faltam = sorted((p for r, p in vigor.items() if r not in lista), key=lambda p: ordem(p["dataRegistro"]), reverse=True)
    sobram = [r for k, r in lista.items() if k not in todos]
    mil = lambda n: f"{n:,}".replace(",", ".")
    t = (f"Conferência com o catálogo de inoculantes da Embrapa (ATER+ Digital, lido em {emb['lidoEm'][:10]}): {mil(len(vigor) - len(faltam))} dos {mil(len(vigor))} "
         f"inoculantes com registro em vigor no SIPEAGRO constam também na Embrapa")
    if len(faltam) == 1: t += f"; falta o {faltam[0]['registro']}, registrado em {faltam[0]['dataRegistro']}"
    elif faltam: t += f"; faltam {len(faltam)}, registrados entre {faltam[-1]['dataRegistro']} e {faltam[0]['dataRegistro']}"
    if sobram:
        emp = ", ".join(sorted({limpa(r["empresa"]) for r in sobram})[:3])
        t += f". A Embrapa ainda lista {len(sobram)} registro{'s' if len(sobram) > 1 else ''} que não aparece{'m' if len(sobram) > 1 else ''} no painel do MAPA ({emp})"
    return t.replace("..", ".") + "."


def inoculantes(s, emb=None):
    """Bloco de inoculantes e biofertilizantes. As linhas saem à parte, em `itens`, com os valores repetidos por índice."""
    linhas, fora = [], collections.Counter()
    for p in s["produtos"]:
        org, novo = organismos(p["microrganismos"])
        fora.update(novo)
        # o SIPEAGRO às vezes junta a unidade ao nome ("VITTIA S.A. - SÃO JOAQUIM DA BARRA 01"): sai do nome, porque o município tem campo próprio
        empresa = re.sub(r"\s+-\s+[^-]*\s\d{2}$", "", limpa(p["empresa"]).upper())[:70]
        linhas.append([p["dataRegistro"], empresa, p["cnpj"], p["uf"], p["municipio"], p["registro"], frase(p["categoria"]),
                       "; ".join(org) or ("Não informado" if p["categoria"] == "INOCULANTE" else "—"), p.get("colecao") or "",
                       "; ".join(p["garantias"])[:120], ", ".join(sorted({cultura(c) for c in p["culturas"]})),
                       ", ".join(frase(a) for a in p["aplicacao"]), p["situacao"], frase(p["natureza"]), p["solicitacao"]])
    linhas.sort(key=lambda l: ordem(l[0]), reverse=True)
    vig, C = [l for l in linhas if l[12] == "Registrado"], collections.Counter
    top = lambda it, n: [list(x) for x in C(it).most_common(n)]
    dic = {c: list(dict.fromkeys(l[COLUNAS.index(c)] for l in linhas)) for c in DICIONARIO}
    pos = {c: {v: i for i, v in enumerate(vs)} for c, vs in dic.items()}
    return ({"lidoEm": s["lidoEm"], "fonte": f"MAPA · painel público SIPEAGRO - Fertilizantes (aba Sipeagro - Produtos), lido em {s['lidoEm']}; "
                                             "conferência: Embrapa · ATER+ Digital · catálogo de inoculantes (dados do MAPA)",
             "total": len(linhas), "registrados": len(vig), "vencidos": sum(l[12] == "Vencido" for l in linhas), "porCategoria": top((l[6] for l in vig), 5),
             "empresas": len({l[2][:8] for l in linhas}), "porAno": [list(x) for x in sorted(C(l[0][-4:] for l in linhas if ordem(l[0])).items())],
             "generos": top((_genero(l[7]) for l in vig if l[6] == "Inoculante"), 12), "culturas": top((c for l in vig for c in l[10].split(", ") if c), 10),
             "topEmpresas": top((l[1] for l in vig), 12), "uf": top((l[3] for l in vig), 10), "colunas": COLUNAS, "nota": NOTA_INO,
             "conferencia": _embrapa(s["produtos"], emb), "aClassificar": sorted(fora)},
            {"dic": dic, "itens": [[pos[c][v] if c in pos else v for c, v in zip(COLUNAS, l)] for l in linhas]})


# ------------------------------------------------------------------ Anvisa
FILAS_ANVISA = [("Registro de biológicos", "Biológicos via convencional"), ("Uso aprovado para agricultura orgânica", "Uso Aprovado para Agricultura Orgânica"),
                ("Pós-registro de biológicos", "Toxicológica para pós-Registro"), ("Pós-registro simplificado de biológicos", "simplificada de Pós-Registro")]
NOTA_ANVISA = ("A Anvisa publica a fila de avaliação toxicológica por número de processo, sem empresa nem produto. A empresa vem de outra base aberta da Anvisa, a "
               "Consulta à Situação de Documentos, pelo mesmo processo e expediente; o nome do produto não é informado em nenhuma das duas. A data de entrada é o "
               "início do ciclo atual na fila. Inoculantes e biofertilizantes não passam pela Anvisa: nenhuma linha dos arquivos menciona esses produtos.")
ORGANICOS_ANVISA = "Uso aprovado para agricultura orgânica"   # nome da fila, em FILAS_ANVISA


def fila_anvisa(a, emp):
    """Petições em andamento, na ordem de entrada: fila (nome), processo, situação, entrada, empresa e posição entre as que aguardam análise
    na mesma fila. A posição é calculada: a Anvisa publica as petições em andamento, mas não numera a fila."""
    nome = lambda s: next((n for n, t in FILAS_ANVISA if t.lower() in s.lower()), s)
    L = []
    for p in a["peticoes"]:
        e = (emp or {}).get("peticoes", {}).get(f"{p['processo']}|{p['expediente']}", {})
        L.append({"fila": nome(p["subfila"]), "processo": processo_anvisa(p["processo"]), "expediente": p["expediente"], "situacao": p["situacao"], "dataSituacao": p["dataSituacao"],
                  "entrada": p["entrada"], "hora": (e.get("entrada") or "")[11:], "empresa": e.get("empresa", ""), "assunto": limpa(p["assunto"])})
    L.sort(key=lambda p: (ordem(p["entrada"]), p["hora"], p["expediente"]))
    espera = collections.Counter()
    for p in L:
        if p["situacao"] == "Aguardando análise": espera[p["fila"]] += 1; p["posicao"] = espera[p["fila"]]
    for p in L: p["aguardam"] = espera[p["fila"]]
    return L


def processo_anvisa(p):
    return f"{p[:5]}.{p[5:11]}/{p[11:15]}-{p[15:]}" if re.fullmatch(r"\d{17}", p) else p


def anvisa(a, emp=None):
    """a: dados/anvisa_toxicologia_bio.json; emp: dados/anvisa_empresas.json (empresa de cada petição)."""
    ult, ano = a["ultimoMes"], a["ultimoMes"][:4]
    filas = []
    for nome, trecho in FILAS_ANVISA:
        sub = [k for k in a["subfilasBio"] if trecho.lower() in k.lower()]
        if len(sub) != 1: raise ValueError(f"subfila da Anvisa não encontrada ou repetida: {nome} ({len(sub)})")
        S = sorted((x for x in a["serie"][sub[0]] if x["ANO_MES"] <= ult), key=lambda x: x["ANO_MES"])
        inteiro = lambda v: int(float(str(v).replace(",", "."))) if str(v or "").strip() else 0
        fim = S[-1]
        filas.append({"nome": nome, "codigo": sub[0].split(" - ")[0], "fimMes": inteiro(fim["TAMANHO_FILA_FIM_MES"]),
                      "tempoMedio": round(float(str(fim["TEMPO_MEDIO_FILA"]).replace(",", "."))) if str(fim["TEMPO_MEDIO_FILA"] or "").strip() else None,
                      "ano": ano, "entradas2026": sum(inteiro(x["QTD_ENTRADA_FILA"]) for x in S if x["ANO_MES"][:4] == ano),
                      "saidas2026": sum(inteiro(x["QTD_SAIDA_FILA"]) for x in S if x["ANO_MES"][:4] == ano),
                      "serie": [[f'{x["ANO_MES"][4:]}/{x["ANO_MES"][2:4]}', inteiro(x["TAMANHO_FILA_FIM_MES"])] for x in S[-12:]]})
    linhas = [[p["entrada"], p["processo"], p["fila"], p["assunto"][:110], p["situacao"], p["dataSituacao"], p["empresa"]] for p in fila_anvisa(a, emp)]
    if any(a.get("mencoesInoculante", {}).values()): nota = NOTA_ANVISA.split(" Inoculantes e biofertilizantes")[0]
    else: nota = NOTA_ANVISA
    fonte = f"{a['fonte']}, lido em {a['lidoEm']}" + (f"; empresa: Consulta à Situação de Documentos, arquivo de {emp['arquivoDe']}" if emp else "")
    return {"lidoEm": a["lidoEm"], "ultimoMes": f"{ult[4:]}/{ano}", "ano": ano, "fonte": fonte, "filas": filas,
            "situacao": [list(x) for x in collections.Counter(p["situacao"] for p in a["peticoes"]).most_common()], "total": len(linhas),
            "colunas": ["entrada", "processo", "fila", "assunto", "situacao", "dataSituacao", "empresa"], "linhas": linhas, "nota": nota}

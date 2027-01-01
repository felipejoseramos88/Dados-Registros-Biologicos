"""Resumo da planilha oficial de registros concedidos do MAPA, para o quadro "Planilha oficial do MAPA" da aba Registros.

Lê a planilha inteira, linha a linha (todas as abas de ano, de 2000 ao ano atual), e grava dados/mapa_registros_resumo.json
com o bloco pronto: totais por ano, meses, grupos, espécies, empresas, tempos e últimos registros. Substitui a leitura
por amostra (cerca de 85% das linhas) feita antes por um site intermediário. Chamado por coleta_mapa.py quando a planilha muda.
"""
import collections, io, re, statistics
from identidade import _ascii, ordem

NOTA = ("Inoculantes (Bradyrhizobium, Azospirillum) não aparecem nesta base: são registrados como insumos de nutrição no SIPEAGRO, "
        "não como defensivos no Agrofit.")
limpa = lambda t: re.sub(r"\s+", " ", str(t if t is not None else "")).strip()
# a planilha às vezes corta o nome da empresa na primeira palavra; o nome completo vem do titular do mesmo registro no Agrofit
APELIDO = {"Total": "Total Biotecnologia", "Nova": "Nova do Brasil", "Companhia": "Nitro Química", "Companhia Nitro": "Nitro Química",
           "Indústria de Fertilizantes": "Macrobio"}
# grupo do quadro (primeira regra que casar) e nome curto usado na lista de últimos registros
GRUPOS = [("Fungos entomopatogênicos e nematófagos", "Fungos entomopatogênicos", r"beauveria|metarhizium|metharizium|cordyceps|isaria|purpureocill?ium|paecilomyces|pochonia|akanthomyces|lecanicillium"),
          ("Trichoderma", "Trichoderma", r"trichoderma|tricoderma"),
          ("Bactérias (Bacillus e outras)", "Bactérias", r"bacillus|priestia|pseudomonas|burkholderia|chromobacterium|streptomyces|pasteuria|serratia|lysobacter|rhizobium"),
          ("Macrobiológicos", "Macrobiológicos", r"trichogramma|tetras?tichus|cotesia|neoseiulus|phytoseiulus|stratiolaelaps|amblyseius|anisopteromalus|palmistichus|chrysoperla|telenomus|trissolcus|orius|euborellia|cryptolaemus|ageniaspis|catolaccus|ooencyrtus|steinernema|heterorhabditis|doru\b|habrobracon"),
          ("Vírus", "Vírus", r"v[ií]rus|nucleopoliedro|granulo"),
          ("Semioquímicos", "Semioquímicos", r"feromon|semioqu|acetato de|\(z\)|\(e\)|dodecen|tetradecen|hexadecen|octadecen|rincoforol|sordidin|gossyplure"),
          ("Extratos e bioquímicos", "Extratos e bioquímicos", r"extrato|oleo|azadirac|laminar|cerevisane|acido|terpen|citral|eugenol|matrin|sofora|melaleuca|quitosana|peptid|proteina|harpin|saponin|ascarosid|jasmon|giberel")]


# espécie escrita com erro na fonte -> grafia correta (só erro de digitação; sinônimo científico fica como a fonte escreve)
GRAFIAS = {"Metharizium anisopliae": "Metarhizium anisopliae", "Metarhizum anisopliae": "Metarhizium anisopliae", "Metharizium rileyi": "Metarhizium rileyi",
           "Metarhizium riley": "Metarhizium rileyi", "Bacillus subtillis": "Bacillus subtilis", "Bacillus licheniformes": "Bacillus licheniformis",
           "Bacillus thutingiensis": "Bacillus thuringiensis", "Purpureocilium lilacinum": "Purpureocillium lilacinum",
           "Trichogramma pretiosium": "Trichogramma pretiosum", "Tetratichus howard": "Tetrastichus howardi", "Tetrastichus howard": "Tetrastichus howardi"}


def _grupo(ing):
    t = _ascii(ing).lower()
    return next(((g, c) for g, c, rx in GRUPOS if re.search(rx, t)), ("Outros", "Outros"))


def _especies(ing):
    """Espécies citadas no ingrediente ('Beauveria bassiana, isolado IBCB 66; Metarhizium anisopliae, isolado ...')."""
    achadas = re.findall(r"\b([A-Z][a-z]{4,}) ((?:var\.? )?[a-z]{4,})\b", limpa(ing))
    fora = {"isolado", "cepa", "linhagem", "extrato", "acido", "oleo", "virus", "raca", "para", "com"}
    return list(dict.fromkeys(GRAFIAS.get(f"{g} {e}", f"{g} {e}") for g, e in achadas if _ascii(e).lower() not in fora and _grupo(g + " " + e)[0] not in ("Outros", "Extratos e bioquímicos", "Semioquímicos")))


def _agente_curto(ing, lim=62):
    """Agente em uma linha: 'Bacillus licheniformis + B. subtilis'; com um agente só, vai também a cepa ('Beauveria bassiana IBCB 66')."""
    partes, nomes, genero, vistos = [limpa(p) for p in re.split(r";|\s\+\s", limpa(ing)) if limpa(p)], [], "", set()
    for p in partes:
        m = re.match(r"([A-Z][a-z]{4,}) (?:\([^)]*\) )?([a-z]{4,})\b", p)
        if not m: nomes.append(p); continue
        if m.groups() in vistos: continue
        vistos.add(m.groups())
        nome = f"{m.group(1)[0]}. {m.group(2)}" if m.group(1) == genero else f"{m.group(1)} {m.group(2)}"
        genero = m.group(1)
        cepa = re.search(r"(?:isolado|cepa|linhagem)s?\s+(.+)$|\s([A-Z]{2,}[\w./-]*(?: [\w./-]*\d[\w./-]*)?)$", p, flags=re.I if re.search("isolado|cepa|linhagem", p, re.I) else 0)
        c = re.sub(r"^(?:isolado|cepa|linhagem)s?\s+", "", limpa(next((x for x in (cepa.groups() if cepa else ()) if x), "")), flags=re.I)
        nomes.append(nome + (f" {c}" if c and len(partes) == 1 and len(c) <= 18 else ""))
    nomes = list(dict.fromkeys(nomes)); t = " + ".join(nomes)
    if len(t) > lim and len(nomes) > 1: t = f"{nomes[0]} + {len(nomes) - 1} componente{'s' if len(nomes) > 2 else ''}"
    return t if len(t) <= lim + 12 else t[:lim].rsplit(" ", 1)[0] + "…"


def produto_tecnico(tipo):
    """PT, PTN, PTE e pré-mistura são produtos técnicos; PF, PFN, PF/PTE, Bio e Bio/Org são formulados (soma da aba Resumo da planilha)."""
    return bool(re.match(r"PT|pr[ée][- ]?mistura", limpa(tipo), re.I))


def totais_do_mapa(wb):
    """Os totais por ano que o próprio MAPA escreve na aba Resumo da planilha, para conferir a leitura linha a linha."""
    ws = next((w for w in wb.worksheets if w.title.strip().lower() == "resumo"), None)
    anos, out = [], {}
    for row in (ws.iter_rows(values_only=True) if ws else ()):
        cel = [limpa(c) for c in row]
        if sum(bool(re.fullmatch(r"20\d{2}", c)) for c in cel) >= 10: anos = cel
        rot = next((c for c in cel if c), "").lower()
        nome = "total" if rot.startswith("total geral de registros") else "bio" if rot.startswith("total de produtos formulados de baixo risco") else \
            "tecnicos" if rot.startswith("total produtos técnicos") else ""
        if anos and nome: out[nome] = {a: int(float(v)) for a, v in zip(anos, cel) if re.fullmatch(r"20\d{2}", a) and re.fullmatch(r"\d+(\.\d+)?", v)}
    return out


def montar(b, regs, hoje):
    """b: bytes da planilha; regs: saída de registros_concedidos() (só biológicos)."""
    import openpyxl   # só a coleta do MAPA lê a planilha; o cruzamento usa as outras funções deste arquivo, sem instalar nada
    wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True)
    total, classe, tempos = collections.Counter(), collections.Counter(), collections.defaultdict(list)
    for ws in wb.worksheets:
        m = re.match(r"^((?:19|20)\d{2})", ws.title.strip())
        if not m: continue
        cab = None
        for row in ws.iter_rows(values_only=True):
            cel = [limpa(c) for c in row]
            if cab is None:
                if any(c.startswith("Nº Registro") for c in cel): cab = {c.lower(): i for i, c in enumerate(cel) if c}
                continue
            g = lambda nome: next((cel[i] for k, i in cab.items() if k.startswith(nome) and i < len(cel)), "")
            if not g("nº registro") or not g("tipo") or re.search("anulad", g("tipo") + g("data de aprova"), re.I): continue
            k = (m.group(1), "pt" if produto_tecnico(g("tipo")) else "pf")
            total[m.group(1)] += 1; classe[k] += 1
            if re.fullmatch(r"\d+(\.0)?", g("tempo total")): tempos[k].append(int(float(g("tempo total"))))
    P, ano = regs["produtos"], max(total)
    ant = str(int(ano) - 1)
    de = lambda a: [p for p in P if p["aba"][:4] == a]
    tipo = lambda L: {"bio": sum(p["tipo"].lower() == "bio" for p in L), "bioOrg": sum(p["tipo"].lower() == "bio/org" for p in L)}
    mes = lambda a: [sum(p["aprovacao"][3:5] == f"{i:02d}" for p in de(a)) for i in range(1, 13)]
    ult = max((int(p["aprovacao"][3:5]) for p in de(ano) if ordem(p["aprovacao"])), default=1)
    grupos = {g: [0, 0, 0] for g, _, _ in GRUPOS} | {"Outros": [0, 0, 0]}
    for i, a in enumerate((str(int(ano) - 2), ant, ano)):
        for p in de(a): grupos[_grupo(p["ingrediente"])[0]][i] += 1
    rec = de(ant) + de(ano)
    sem_forma = lambda e: re.sub(r"\s+(ltda|s\.?/?a\.?|eireli)\b.*$", "", limpa(e), flags=re.I).strip(" .,-")
    emp = lambda e: APELIDO.get(sem_forma(e), re.sub(r"\(\w+\)$", "", sem_forma(e)).strip())
    dias = lambda L: [int(p["dias"]) for p in L if str(p["dias"]).isdigit()]
    media = lambda *ks: round(statistics.mean(x for k in ks for x in tempos[k])) if any(tempos[k] for k in ks) else None
    anos = [a for a in sorted(total) if int(a) >= 2014]
    return {
        "arquivo": regs["arquivo"], "atualizadoEm": regs["arquivoDe"], "lidoEm": hoje, "ultimoRegistro": regs["ultimoRegistro"],
        "bioAno": [[int(a), len(de(a))] for a in anos], "totalAno": [[int(a), total[a]] for a in anos],
        f"bio{ano}": {"ate": regs["arquivoDe"], **tipo(de(ano)), "total": len(de(ano)), "pf": classe[ano, "pf"], "pt": classe[ano, "pt"]},
        f"bio{ant}": tipo(de(ant)), f"mes{ant}": mes(ant), f"mes{ano}": mes(ano)[:ult],
        "linhasLidas": {a: len(de(a)) for a in (str(int(ano) - 2), ant, ano)},
        "grupos": [[g, *v] for g, v in grupos.items()],
        "especies": [list(x) for x in collections.Counter(e for p in rec for e in _especies(p["ingrediente"])).most_common(9)],
        "empresas": [list(x) for x in collections.Counter(emp(p["empresa"]) for p in rec).most_common(11)],
        "diasBio": [[int(a), round(statistics.median(dias(de(a))))] for a in anos if dias(de(a))],
        "diasGeral": [x for x in ([f"{ant}, todos os registros", media((ant, "pf"), (ant, "pt"))],
                                  [f"{ano}, produtos formulados", media((ano, "pf"))], [f"{ano}, produtos técnicos", media((ano, "pt"))]) if x[1] is not None],
        "diasTodos": {a: media((a, "pf"), (a, "pt")) for a in (ant, ano)}, "totaisDoMapa": totais_do_mapa(wb),
        "beauveria": sum("beauveria" in _ascii(p["ingrediente"]).lower() for p in P if p["aba"][:4] >= "2022"),
        "metarhizium": sum("metarhizium" in _ascii(p["ingrediente"]).lower() for p in P if p["aba"][:4] >= "2022"),
        "recentes": [[p["aprovacao"], p["tipo"], f"{p['marca']} · {_agente_curto(p['ingrediente'])}", emp(p["empresa"]), _grupo(p["ingrediente"])[1]]
                     for p in sorted(de(ano), key=lambda p: ordem(p["aprovacao"]), reverse=True)[:12]],
        "notaInoc": NOTA,
        "fonte": f"MAPA · Registros concedidos 2000–{ano}, planilha atualizada em {regs['arquivoDe']} · lida por inteiro em {hoje}",
    }

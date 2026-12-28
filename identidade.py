"""Regras de identidade usadas em mais de uma etapa: agentes biológicos, nome de produto, empresa e ano do processo.

Fica num lugar só para o leitor do Diário Oficial, a fila consolidada, o de-para e o recorte da plataforma
reconhecerem o mesmo agente e o mesmo pedido do mesmo jeito.
"""
import json, os, re, unicodedata

# ------------------------------------------------------------------ agentes biológicos
# Gêneros de microrganismos e macrorganismos e termos que identificam um agente biológico. Todos já apareceram em
# registro ou pedido de biológico publicado pelo MAPA (planilha de registros, filas da CGAA, Agrofit ou Diário Oficial).
AGENTES = (r"Bacillus|Priestia|Paenibacillus|Lysinibacillus|Brevibacillus|Pasteuria|Trichoderma|Tricoderma|Beauv[eé]ria|"
           r"Metarhizium|Metharizium|Cordyceps|Isaria|Purpureocill?ium|Pochonia|Paecilomyces|Pseudomonas|Streptomyces|Clonostachys|"
           r"Chromobacterium|Burkholderia|Saccharomyces|Hirsutel[lI]a|Lecanicillium|Akanthomyces|Talaromyces|Aspergill?us flavus|"
           r"baculov|v[íi]rus|granulov|nucleopoliedrov|NPV\b|Trichogramma|Telenomus|Trissolcus|Cotesia|Neoseiulus|Phytoseiulus|"
           r"Stratiolaelaps|Orius|Palmistichus|Tetrastichus|Tetratichus|Trichospilus|Ageniaspis|Amblyseius|Anisopteromalus|"
           r"Catolaccus|Chrysoperla|Cryptolaemus|Diachasmimorpha|Habrobracon|Neochrysocharis|Ooencyrtus|Euborellia|Deladenus|"
           r"Steinernema|Heterorhabditis|Azadira[ck]hta|Melaleuca|Quillaja|Reynoutria|Swinglea|Chenopodium|Willaertia")
AGENTE = re.compile(AGENTES, re.I)
EXTRATO = re.compile(r"extrato d|[óo]leo (?:essencial )?de|ferom[oô]n", re.I)

GENEROS = [("Beauveria", r"beauveria"), ("Metarhizium", r"metarhizium|metharizium"), ("Trichoderma", r"trichoderma|tricoderma"),
           ("Bacillus", r"bacillus|priestia|paenibacillus"), ("Cordyceps / Isaria", r"cordyceps|isaria"),
           ("Pseudomonas", r"pseudomonas"), ("Purpureocillium / Paecilomyces", r"purpureocill?ium|paecilomyces|pochonia"),
           ("Vírus", r"v[ií]rus|nucleopoliedrov|granulov|baculov"),
           ("Macrobiológicos", r"trichogramma|tetrastichus|cotesia|neoseiulus|phytoseiulus|stratiolaelaps|amblyseius|"
                               r"anisopteromalus|palmistichus|tetratichus|chrysoperla|telenomus|orius|euborellia|cryptolaemus|ageniaspis|"
                               r"steinernema|heterorhabditis")]


# letras de outros alfabetos com a mesma forma, que aparecem na planilha do MAPA (ex.: "TRIХМА" com Х, М e А cirílicos)
_PARECIDAS = str.maketrans("АВЕКМНОРСТХУавекмнорстху", "ABEKMHOPCTXYabekmhopctxy")


def _ascii(t):
    return unicodedata.normalize("NFKD", (t or "").translate(_PARECIDAS)).encode("ascii", "ignore").decode()


def grupo(ing):
    """Grupo do agente a partir do nome do ingrediente (mesma tabela da página)."""
    t = _ascii(ing).lower()
    achados = [g for g, rx in GENEROS if re.search(rx, t)]
    if len(achados) > 1: return "Combinação de agentes"
    if achados: return achados[0]
    return "Extratos e outros" if t.strip() else ""


# ------------------------------------------------------------------ textos, datas e processos
def n(t):
    return re.sub(r"[^a-z0-9]", "", _ascii(t).lower())


def toks(t):
    return [x for x in re.split(r"[^a-z0-9]+", _ascii(t).lower()) if x]


def ordem(d):
    """dd/mm/aaaa -> aaaammdd (para comparar datas)."""
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", d or "")
    return f"{m.group(3)}{m.group(2)}{m.group(1)}" if m else ""


PROC = re.compile(r"(\d{2}\s?\d{3})\s?\.\s?(\d{6})\s?/\s?(\d{4})\s?-\s?(\d{2})")


def processos(t):
    """Números de processo de um texto, já no formato 00000.000000/0000-00."""
    return list(dict.fromkeys(f"{re.sub(chr(32), '', a)}.{b}/{c}-{d}" for a, b, c, d in PROC.findall(t or "")))


def ano_processo(p):
    m = PROC.search(p or "")
    return int(m.group(3)) if m else None


# ------------------------------------------------------------------ empresas (cadastro por raiz de CNPJ)
# Nomes publicados com CNPJ no Diário Oficial e no SIPEAGRO e, quando disponível, razão social e nomes fantasia do
# cadastro aberto da Receita Federal (coleta_cnpj.py).
STOP = set("ltda ltd sa s a eireli me epp industria comercio de do da dos das e em produtos produto inc co corp limited holding".split())


def tokset(t):
    return {x for x in toks(t) if x not in STOP and len(x) >= 2}


class Empresas:
    def __init__(self, dados="dados/"):
        self.alias, self._cache = [], {}   # (raiz, tokens, nome normalizado)
        def ler(nome):
            return json.load(open(dados + nome, encoding="utf-8")) if os.path.exists(dados + nome) else {}
        vis, rec = ler("cnpj_vistos.json").get("empresas", {}), ler("cnpj_receita.json").get("empresas", {})
        for raiz in sorted(set(vis) | set(rec)):
            nomes = [x["nome"] for x in vis.get(raiz, [])]
            if raiz in rec: nomes += [rec[raiz].get("razao", "")] + rec[raiz].get("fantasias", [])
            for nm in nomes:
                if tokset(nm): self.alias.append((raiz, tokset(nm), n(nm)))

    def resolver(self, nome):
        """Raiz de CNPJ de um nome de empresa: nome idêntico a um nome do cadastro, ou todas as palavras do nome
        contidas nos nomes de uma única empresa do cadastro. Sem resposta única, não resolve."""
        if nome in self._cache: return self._cache[nome]
        nn, ts, res = n(nome), tokset(nome), None
        if ts:
            ex = {a[0] for a in self.alias if a[2] == nn}
            if len(ex) == 1: res = ex.pop()
            else:
                sub = {a[0] for a in self.alias if ts <= a[1]}
                if len(sub) == 1: res = sub.pop()
        self._cache[nome] = res
        return res

    def tokens(self, emp):
        """Palavras do nome da empresa e de todos os nomes dela no cadastro. "S" e "A", de "S.A.", ficam de fora: são também
        o fim do nome de vários produtos ('EASY SPIR A', 'DEF-MIC-089-24-A')."""
        r, t = self.resolver(emp), set(toks(emp)) - {"s", "a", "sa", "ltda"}
        if r:
            for a in self.alias:
                if a[0] == r: t |= a[1]
        return t

    def mesma(self, a, b):
        """Mesma empresa: mesma raiz de CNPJ quando os dois nomes se resolvem no cadastro; sem isso, um nome
        normalizado começa pelo outro (mínimo de 4 letras) ou os dois são idênticos."""
        ra, rb = self.resolver(a), self.resolver(b)
        if ra and rb: return ra == rb
        a, b = n(a), n(b)
        if len(a) >= 2 and a == b: return True
        if len(a) < 4 or len(b) < 4: return False
        return a.startswith(b) or b.startswith(a)

    # -------------------------------------------------------------- nome do produto
    def nome_produto(self, prod, emp):
        """Nome normalizado, sem o sufixo com palavras do nome da empresa ('BT 03 BEM DA' / 'BEM DA TERRA' -> bt03)."""
        tk, te = toks(prod), self.tokens(emp)
        while len(tk) > 1 and tk[-1] in te:
            tk.pop()
        return "".join(tk)

    def marcas(self, texto, emp):
        """Conjunto de nomes normalizados das marcas de um campo ('A; B', 'A, B', 'A / B')."""
        nomes = {x for x in (self.nome_produto(m, emp) for m in separar_marcas(texto)) if x}
        # nome da empresa na frente da marca ("BioCAZ Aderia" / "Aderia"): vale também a marca sem ele
        te = self.tokens(emp) - GENERICAS_MARCA
        for m in separar_marcas(texto):
            tk = toks(m)
            while len(tk) > 1 and tk[0] in te: tk.pop(0)
            curta = self.nome_produto(" ".join(tk), emp)
            if len(curta) >= 4 and not curta.isdigit(): nomes.add(curta)
        return nomes


# palavras comuns em nome de empresa que também abrem nome de produto: não contam como "nome da empresa na frente da marca"
GENERICAS_MARCA = set("bio agro bioagro agri tec control protect mix max plus soil green total nova nutri super".split())


def separar_marcas(texto):
    """Separa as marcas de um campo. A barra só separa quando os dois lados têm nome próprio (3 letras ou mais):
    'MByo DUO/RNBio DUO' são duas marcas; 'NM 02/23' é uma."""
    out = []
    for m in re.split(r"[,;]", texto or ""):
        lados = m.split("/")
        if len(lados) > 1 and all(len(re.sub(r"[^A-Za-zÀ-ÿ]", "", x)) >= 3 for x in lados): out += lados
        else: out.append(m)
    return [m.strip() for m in out if m.strip()]

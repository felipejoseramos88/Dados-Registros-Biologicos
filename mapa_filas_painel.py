"""Monta o bloco mapaFilas da aba Registros a partir de dados/mapa_filas_cgaa.json."""
import json, re, unicodedata

def _n(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()

def grupo(ing):
    t = _n(ing)
    b, m = "beauveria" in t, "metarhizium" in t
    if b and m: return "Beauveria+Metarhizium"
    if b: return "Beauveria"
    if m: return "Metarhizium"
    if "trichoderma" in t: return "Trichoderma"
    if "bacillus" in t: return "Bacillus"
    if "cordyceps" in t or "isaria" in t: return "Cordyceps"
    if "purpureocillium" in t or "pochonia" in t or "paecilomyces" in t: return "Purpureocillium/Pochonia"
    if "virus" in t or "nucleopoliedrovirus" in t or "granulovirus" in t: return "Baculovírus"
    if re.search(r"trichogramma|tetrastichus|cotesia|neoseiulus|phytoseiulus|stratiolaelaps|amblyseius|anisopteromalus|palmistichus|chrysoperla|telenomus|orius|euborellia|cryptolaemus|ageniaspis|macrobiol", t):
        return "Macrobiológico"
    return "Outros"

def ano(proc):
    m = re.search(r"/(\d{4})", proc or "")
    return int(m.group(1)) if m else None

def mapa_filas(R):
    it = R.get("itens") or []
    col = ["Fila", "Em análise", "EPA emitido", "Em exigência"]
    ordem = ["Bioinsumos", "Orgânicos", "Pós-registro Bioinsumos", "Pós-registro Orgânicos", "Pós-registro Inclusão de Alvo"]
    resumo = []
    for fila, r in sorted((R.get("resumo") or {}).items(), key=lambda kv: ordem.index(kv[0]) if kv[0] in ordem else 99):
        st = r.get("status", {})
        resumo.append([fila, r.get("total", 0)] + [st.get(c, 0) for c in col])
    def grupos(fila, cols):
        g = {}
        for x in it:
            if x["fila"] != fila or x["status"] not in cols: continue
            k = grupo(x.get("ingrediente"))
            g.setdefault(k, [0] * len(cols))[cols.index(x["status"])] += 1
        return sorted(([k] + v for k, v in g.items()), key=lambda r: (r[0] == "Outros" and fila == "Orgânicos", -sum(r[1:])))
    org = sorted((x for x in it if x["fila"] == "Orgânicos" and x["status"] == "Fila"),
                 key=lambda x: int(x["posicao"]) if str(x.get("posicao", "")).isdigit() else 9999)
    def emp(e):
        return re.sub(r"\s+(LTDA\.?|LTD|S\.?A\.?|S/A|EIRELI|ME)\s*$", "", (e or "").strip(), flags=re.I).strip()
    fila_org = [[i + 1, emp(x["empresa"]), x["processo"], x["marca"], re.sub(r",\s*isolado\s*", " ", x.get("ingrediente") or "")] for i, x in enumerate(org)]
    bio_f = [x for x in it if x["fila"] == "Bioinsumos" and x["status"] == "Fila"]
    bio_a = [x for x in it if x["fila"] == "Bioinsumos" and x["status"] == "Em análise"]
    a_atual = max([ano(x["processo"]) or 0 for x in it] or [0])
    nf = sum(1 for x in bio_f if ano(x["processo"]) == a_atual)
    nf1 = sum(1 for x in bio_f if ano(x["processo"]) == a_atual - 1)
    na1 = sum(1 for x in bio_a if ano(x["processo"]) == a_atual - 1)
    no = sum(1 for x in org if ano(x["processo"]) == a_atual)
    nota = (f"Na fila de bioinsumos, {nf} dos {len(bio_f)} pedidos aguardando distribuição foram protocolados em {a_atual} "
            f"e {nf1} em {a_atual - 1}; dos {len(bio_a)} em análise, {na1} são de {a_atual - 1}. "
            f"Na fila de orgânicos, {no} dos {len(org)} pedidos aguardando são de {a_atual}. Situações conforme publicadas pelo MAPA.")
    return {"atualizadoEm": R.get("atualizadoEm"), "lidoEm": R.get("lidoEm"), "conferidoEm": R.get("conferidoEm"),
            "fonte": "MAPA · Filas conjuntas CGAA/MAPA (planilha pública em gov.br/agricultura, filas de registro de agrotóxicos)",
            "resumo": resumo, "gruposBio": grupos("Bioinsumos", ["Fila", "Em análise", "EPA emitido"]),
            "gruposOrg": grupos("Orgânicos", col), "filaOrganicos": fila_org, "nota": nota}

if __name__ == "__main__":
    import sys
    print(json.dumps(mapa_filas(json.load(open(sys.argv[1], encoding="utf-8"))), ensure_ascii=False)[:3000])

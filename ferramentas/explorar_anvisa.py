"""Exploração (só leitura) dos dados abertos de toxicologia da Anvisa: colunas, contagens, biológicos e menções a inoculantes."""
import csv, io, json, re, collections, urllib.request
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
ARQS = ["FILA_ANALISE_TOXICOLOGIA.csv", "CICLO_ANALISE_PETICOES_ANDAMENTO_TOXICOLOGIA.CSV", "CONSULTA_SITUACAO_FILA.csv"]
BIO = re.compile(r"biol[oó]g|microb|bacil|trichoderma|beauveria|metarhiz|baculov|bact[eé]ria|fung|semioq|feromon|extrato|isaria|cordyceps|pseudomonas|streptomyc|azospiril|bradyrhiz|rhizob|inocul", re.I)
INO = re.compile(r"inocul|azospiril|nitrospiril|bradyrhiz|rhizob|fixa[cç][aã]o biol", re.I)
out = {}
for a in ARQS:
    r = {}
    try:
        raw = urllib.request.urlopen(urllib.request.Request("https://dados.anvisa.gov.br/dados/" + a, headers=UA), timeout=180).read()
        txt = None
        for enc in ("utf-8-sig", "latin-1"):
            try: txt = raw.decode(enc); break
            except UnicodeDecodeError: pass
        sep = ";" if txt[:2000].count(";") > txt[:2000].count(",") else ","
        rows = list(csv.reader(io.StringIO(txt), delimiter=sep))
        cab, dados = rows[0], rows[1:]
        r.update(bytes=len(raw), linhas=len(dados), colunas=cab, amostra=dados[:4])
        r["distintos"] = {c: collections.Counter(x[i] for x in dados if i < len(x)).most_common(25)
                          for i, c in enumerate(cab) if len({x[i] for x in dados if i < len(x)}) <= 60}
        bio = [x for x in dados if BIO.search(" ".join(x))]
        ino = [x for x in dados if INO.search(" ".join(x))]
        r.update(biologicos=len(bio), biologicosAmostra=bio[:40], inoculantes=len(ino), inoculantesAmostra=ino[:40])
    except Exception as e:
        r["erro"] = str(e)[:200]
    out[a] = r
print("RESULTADO_JSON_INICIO"); print(json.dumps(out, ensure_ascii=False, indent=1)); print("RESULTADO_JSON_FIM")

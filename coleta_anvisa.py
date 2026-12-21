"""Coleta (só leitura) dos dados abertos de toxicologia da Anvisa, recortando as filas de produtos biológicos e orgânicos.
Saída: dados/anvisa_toxicologia_bio.json"""
import csv, io, json, re, collections, datetime as dt, urllib.request
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
BIO = re.compile(r"biol[oó]g|org[aâ]nic|semioq", re.I)
INO = re.compile(r"inocul|azospiril|nitrospiril|bradyrhiz|rhizob|fixa[cç][aã]o biol", re.I)
def ler(nome):
    raw = urllib.request.urlopen(urllib.request.Request("https://dados.anvisa.gov.br/dados/" + nome, headers=UA), timeout=180).read()
    for enc in ("utf-8-sig", "latin-1"):
        try: txt = raw.decode(enc); break
        except UnicodeDecodeError: pass
    sep = ";" if txt[:2000].count(";") > txt[:2000].count(",") else ","
    rows = list(csv.reader(io.StringIO(txt), delimiter=sep)); cab = rows[0]
    return [dict(zip(cab, r)) for r in rows[1:]]
fila = ler("FILA_ANALISE_TOXICOLOGIA.csv")
ciclo = ler("CICLO_ANALISE_PETICOES_ANDAMENTO_TOXICOLOGIA.CSV")
subfilas = sorted({r["SUBFILA"] for r in fila})
bio_sub = [s for s in subfilas if BIO.search(s)]
meses = sorted({r["ANO_MES"] for r in fila})
serie = collections.defaultdict(list)
for r in fila:
    if r["SUBFILA"] in bio_sub:
        serie[r["SUBFILA"]].append({k: r[k] for k in ("ANO_MES", "FILA", "TAMANHO_FILA_INICIO_MES", "TAMANHO_FILA_FIM_MES", "QTD_ENTRADA_FILA", "QTD_SAIDA_FILA", "TEMPO_MEDIO_FILA")})
for s in serie: serie[s].sort(key=lambda x: x["ANO_MES"])
cb = [r for r in ciclo if BIO.search(r["DESC_SUB_FILA_LISTA_ANALISE"] + " " + r["DESC_ASSUNTO_PETICAO"])]
proc = {}
for r in cb:
    k = r["NUM_PROCESSO_PETICAO"] + "|" + r["NUM_EXPEDIENTE_PETICAO"]
    p = proc.setdefault(k, {"processo": r["NUM_PROCESSO_PETICAO"], "expediente": r["NUM_EXPEDIENTE_PETICAO"], "assunto": r["DESC_ASSUNTO_PETICAO"],
        "subfila": r["DESC_SUB_FILA_LISTA_ANALISE"], "situacao": r["DESC_SITUACAO_ATUAL_PETICAO"], "dataSituacao": r["DATA_SITUACAO_ATUAL_PETICAO"][:10],
        "fila": r["DESC_FILA_ANALISE"], "etapas": []})
    if r["DESC_GRUPO_ETAPA_CICLO_ANALISE"] != "Todos":
        p["etapas"].append([r["DESC_GRUPO_ETAPA_CICLO_ANALISE"], r["DATA_INI_OCORRENCIA_GRP_ETAPA"][:10], r["DATA_FIM_OCORRENCIA_GRP_ETAPA"][:10]])
    else:
        p["entrada"] = r["DATA_INI_OCORRENCIA_GRP_ETAPA"][:10]
agora = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
out = {"fonte": "Anvisa · dados abertos de toxicologia (FILA_ANALISE_TOXICOLOGIA e CICLO_ANALISE_PETICOES_ANDAMENTO_TOXICOLOGIA)",
       "url": "https://dados.anvisa.gov.br/dados/", "lidoEm": agora.strftime("%d/%m/%Y %Hh%M"), "ultimoMes": meses[-1],
       "subfilas": subfilas, "subfilasBio": bio_sub, "serie": serie, "peticoes": list(proc.values()),
       "mencoesInoculante": {"fila": sum(1 for r in fila if INO.search(" ".join(r.values()))), "ciclo": sum(1 for r in ciclo if INO.search(" ".join(r.values())))}}
json.dump(out, open("dados/anvisa_toxicologia_bio.json", "w"), ensure_ascii=False, indent=1)
print("subfilas bio:", bio_sub); print("petições bio em andamento:", len(proc), "| último mês:", meses[-1], "| inoculante:", out["mencoesInoculante"])

"""
Anvisa · empresa de cada petição da fila de avaliação toxicológica de biológicos.

A fila (coleta_anvisa.py) traz o número do processo, o assunto e a situação, sem a empresa. A empresa e o CNPJ estão em outra
base aberta da Anvisa, a "Consulta à Situação de Documentos" (um arquivo CSV de cerca de 6 GB, refeito todo dia). Este script
varre esse arquivo por partes, sem guardá-lo, e fica só com:
- a empresa, o CNPJ e a data e hora de entrada das petições que estão na fila (mesmo processo e mesmo expediente);
- as petições de registro de produto biológico de todas as empresas, inclusive as já concluídas, com a situação e a data de publicação
  (usadas por ligar_anvisa.py para dar a situação na Anvisa dos pedidos em andamento);
- as petições de toxicologia da BioCAZ, de registro e de alteração.
Só varre quando precisa: petição nova na fila, petição que saiu da fila ou última varredura há 7 dias ou mais; e nunca duas vezes o mesmo
arquivo da Anvisa.
Saída: dados/anvisa_empresas.json
"""
import collections, concurrent.futures as cf, csv, io, json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from ligar_anvisa import APROVADA, NEGADA, REGISTRO

UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
URL = "https://dados.anvisa.gov.br/dados/CONSULTAS/DOCUMENTOS/TA_CONSULTA_SITUACAO_DOCUMENTO_TECNICO.CSV"
FILA, SAIDA = "dados/anvisa_toxicologia_bio.json", "dados/anvisa_empresas.json"
BRT = timezone(timedelta(hours=-3))
PARTES, CONEXOES = 48, 4
# posição das colunas no arquivo, que não tem cabeçalho (conferidas em 28/12/2026 com as 71 petições da fila: processo, expediente,
# assunto, situação e data de entrada iguais nas duas bases)
COL = {"processo": 0, "principal": 1, "cnpj": 2, "empresa": 3, "codigo": 4, "assunto": 5, "expediente": 6, "publicacao": 7, "situacao": 9, "entrada": 10, "area": 15}
TOXICOLOGIA = "9"
COL_REGISTRO = ["processo", "expediente", "codigo", "empresa", "cnpj", "entrada", "situacao", "publicacao"]
COD_REGISTRO = re.compile(rb'";"(?:' + "|".join(REGISTRO).encode() + rb')";"')   # código do assunto, na linha ainda não separada em colunas


def abre(req, tentativas=8):
    for i in range(tentativas):
        try:
            return urllib.request.urlopen(req, timeout=90)
        except Exception as e:
            print(f"  tentativa {i + 1} falhou: {e}", flush=True)
            time.sleep(20)
    raise IOError("a fonte da Anvisa não respondeu")


def data(v, hora=False):
    """'11/16/2026 18:01:41' (mês/dia/ano na fonte) -> '16/11/2026' ou '16/11/2026 18h01'."""
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})(?: (\d{2}):(\d{2}))?", v or "")
    return f"{m.group(2)}/{m.group(1)}/{m.group(3)}" + (f" {m.group(4)}h{m.group(5)}" if hora and m.group(4) else "") if m else ""


def separar(linhas, fila):
    """Linhas do arquivo (texto) -> petições da fila com a empresa, petições de toxicologia da BioCAZ e petições de registro de biológicos."""
    peticoes, biocaz, registro = {}, [], []
    for r in csv.reader(io.StringIO("\n".join(linhas)), delimiter=";"):
        if len(r) < 16: continue
        g = {k: re.sub(r"\s+", " ", r[i]).strip() for k, i in COL.items()}
        if (g["processo"], g["expediente"]) in fila:
            peticoes[g["processo"] + "|" + g["expediente"]] = {"empresa": g["empresa"], "cnpj": g["cnpj"], "entrada": data(g["entrada"], True), "situacao": g["situacao"]}
        if re.search(r"\bbio\s?caz\b", g["empresa"], re.I) and g["area"] == TOXICOLOGIA:
            biocaz.append({"processo": g["processo"], "principal": g["principal"] == "S", "codigo": g["codigo"], "assunto": g["assunto"], "expediente": g["expediente"],
                           "situacao": g["situacao"], "entrada": data(g["entrada"], True), "publicacao": data(g["publicacao"])})
        if g["area"] == TOXICOLOGIA and g["principal"] == "S" and g["codigo"] in REGISTRO:
            registro.append([g["processo"], g["expediente"], g["codigo"], g["empresa"], g["cnpj"], data(g["entrada"], True), g["situacao"], data(g["publicacao"])])
    ordem = lambda e: e[6:10] + e[3:5] + e[:2] + e[11:]
    return dict(sorted(peticoes.items())), sorted(biocaz, key=lambda p: ordem(p["entrada"]), reverse=True), sorted(registro, key=lambda r: (ordem(r[5]), r[0], r[1]))


def varrer(fila):
    procs = {p.encode() for p, _ in fila}
    tam = int(abre(urllib.request.Request(URL, headers=UA, method="HEAD")).headers["Content-Length"])
    passo = tam // PARTES + 1

    def parte(k):
        a, b = k * passo, min(tam, (k + 1) * passo) - 1
        fim = min(tam - 1, b + 20000)   # a linha que começa nesta parte pode terminar na seguinte
        for _ in range(6):
            try:
                d = abre(urllib.request.Request(URL, headers=UA | {"Range": f"bytes={a}-{fim}"})).read()
                if len(d) == fim - a + 1: break
            except Exception as e:
                print(f"  parte {k + 1}: {e}", flush=True)
            time.sleep(10)
        else:
            raise IOError(f"parte {k + 1} do arquivo da Anvisa incompleta")
        ini = 0 if a == 0 else d.index(b"\n") + 1
        corte = d.find(b"\n", b - a) if b < tam - 1 else len(d)
        linhas = d[ini:corte if corte >= 0 else len(d)].split(b"\n")
        return len(linhas), [l.decode("latin-1").rstrip("\r") for l in linhas
                             if l[1:18] in procs or b"iocaz" in l or b"IOCAZ" in l or ((b';"50' in l or b';"51' in l) and COD_REGISTRO.search(l))]

    total, achadas, t = 0, [], time.time()
    with cf.ThreadPoolExecutor(CONEXOES) as ex:
        for i, (n, L) in enumerate(ex.map(parte, range(PARTES)), 1):
            total += n; achadas += L
            if i % 12 == 0: print(f"  {i} de {PARTES} partes, {total} linhas, {round(time.time() - t)} s", flush=True)
    return total, achadas


def main():
    fila = {(p["processo"], p["expediente"]) for p in json.load(open(FILA, encoding="utf-8"))["peticoes"]}
    antes = json.load(open(SAIDA, encoding="utf-8")) if os.path.exists(SAIDA) else {}
    agora = datetime.now(BRT)
    novas = [p for p in fila if "|".join(p) not in antes.get("peticoes", {})]
    # petição que estava na fila e saiu: a conclusão está na outra base. Vale também a de registro que essa base ainda mostrava em aberto
    sairam = {k for k in antes.get("peticoes", {}) if tuple(k.split("|")) not in fila} \
        | {f"{r[0]}|{r[1]}" for r in (antes.get("registro") or {}).get("linhas", []) if (r[0], r[1]) not in fila and not (APROVADA.search(r[6]) or NEGADA.search(r[6]))}
    d = re.match(r"(\d{2})/(\d{2})/(\d{4})", antes.get("lidoEm", ""))
    dias = (agora.date() - datetime(int(d.group(3)), int(d.group(2)), int(d.group(1))).date()).days if d else 999
    forcar, completa = "--forcar" in sys.argv, "registro" in antes
    if not (novas or sairam or dias >= 7 or forcar or not completa):
        print(f"nada novo: {len(fila)} petições na fila, todas com empresa; varredura de {antes['lidoEm']}")
        return
    arq = parsedate_to_datetime(abre(urllib.request.Request(URL, headers=UA, method="HEAD")).headers["Last-Modified"]).astimezone(BRT)
    if completa and not forcar and arq.strftime("%d/%m/%Y %Hh%M") == antes.get("arquivoDe"):
        print(f"{len(novas)} petições novas na fila e {len(sairam)} que saíram, mas a base de documentos ainda é a de {antes['arquivoDe']}, já lida")
        return
    print(f"varrendo a base de situação de documentos: {len(novas)} petições sem empresa, {len(sairam)} fora da fila, última varredura há {dias} dias", flush=True)
    total, achadas = varrer(fila)
    if total < 0.9 * antes.get("linhas", 0): raise SystemExit(f"arquivo da Anvisa menor que o anterior ({total} linhas contra {antes['linhas']}); mantida a versão anterior")
    peticoes, biocaz, registro = separar(achadas, fila)
    ant = len((antes.get("registro") or {}).get("linhas", []))
    if len(registro) < 0.95 * ant: raise SystemExit(f"menos petições de registro que na leitura anterior ({len(registro)} contra {ant}); mantida a versão anterior")
    for p in biocaz: p["naFila"] = (p["processo"], p["expediente"]) in fila
    sem = sorted(p for p, e in fila if f"{p}|{e}" not in peticoes)
    doc = {"fonte": "Anvisa · dados abertos, Consulta à Situação de Documentos", "url": URL, "arquivoDe": arq.strftime("%d/%m/%Y %Hh%M"),
           "lidoEm": agora.strftime("%d/%m/%Y %Hh%M"), "linhas": total, "semEmpresa": sem, "peticoes": peticoes, "biocaz": biocaz}
    texto = json.dumps(doc, ensure_ascii=False, indent=1)
    # as petições de registro vão uma por linha, para o histórico do repositório mostrar só o que mudou
    linhas = ",\n  ".join(json.dumps(r, ensure_ascii=False) for r in registro)
    texto = texto[:-2] + f',\n "registro": {{"colunas": {json.dumps(COL_REGISTRO)}, "linhas": [\n  {linhas}\n ]}}\n}}\n'
    json.loads(texto)
    open(SAIDA, "w", encoding="utf-8").write(texto)
    print(f"{total} linhas; {len(peticoes)} de {len(fila)} petições com empresa; {len(biocaz)} petições de toxicologia da BioCAZ; {len(registro)} petições de registro "
          f"de biológicos; sem empresa: {sem or 'nenhuma'}")


if __name__ == "__main__":
    main()

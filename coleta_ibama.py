"""
Ibama · planilha pública de andamento de processos da CConp (biológicos, orgânicos e pós-registro).

A página "Consulta de processos" do Ibama publica o link da planilha "Consulta ao andamento de processos", mantida pela
própria coordenação que analisa os pedidos. Este script acha o link na página, baixa a planilha e grava em
dados/ibama_planilha.json um pedido por linha das três abas de bioinsumos:
- "Biológicos_" e "Fitorg_": pedidos de registro, com processo, protocolo, produto, requerente, ingrediente, situação,
  posição na fila e data da última atualização;
- "Pós-registro biológicos": alterações em produtos já registrados.

Nada é completado nem corrigido: o texto é o da planilha, sem espaços sobrando e com a situação na grafia do próprio Ibama.
Só lê arquivo público, pelo link publicado, e se identifica. Se a página não responder, usa o último link conhecido. Se o
arquivo não vier, vier em outro formato ou com queda brusca de linhas, nada é gravado e o workflow termina com erro.

Uso: python coleta_ibama.py            baixa e grava
     python coleta_ibama.py arq.xlsx   lê um arquivo local (teste)
"""
import collections, html, http.cookiejar, io, json, os, re, sys, time, unicodedata, urllib.request, warnings
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import openpyxl

warnings.filterwarnings("ignore", module="openpyxl")
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
BRT = timezone(timedelta(hours=-3))
AGORA = datetime.now(BRT)
PAGINA = "https://www.gov.br/ibama/pt-br/assuntos/quimicos-e-biologicos/consulta-de-processos"
TITULO = "Consulta ao andamento de processos"
LINK = "https://ibamagovbr.sharepoint.com/:x:/s/coordenaoCOASP/ER_pvx05o1tLrF431MoL3gIBTMg9LKBn8P4HLDP9qOO5iQ?e=WPyYpo"
SAIDA = "dados/ibama_planilha.json"
SITUACOES = ["Aguardando análise técnica", "Em análise", "Em exigência", "Para análise da Coordenação", "Concluído", "Indeferido", "Cancelado"]
COLUNAS = ["posicao", "produto", "empresa", "situacao", "processo", "protocolo", "ingrediente", "tipo", "atualizadoEm", "obs"]


def chave(t):
    return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()).strip()


CANON = {chave(s): s for s in SITUACOES}


def limpa(v):
    return re.sub(r"\s+", " ", str(v).replace("\xa0", " ").replace("_x000D_", " ")).strip() if v is not None else ""


def data_br(v):
    if isinstance(v, datetime): return v.strftime("%d/%m/%Y")
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", limpa(v))
    return m.group(0) if m else ""


def ordem(d):
    return d[6:] + d[3:5] + d[:2] if d else ""


def abrir(op, url, tentativas=4):
    erro = None
    for i in range(tentativas):
        try:
            with op.open(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return r.read(), r.headers
        except Exception as e:
            erro = e
            print(f"  tentativa {i + 1} falhou: {e}", flush=True)
            time.sleep(20 * (i + 1))
    raise IOError(f"fonte indisponível: {url[:90]} ({erro})")


def achar_link(op):
    """Link da planilha na página do Ibama; sem a página, o último conhecido (o da coleta anterior ou o deste arquivo)."""
    anterior = json.load(open(SAIDA, encoding="utf-8")).get("link") if os.path.exists(SAIDA) else ""
    try:
        t = abrir(op, PAGINA, 3)[0].decode("utf-8", "replace")
    except IOError as e:
        print(f"página do Ibama não respondeu; uso o último link conhecido ({e})", flush=True)
        return anterior or LINK, ""
    for href, txt in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', t, re.S):
        if "sharepoint" in href and chave(html.unescape(re.sub(r"<[^>]+>", " ", txt))) == chave(TITULO):
            m = re.search(r"Atualizado em\s*(?:<[^>]+>\s*)*(\d{2}/\d{2}/\d{4})", t)
            return html.unescape(href), m.group(1) if m else ""
    print("aviso: o link da planilha não foi achado na página do Ibama; uso o último conhecido", flush=True)
    return anterior or LINK, ""


def ler_aba(ws):
    """Uma aba da planilha -> linhas nas COLUNAS acima. O cabeçalho é achado pelos títulos, não pela posição."""
    padrao = {"processo": r"processo", "protocolo": r"^data de protocol", "produto": r"^nome do produto", "empresa": r"^requerente",
              "ingrediente": r"^ingrediente", "tipo": r"^tipo de produto", "situacao": r"^situacao", "posicao": r"^posicao",
              "atualizadoEm": r"ultima (?:atualizacao|alteracao)", "obs": r"^observa"}
    cab, linhas, estranhas = None, [], []
    for row in ws.iter_rows(values_only=True):
        if cab is None:
            t = [chave(c) for c in row]
            if any(re.search(r"processo", x) for x in t) and any(x.startswith("nome do produto") for x in t):
                cab = {c: next((i for i, x in enumerate(t) if re.search(p, x)), None) for c, p in padrao.items()}
                falta = [c for c in ("processo", "protocolo", "produto", "empresa", "situacao", "posicao", "atualizadoEm") if cab[c] is None]
                if falta: raise ValueError(f"aba {ws.title}: colunas não encontradas: {', '.join(falta)}")
            continue
        v = lambda c: row[cab[c]] if cab[c] is not None and cab[c] < len(row) else None
        proc = re.search(r"(\d{5})\s*\.\s*(\d{6})\s*/\s*(\d{4})\s*-\s*(\d{2})", limpa(v("processo")))
        if not proc:
            if limpa(v("processo")) or limpa(v("produto")): estranhas.append(limpa(v("processo")) + " · " + limpa(v("produto")))
            continue
        sit, pos = limpa(v("situacao")), limpa(v("posicao"))
        linhas.append([int(float(pos)) if re.fullmatch(r"\d+(?:\.0)?", pos) else None, limpa(v("produto")), limpa(v("empresa")),
                       CANON.get(chave(sit), sit), "{}.{}/{}-{}".format(*proc.groups()), data_br(v("protocolo")),
                       limpa(v("ingrediente")), limpa(v("tipo")), data_br(v("atualizadoEm")), limpa(v("obs"))])
    if cab is None: raise ValueError(f"aba {ws.title}: cabeçalho não encontrado")
    if estranhas: print(f"aba {ws.title}: {len(estranhas)} linhas sem número de processo: {estranhas[:5]}", flush=True)
    return linhas


def bloco(linhas):
    return {"total": len(linhas), "contagens": dict(collections.Counter(l[3] for l in linhas)), "linhas": linhas}


def main():
    link, pagina_em, modificada = LINK, "", ""
    if len(sys.argv) > 1:
        b = open(sys.argv[1], "rb").read()
    else:
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        link, pagina_em = achar_link(op)
        b, cab = abrir(op, link + ("&" if "?" in link else "?") + "download=1")
        if cab.get("Last-Modified"): modificada = parsedate_to_datetime(cab["Last-Modified"]).astimezone(BRT).strftime("%d/%m/%Y %Hh%M")
    if b[:2] != b"PK": raise SystemExit(f"o arquivo recebido não é uma planilha ({len(b)} bytes, começa com {b[:40]!r})")
    wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True)
    if not modificada and wb.properties.modified:
        modificada = wb.properties.modified.replace(tzinfo=timezone.utc).astimezone(BRT).strftime("%d/%m/%Y %Hh%M")
    abas = {chave(ws.title): ws for ws in wb.worksheets if ws.sheet_state == "visible"}   # as abas ocultas são cópias antigas
    falta = [a for a in ("biologicos", "fitorg", "pos registro biologicos") if a not in abas]
    if falta: raise SystemExit(f"abas não encontradas na planilha: {falta}; abas visíveis: {[ws.title for ws in wb.worksheets if ws.sheet_state == 'visible']}")
    filas = {"Biológicos": bloco(ler_aba(abas["biologicos"])), "Fitorg": bloco(ler_aba(abas["fitorg"]))}
    pos = bloco(ler_aba(abas["pos registro biologicos"]))

    # conferência da própria leitura, antes de gravar
    probs = []
    for nome, f in filas.items():
        rep = [p for p, k in collections.Counter(l[4] for l in f["linhas"]).items() if k > 1]
        if rep: probs.append(f"{nome}: processo repetido {rep[:5]}")
        fila = sorted(l[0] for l in f["linhas"] if l[0])
        if fila != list(range(1, len(fila) + 1)): print(f"aviso: {nome}: posições fora de sequência: {fila}", flush=True)
    fora = sorted({l[3] for f in [*filas.values(), pos] for l in f["linhas"]} - set(SITUACOES))
    if fora: print(f"aviso: situações novas na planilha: {fora}", flush=True)
    ant = json.load(open(SAIDA, encoding="utf-8")) if os.path.exists(SAIDA) else None
    for nome, f in [*filas.items(), ("Pós-registro", pos)]:
        antes = ((ant or {}).get("filas", {}).get(nome) or (ant or {}).get("posRegistro") if nome == "Pós-registro" else (ant or {}).get("filas", {}).get(nome)) or {}
        if f["total"] < 0.8 * antes.get("total", 0): probs.append(f"{nome}: caiu de {antes['total']} para {f['total']} linhas")
        if not f["total"]: probs.append(f"{nome}: nenhuma linha lida")
    if probs: raise SystemExit("leitura recusada: " + "; ".join(probs))

    hoje = AGORA.strftime("%Y%m%d")
    datas = [l[8] for f in filas.values() for l in f["linhas"] if l[8] and ordem(l[8]) <= hoje]
    doc = {"fonte": "Ibama · planilha pública de andamento de processos (CConp)", "pagina": PAGINA, "link": link,
           "paginaAtualizadaEm": pagina_em or (ant or {}).get("paginaAtualizadaEm", ""),
           "arquivoDe": modificada, "lidoEm": AGORA.strftime("%d/%m/%Y"), "lidoAs": AGORA.strftime("%Hh%M"),
           "ultimaMudanca": max(datas, key=ordem), "colunas": COLUNAS, "filas": filas, "posRegistro": pos}
    mesmo = lambda d: json.dumps([d.get("arquivoDe"), d.get("lidoEm"), d.get("filas"), d.get("posRegistro")], ensure_ascii=False, sort_keys=True)
    if ant and mesmo(ant) == mesmo(doc):
        print(f"planilha do Ibama de {modificada}: igual à leitura de hoje das {ant['lidoAs']}; nada a gravar", flush=True); return
    os.makedirs("dados", exist_ok=True)
    json.dump(doc, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    novos = [l for n, f in filas.items() for l in f["linhas"] if ant and l[4] not in {x[4] for g in ant["filas"].values() for x in g["linhas"]}]
    print(f"planilha do Ibama de {modificada}: " + ", ".join(f"{n} {f['total']}" for n, f in filas.items())
          + f", pós-registro {pos['total']} · última mudança de situação em {doc['ultimaMudanca']}"
          + (f" · {len(novos)} pedidos novos desde {ant['lidoEm']}: " + "; ".join(f"{l[1]} ({l[2]})" for l in novos) if ant else ""), flush=True)


if __name__ == "__main__":
    main()

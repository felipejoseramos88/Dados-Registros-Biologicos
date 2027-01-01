"""
MAPA · documentos públicos da CGAA sobre registro de agrotóxicos e bioinsumos.

Vigia as páginas "Informações técnicas" e "Filas de registro de agrotóxicos" do MAPA e, quando um arquivo novo
aparece ou muda, baixa e processa:
- planilha de registros concedidos  -> dados/mapa_registros_concedidos_bio.json (biológicos, por ano e produto)
- planilha das filas conjuntas CGAA  -> dados/mapa_filas_cgaa.json (filas de bioinsumos, orgânicos e pós-registro)
- PDFs de distribuição de processos  -> dados/mapa_distribuicao.json (processos liberados para análise, Ato 62/2025)
O controle dos arquivos vistos fica em dados/mapa_documentos.json (endereço, hash, tamanho, quando apareceu e mudou).
Só lê páginas e arquivos públicos.
"""
import hashlib, html, io, json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

import openpyxl
from pypdf import PdfReader

from resumo_mapa import produto_tecnico

UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
BRT = timezone(timedelta(hours=-3))
BASE = "https://www.gov.br/agricultura/pt-br/assuntos/insumos-agropecuarios/insumos-agricolas/agrotoxicos/"
PAG_INFO = BASE + "informacoes-tecnicas"
PAG_FILAS = BASE + "filas-de-registro-de-agrotoxicos"
CONTROLE = "dados/mapa_documentos.json"
FORCAR = "--forcar" in sys.argv
LEITOR = 3   # muda quando a leitura dos documentos muda: os arquivos já vistos são lidos de novo
AGORA = datetime.now(BRT)
HOJE = AGORA.strftime("%d/%m/%Y")


def baixar(url, tentativas=4):
    erro = None
    for i in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return r.read()
        except Exception as e:
            erro = e
            print(f"  tentativa {i + 1} falhou em {url[-70:]}: {e}", flush=True)
            time.sleep(30 * (i + 1))
    raise IOError(f"fonte indisponível: {url} ({erro})")


PUBLICADO = {}   # endereço do arquivo -> data escrita ao lado do link na página
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def atualizado_em(texto):
    """Data que o MAPA escreve ao lado do link: "atualizada em 02/12/2026" ou "Atualizado em 31 de dezembro de 2026"."""
    m = re.search(r"atualizad[ao] em\s*(?:(\d{2}/\d{2}/\d{4})|(\d{1,2})º? de (" + "|".join(MESES) + r") de (\d{4}))", texto, re.I)
    if not m: return ""
    return m.group(1) or f"{int(m.group(2)):02d}/{MESES.index(m.group(3).lower()) + 1:02d}/{m.group(4)}"


def links(url):
    pg = baixar(url).decode("utf-8", "replace")
    m = re.search(r"Atualizado em\s*(?:<[^>]+>\s*)*([\d/]+\s*\d{2}h\d{2})", pg)
    achados = []
    for href, txt, depois in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>(?=(.{0,240}))', pg, re.S):
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", txt))).strip()
        h = urllib.parse.urljoin(url, html.unescape(href)).split("?")[0]
        h = re.sub(r"/view$", "", h)
        if h.startswith(BASE):
            achados.append((t, h))
            d = atualizado_em(t + " " + re.sub(r"(?:<[^>]+>|\s)+", " ", html.unescape(depois.split("<a")[0])))
            if d: PUBLICADO[h] = d
    return achados, (m.group(1) if m else "")


def limpa(v):
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v).replace("\xa0", " ")).strip()


def data_br(v):
    if isinstance(v, datetime):
        return v.strftime("%d/%m/%Y")
    s = limpa(v)
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", s)
    return m.group(0) if m else s


PROC = re.compile(r"(2\d{4})[.\s]?(\d{6})\s*/\s*(\d{4})\s*-\s*(\d{2})")


def processo(s):
    m = PROC.search(limpa(s).replace("\n", ""))
    return f"{m.group(1)}.{m.group(2)}/{m.group(3)}-{m.group(4)}" if m else ""


# ---------------------------------------------------------------- planilha de registros concedidos
def registros_concedidos(b, url):
    wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True)
    itens, nao_bio = [], {}
    for ws in wb.worksheets:
        if not re.match(r"^(19|20)\d{2}", ws.title.strip()):
            continue
        cab = None
        for row in ws.iter_rows(values_only=True):
            cel = [limpa(c) for c in row]
            if cab is None:
                if any(c.startswith("Nº Registro") for c in cel):
                    cab = {c: i for i, c in enumerate(cel) if c}
                continue
            def col(nome):
                for k, i in cab.items():
                    if k.lower().startswith(nome.lower()):
                        return row[i] if i < len(row) else None
                return None
            tipo = limpa(col("Tipo"))
            if not tipo or "bio" not in tipo.lower():
                # produto formulado que o MAPA não classifica como biológico: o Diário Oficial publica sem o tipo, e a planilha decide
                n = re.sub(r"\D", "", limpa(col("Nº Registro"))).lstrip("0")
                if tipo and n and not produto_tecnico(tipo): nao_bio.setdefault(ws.title.strip()[:4], {})[n] = tipo
                continue
            aprov = data_br(col("Data de Aprova"))
            itens.append({"registro": limpa(col("Nº Registro")), "processo": processo(col("Processo")) or limpa(col("Processo")),
                          "protocolo": data_br(col("Data de Protocolo")), "marca": limpa(col("Marca comercial")),
                          "ingrediente": limpa(col("Ingrediente Ativo")), "tipo": tipo, "empresa": limpa(col("Empresa")),
                          "aprovacao": aprov, "dias": limpa(col("Tempo Total")), "aba": ws.title.strip()})
    vistos, unicos = set(), []
    for it in itens:
        k = (it["registro"], it["processo"])
        if k not in vistos:
            vistos.add(k); unicos.append(it)
    por_ano = {}
    for it in unicos:
        ano = it["aprovacao"][-4:]
        if ano.isdigit():
            por_ano[ano] = por_ano.get(ano, 0) + 1
    datas = sorted((it["aprovacao"][6:] + it["aprovacao"][3:5] + it["aprovacao"][:2], it["aprovacao"]) for it in unicos if len(it["aprovacao"]) == 10)
    nome = url.rsplit("/", 1)[-1]
    # data da planilha: a que o MAPA escreve na página; sem ela, a do nome do arquivo; sem as duas, a da última gravação do próprio arquivo
    m, gravado = re.search(r"(\d{2})_(\d{2})_(\d{4})", nome), wb.properties.modified
    de = PUBLICADO.get(url) or (f"{m.group(1)}/{m.group(2)}/{m.group(3)}" if m else "") or (gravado.replace(tzinfo=timezone.utc).astimezone(BRT).strftime("%d/%m/%Y") if gravado else "")
    return {"fonte": "MAPA · planilha de registros concedidos", "arquivo": nome, "url": url, "arquivoDe": de, "lidoEm": HOJE,
            "ultimoRegistro": datas[-1][1] if datas else "", "total": len(unicos),
            "porAno": dict(sorted(por_ano.items())), "naoBiologicos": {n: t for a in sorted(nao_bio)[-2:] for n, t in nao_bio[a].items()}, "produtos": unicos}


# ---------------------------------------------------------------- filas conjuntas CGAA
STATUS = {"fila": "Fila", "em análise": "Em análise", "em exigênica": "Em exigência", "exigência": "Em exigência",
          "em exigência": "Em exigência", "epa emitido": "EPA emitido"}


def normaliza_status(s):
    s = limpa(s)
    return STATUS.get(s.lower(), s[:1].upper() + s[1:] if s else "")


FILAS_BIO = {"Bioinsumos": "Bioinsumos", "Orgânico": "Orgânicos", "Pós-registro Bioinsumos": "Pós-registro Bioinsumos",
             "Pós-registro Orgânicos": "Pós-registro Orgânicos", "Pós Registro Inclusão de Alvo": "Pós-registro Inclusão de Alvo"}


def filas_cgaa(b, url):
    wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True)
    filas, resumo = [], {}
    for ws in wb.worksheets:
        nome = FILAS_BIO.get(ws.title.strip())
        if not nome:
            continue
        cab, pos = None, 0
        for row in ws.iter_rows(values_only=True):
            cel = [limpa(c) for c in row]
            if cab is None:
                if any(c.lower().startswith("posição") for c in cel):
                    cab = {c.lower(): i for i, c in enumerate(cel) if c}
                continue
            def col(*nomes):
                for n in nomes:
                    for k, i in cab.items():
                        if k.startswith(n):
                            return cel[i] if i < len(cel) else ""
                return ""
            proc = processo(col("nº processo", "n.º do processo", "número"))
            empresa = col("empresa")
            if not proc and not empresa:
                continue
            pos += 1
            status = normaliza_status(col("status", "situação"))
            it = {"fila": nome, "ordem": pos, "posicao": col("posição"), "empresa": empresa, "processo": proc,
                  "processosTexto": col("nº processo", "n.º do processo"), "marca": col("marca"),
                  "ingrediente": col("ingrediente"), "registro": col("nº do registro"), "status": status}
            filas.append(it)
            r = resumo.setdefault(nome, {"total": 0, "status": {}})
            r["total"] += 1
            st = status or "sem status"
            r["status"][st] = r["status"].get(st, 0) + 1
    return {"fonte": "MAPA · filas conjuntas CGAA (planilha pública)", "url": url, "lidoEm": HOJE,
            "resumo": resumo, "itens": filas}


# ---------------------------------------------------------------- distribuição de processos (PDF)
def distribuicao(b, url, titulo):
    pdf = PdfReader(io.BytesIO(b))
    texto = "\n".join((p.extract_text() or "") for p in pdf.pages)
    plano = re.sub(r"[ \t]+", " ", texto)
    plano = re.sub(r"(2\d{4}[.\s]?\d{6}/\d{4}-)\s*\n\s*(\d{2})", r"\1\2", plano)
    secoes = [(m.start(), m.group(0).strip()) for m in re.finditer(
        r"(PRODUTOS[^\n]{0,80}|Org[aâ]nicos\s*\n|Baixo impacto\s*\n|Biol[oó]gicos[^\n]{0,40}\n)", plano, re.I)]
    achados = list(PROC.finditer(plano))
    itens = []
    achados = [m for m in achados if not re.search(r"Refer[êe]ncia|Of[íi]cio", plano[max(0, m.start() - 160):m.start()], re.I)]
    for i, m in enumerate(achados):
        fim = achados[i + 1].start() if i + 1 < len(achados) else len(plano)
        trecho = plano[m.end():fim]
        trecho = re.sub(r"\n\s*\d{1,3}\s*$", "", trecho.strip())
        secao = ""
        for p, s in secoes:
            if p < m.start():
                secao = s
        itens.append({"processo": f"{m.group(1)}.{m.group(2)}/{m.group(3)}-{m.group(4)}",
                      "secao": re.sub(r"\s+", " ", secao)[:80], "descricao": re.sub(r"\s+", " ", trecho)[:300]})
    return {"titulo": titulo, "url": url, "paginas": len(pdf.pages), "processos": len(itens), "itens": itens}


# ---------------------------------------------------------------- execução
def main():
    os.makedirs("dados", exist_ok=True)
    controle = json.load(open(CONTROLE)) if os.path.exists(CONTROLE) else {"documentos": {}}
    docs, reler = controle["documentos"], FORCAR or controle.get("leitor") != LEITOR
    info, atual_info = links(PAG_INFO)
    filas_l, atual_filas = links(PAG_FILAS)
    alvos = []
    for t, h in info:
        nome = h.rsplit("/", 1)[-1]
        if re.match(r"RegistrosConcedidos.*\.xlsx$", nome, re.I):
            alvos.append(("registros", t, h))
        elif "distribui" in t.lower() and nome.lower().endswith(".pdf"):
            alvos.append(("distribuicao", t, h))
    for t, h in filas_l:
        if re.search(r"filas\s*conjuntas", t, re.I) and h.lower().endswith(".xlsx"):
            alvos.append(("filas", t, h))
            break
    if not any(a[0] == "registros" for a in alvos) or not any(a[0] == "filas" for a in alvos):
        print("aviso: não encontrei a planilha de registros ou a das filas nas páginas do MAPA", flush=True)

    mudou = {"registros": False, "filas": False, "distribuicao": False}
    conteudo = {}
    for tipo, titulo, url in alvos:
        b = baixar(url)
        h = hashlib.sha256(b).hexdigest()
        d = docs.get(url)
        novo = d is None or d.get("sha256") != h
        if d is None:
            d = docs[url] = {"tipo": tipo, "titulo": titulo, "vistoEm": HOJE}
        d.update({"titulo": titulo or d.get("titulo", ""), "bytes": len(b), "lidoEm": HOJE})
        data_nova = bool(PUBLICADO.get(url)) and d.get("publicadoEm") != PUBLICADO[url]
        if PUBLICADO.get(url): d["publicadoEm"] = PUBLICADO[url]
        elif novo: d.pop("publicadoEm", None)   # arquivo novo sem data na página: não herda a data do anterior
        if novo:
            rotulo = "alterado" if d.get("sha256") else "novo"
            d.update({"sha256": h, "alteradoEm": HOJE})
            print(f"{rotulo}: {tipo} · {url.rsplit('/', 1)[-1]}", flush=True)
        if novo or reler or data_nova:
            mudou[tipo] = True
        conteudo.setdefault(tipo, []).append((titulo, url, b))
    controle.update({"leitor": LEITOR, "paginas": {PAG_INFO: atual_info, PAG_FILAS: atual_filas}, "conferidoEm": AGORA.strftime("%d/%m/%Y %Hh%M")})

    if mudou["registros"] or not os.path.exists("dados/mapa_registros_concedidos_bio.json"):
        for titulo, url, b in conteudo.get("registros", [])[-1:]:
            r = registros_concedidos(b, url)
            json.dump(r, open("dados/mapa_registros_concedidos_bio.json", "w"), ensure_ascii=False, indent=1)
            print(f"registros concedidos: {r['total']} biológicos, último em {r['ultimoRegistro']}", flush=True)
    if mudou["registros"] or not os.path.exists("dados/mapa_registros_resumo.json"):
        for titulo, url, b in conteudo.get("registros", [])[-1:]:
            from resumo_mapa import montar
            r = montar(b, json.load(open("dados/mapa_registros_concedidos_bio.json", encoding="utf-8")), HOJE)
            json.dump(r, open("dados/mapa_registros_resumo.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("resumo da planilha de registros:", r["bioAno"][-3:], r["totalAno"][-3:], flush=True)
    if mudou["filas"] or not os.path.exists("dados/mapa_filas_cgaa.json"):
        for titulo, url, b in conteudo.get("filas", [])[:1]:
            f = filas_cgaa(b, url)
            json.dump(f, open("dados/mapa_filas_cgaa.json", "w"), ensure_ascii=False, indent=1)
            print("filas:", json.dumps({k: v["total"] for k, v in f["resumo"].items()}, ensure_ascii=False), flush=True)
    if mudou["distribuicao"] or not os.path.exists("dados/mapa_distribuicao.json"):
        listas = [distribuicao(b, url, titulo) for titulo, url, b in conteudo.get("distribuicao", [])]
        json.dump({"fonte": "MAPA · distribuição de processos para análise (Ato 62/2025)", "lidoEm": HOJE, "listas": listas},
                  open("dados/mapa_distribuicao.json", "w"), ensure_ascii=False, indent=1)
        print("distribuição:", [(l["titulo"][:40], l["processos"]) for l in listas], flush=True)
    json.dump(controle, open(CONTROLE, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

"""Exploração (só leitura): lista os documentos (xlsx, csv, pdf) publicados nas páginas públicas do MAPA sobre
filas de registro, registros concedidos e distribuição de processos de agrotóxicos/bioinsumos."""
import json, re, html, time, urllib.request, urllib.parse
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
BASE = "https://www.gov.br/agricultura/pt-br/assuntos/insumos-agropecuarios/insumos-agricolas/agrotoxicos/"
PAGINAS = ["filas-de-registro-de-agrotoxicos", "informacoes-tecnicas", "legislacao", "produtos-fitossanitarios"]

def get(url):
    for i in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read().decode("utf-8", "replace")
        except Exception as e:
            err = e; time.sleep(10 * (i + 1))
    raise err

out = {}
for p in PAGINAS:
    url = BASE + p
    r = {"url": url}
    try:
        pg = get(url)
        m = re.search(r"Atualizado em\s*([\d/]+\s*\d{2}h\d{2})", pg)
        r["atualizadoEm"] = m.group(1) if m else ""
        corpo = pg[pg.find('id="content"'):] if 'id="content"' in pg else pg
        docs, sub = [], []
        for href, txt in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', corpo, re.S):
            t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", txt))).strip()
            h = urllib.parse.urljoin(url, html.unescape(href))
            if re.search(r"\.(xlsx?|csv|pdf|ods|zip)(/|\?|$|/view)", h, re.I):
                docs.append([t[:160], h])
            elif h.startswith(url + "/"):
                sub.append([t[:120], h])
        r["documentos"] = docs[:120]; r["subpaginas"] = sub[:60]
        r["texto"] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", corpo)))[:2500]
    except Exception as e:
        r["erro"] = str(e)[:200]
    out[p] = r
    time.sleep(2)

# também segue até 6 subpáginas da página de filas
for t, h in (out.get("filas-de-registro-de-agrotoxicos", {}).get("subpaginas") or [])[:6]:
    try:
        pg = get(h)
        docs = []
        for href, txt in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', pg, re.S):
            hh = urllib.parse.urljoin(h, html.unescape(href))
            if re.search(r"\.(xlsx?|csv|pdf|ods)(/|\?|$|/view)", hh, re.I):
                docs.append([re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", txt))).strip()[:160], hh])
        out["sub:" + h] = {"titulo": t, "documentos": docs[:60]}
    except Exception as e:
        out["sub:" + h] = {"erro": str(e)[:200]}
    time.sleep(2)

print("RESULTADO_JSON_INICIO"); print(json.dumps(out, ensure_ascii=False)); print("RESULTADO_JSON_FIM")

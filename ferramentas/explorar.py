"""Teste: a planilha pública de andamento de processos do Ibama pode ser baixada pelo GitHub?"""
import html, http.cookiejar, io, re, urllib.request
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
PAG = "https://www.gov.br/ibama/pt-br/assuntos/quimicos-e-biologicos/consulta-de-processos"
CONHECIDO = "https://ibamagovbr.sharepoint.com/:x:/s/coordenaoCOASP/ER_pvx05o1tLrF431MoL3gIBTMg9LKBn8P4HLDP9qOO5iQ?e=WPyYpo"
def abre(op, u):
    with op.open(urllib.request.Request(u, headers=UA), timeout=120) as r: return r.status, r.headers, r.read(), r.geturl()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
links = []
try:
    st, h, b, u = abre(op, PAG); t = b.decode("utf-8", "replace")
    print("página do Ibama:", st, len(b), "bytes ·", re.findall(r"Atualizado em\s*(?:<[^>]+>\s*)*([\d/]+\s*\d{2}h\d{2})", t)[:1])
    for href, txt in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', t, re.S):
        if "sharepoint" in href: links.append((re.sub(r"<[^>]+>|\s+", " ", txt).strip(), html.unescape(href))); print("  ", links[-1])
except Exception as e: print("página do Ibama: ERRO", e)
alvo = next((l for x, l in links if re.fullmatch(r"\s*Consulta ao andamento de processos\s*", x)), CONHECIDO)
print("link usado:", alvo)
for url in (alvo + ("&" if "?" in alvo else "?") + "download=1",):
    try:
        st, h, b, u = abre(op, url)
        print("download:", st, h.get("Content-Type"), len(b), "bytes ·", b[:4], "·", u[:120], "·", h.get("Last-Modified"))
        if b[:2] == b"PK":
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True)
            print("modificada em", wb.properties.modified, "·", wb.sheetnames)
            for ws in wb.worksheets:
                esc = [i for i, d in ws.row_dimensions.items() if d.hidden]
                print("==", ws.title, ws.dimensions, "· linhas ocultas:", len(esc), esc[:12], "· tabelas:", {k: v.ref for k, v in ws.tables.items()})
                if ws.title.strip() in ("LEIA_ME", "Fitorg_", "Biológicos_", "Pós-registro biológicos"):
                    lin = [[("" if c is None else str(c)) for c in r] for r in ws.iter_rows(values_only=True)]
                    for l in lin[:6] + [["..."]] + [x for x in lin if any(x)][-5:]: print("   ", l[:16])
    except Exception as e: print("download: ERRO", repr(e)[:400])

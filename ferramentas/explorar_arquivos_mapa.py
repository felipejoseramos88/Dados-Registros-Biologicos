"""Exploração (só leitura): baixa as planilhas e PDFs públicos do MAPA (registros concedidos, filas conjuntas CGAA,
distribuição de processos) e mostra a estrutura de cada um, para desenhar a coleta."""
import io, json, re, time, urllib.request
import openpyxl
from pypdf import PdfReader
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
B = "https://www.gov.br/agricultura/pt-br/assuntos/insumos-agropecuarios/insumos-agricolas/agrotoxicos/"
ARQS = {"registros": B + "RegistrosConcedidos2000202613_08_2026.xlsx",
        "filas": B + "filas-de-registro-de-agrotoxicos/copy_of_Filasconjuntascgaaparapublicao.xlsx",
        "dist_ago26": B + "copy3_of_SEI_55330742_Anexo.pdf",
        "dist_abr26": B + "SEI_51581965_Anexo.pdf",
        "dist_nov25": B + "Distribuiodeprocessosnov25.pdf"}

def get(url):
    for i in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60)
            return r.read(), dict(r.headers)
        except Exception as e:
            err = e; time.sleep(10 * (i + 1))
    raise err

out = {}
for k, url in ARQS.items():
    try:
        t0 = time.time(); print("baixando", k, flush=True)
        b, h = get(url)
        print("  ok", k, len(b), "bytes em", round(time.time() - t0), "s", flush=True)
        r = {"bytes": len(b), "lastModified": h.get("Last-Modified"), "etag": h.get("ETag")}
        if url.endswith(".xlsx"):
            wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True)
            r["abas"] = {}
            for ws in wb.worksheets:
                linhas = []
                for i, row in enumerate(ws.iter_rows(values_only=True)):
                    if i >= 8: break
                    linhas.append([str(c)[:40] if c is not None else "" for c in row[:20]])
                r["abas"][ws.title] = {"dim": ws.max_row, "linhas": linhas}
        else:
            pdf = PdfReader(io.BytesIO(b))
            r["paginas"] = len(pdf.pages)
            r["texto"] = (pdf.pages[0].extract_text() or "")[:1800]
            r["texto2"] = (pdf.pages[1].extract_text() or "")[:800] if len(pdf.pages) > 1 else ""
        out[k] = r
    except Exception as e:
        out[k] = {"erro": str(e)[:300]}
print("RESULTADO_JSON_INICIO"); print(json.dumps(out, ensure_ascii=False, indent=1)); print("RESULTADO_JSON_FIM")

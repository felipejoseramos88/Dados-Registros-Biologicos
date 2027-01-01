"""Exploração pontual (ramo de teste): de onde tirar a data e a divisão PF/PT da planilha de registros do MAPA publicada em 31/12/2026.
Só lê página e arquivo públicos e imprime; não grava nada."""
import collections, html, io, re, sys, time, urllib.request, zipfile
import openpyxl
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
BASE = "https://www.gov.br/agricultura/pt-br/assuntos/insumos-agropecuarios/insumos-agricolas/agrotoxicos/"
def baixar(u):
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90) as r: return r.read(), dict(r.headers)
        except Exception as e: print("tentativa", i + 1, e, flush=True); time.sleep(40)
    raise IOError(u)
pg = baixar(BASE + "informacoes-tecnicas")[0].decode("utf-8", "replace")
for m in re.finditer(r"RegistrosConcedidos[^\"]*", pg):
    t = pg[max(0, m.start() - 700):m.end() + 900]
    print("##### trecho da página em volta do link:", re.sub(r"\s+", " ", t), "\n")
for u in sorted(set(re.findall(r'href="([^"]*RegistrosConcedidos[^"]*)"', pg))):
    u = re.sub(r"/view$", "", html.unescape(u).split("?")[0])
    for x in (u + "/view",):
        try:
            v = baixar(x)[0].decode("utf-8", "replace")
            print("##### página do arquivo:", x, [re.sub(r"<[^>]+>|\s+", " ", s)[:200] for s in re.findall(r"(?:publicado|modificado|criado|Publicado|Atualizado)[^<]{0,40}(?:<[^>]+>[^<]{0,80}){0,4}", v)][:12])
        except Exception as e: print(x, e)
    b, h = baixar(u)
    print("##### arquivo:", u, len(b), {k: v for k, v in h.items() if k.lower() in ("last-modified", "date", "etag", "content-disposition")})
    z = zipfile.ZipFile(io.BytesIO(b)); print("core:", z.read("docProps/core.xml").decode("utf-8", "replace")[:900])
    wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True)
    print("abas:", [ws.title for ws in wb.worksheets])
    for ws in [w for w in wb.worksheets if w.title in ('Resumo', 'Tabela Geral 2020 e Outros')]:
        print('#### ', ws.title)
        for row in list(ws.iter_rows(values_only=True))[:60]: print('   ', [str(c)[:60] for c in row if c is not None])
    for ws in [w for w in wb.worksheets if w.title in ('2026', '2025', '2024')]:
        L = [[re.sub(r"\s+", " ", str(c if c is not None else "")).strip() for c in row] for row in ws.iter_rows(values_only=True)]
        i = next((k for k, r in enumerate(L) if any(c.startswith("Nº Registro") for c in r)), None)
        print("#### aba", repr(ws.title), "linhas", len(L), "cabeçalho na linha", i)
        for r in L[:(i or 0)]: print("   antes do cabeçalho:", [c for c in r if c][:8])
        if i is None: continue
        cab = L[i]; print("   cabeçalho:", cab)
        corpo = [dict(zip(cab, r)) for r in L[i + 1:] if any(r)]
        for c in cab:
            vals = collections.Counter(d.get(c, "") for d in corpo)
            if c and len(vals) <= 25: print("   ", c, dict(vals.most_common(25)))
        mar = next((c for c in cab if c.lower().startswith('marca')), ''); tip = next((c for c in cab if c.lower().startswith('tipo')), '')
        ex = collections.defaultdict(list)
        for d in corpo: ex[d.get(tip, '')].append(d.get(mar, ''))
        for k, v in ex.items(): print('    tipo', repr(k), len(v), 'exemplos:', v[:6], 'com TC/técnico no nome:', sum(bool(re.search(r'\bTC\b|t[ée]cnic', x, re.I)) for x in v))
        for d in corpo[:4] + corpo[len(corpo) // 2:len(corpo) // 2 + 4] + corpo[-4:]: print("    ", {k: v[:70] for k, v in d.items() if k})

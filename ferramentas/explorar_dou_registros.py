"""Exploração (só leitura) do Diário Oficial da União: atos de registro de agrotóxicos e afins do MAPA
(Departamento de Sanidade Vegetal e Insumos Agrícolas / CGAA) publicados depois da última planilha de
registros concedidos (13/08/2026). Mostra como a busca pública e a leitura do jornal respondem e o
formato do texto de um ato, para desenhar a coleta."""
import json, re, html, time, urllib.parse, urllib.request
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
BASE = "https://www.in.gov.br"

def get(url, tries=3):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read().decode("utf-8", "replace")
        except Exception as e:
            err = e; time.sleep(4 * (i + 1))
    raise err

def params_json(page):
    m = re.search(r'<script[^>]*id="_br_com_seatecnologia_in_buscadou_BuscaDouPortlet_params"[^>]*>(.*?)</script>', page, re.S) \
        or re.search(r'<script[^>]*id="params"[^>]*>(.*?)</script>', page, re.S)
    return json.loads(m.group(1)) if m else None

def texto(page):
    m = re.search(r'<div class="texto-dou">(.*?)</div>\s*</div>', page, re.S)
    t = m.group(1) if m else page
    t = re.sub(r"<(br|/p|/tr)[^>]*>", "\n", t)
    t = re.sub(r"</t[dh]>", " | ", t)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\n\s*\n+", "\n", html.unescape(t)).strip()

out = {"busca": {}, "jornal": {}, "atos": []}
consultas = {
    "ato_sda_registro": {"q": '"registro"', "artType": "Ato", "orgPrin": "Ministério da Agricultura e Pecuária"},
    "ato_dsv": {"q": '"Departamento de Sanidade Vegetal e Insumos Agrícolas"', "artType": "Ato"},
    "produtos_formulados": {"q": '"produtos formulados" "registro"', "orgPrin": "Ministério da Agricultura e Pecuária"},
}
achados = {}
for nome, extra in consultas.items():
    p = {"s": "do1", "exactDate": "personalizado", "publishFrom": "01-08-2026", "publishTo": "21-12-2026",
         "sortType": "0", "delta": "75"}
    p.update(extra)
    url = BASE + "/consulta/-/buscar/dou?" + urllib.parse.urlencode(p)
    r = {"url": url}
    try:
        pg = get(url); j = params_json(pg) or {}
        arr = j.get("jsonArray", [])
        r["total"] = len(arr)
        r["itens"] = [{k: a.get(k) for k in ("title", "pubDate", "hierarchyStr", "urlTitle", "artType")} for a in arr[:40]]
        for a in arr:
            if re.search(r"Sanidade Vegetal|Agrot[oó]xicos", a.get("hierarchyStr", "") or "", re.I) and re.match(r"ATO", a.get("title", ""), re.I):
                achados[a["urlTitle"]] = a
        r["chavesItem"] = sorted(arr[0].keys()) if arr else []
        if not arr: r["trecho"] = pg[:1500]
    except Exception as e:
        r["erro"] = str(e)[:300]
    out["busca"][nome] = r

# leitura do jornal de um dia (estrutura completa do dia)
for dia in ["13-10-2026", "01-12-2026"]:
    r = {}
    try:
        j = params_json(get(f"{BASE}/leiturajornal?data={dia}&secao=do1")) or {}
        arr = j.get("jsonArray", [])
        r["total"] = len(arr)
        mapa = [a for a in arr if "Agricultura" in (a.get("hierarchyStr") or "")]
        r["mapa"] = [{k: a.get(k) for k in ("title", "hierarchyStr", "urlTitle", "artType")} for a in mapa[:30]]
        r["chavesItem"] = sorted(arr[0].keys()) if arr else []
        for a in mapa:
            if re.search(r"Sanidade Vegetal|Agrot[oó]xicos", a.get("hierarchyStr", ""), re.I) and re.match(r"ATO", a.get("title", ""), re.I):
                achados[a["urlTitle"]] = a
    except Exception as e:
        r["erro"] = str(e)[:300]
    out["jornal"][dia] = r

out["atosAchados"] = [{k: a.get(k) for k in ("title", "pubDate", "hierarchyStr", "urlTitle")} for a in achados.values()]
for a in list(achados.values())[:3]:
    try:
        t = texto(get(f"{BASE}/web/dou/-/{a['urlTitle']}"))
        out["atos"].append({"title": a.get("title"), "tamanho": len(t), "inicio": t[:5000],
                            "temBiologico": bool(re.search(r"biol[oó]g|microb|Bacillus|Trichoderma|Beauveria|Metarhizium", t))})
    except Exception as e:
        out["atos"].append({"title": a.get("title"), "erro": str(e)[:200]})

print("RESULTADO_JSON_INICIO"); print(json.dumps(out, ensure_ascii=False, indent=1)); print("RESULTADO_JSON_FIM")

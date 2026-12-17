"""Exploração (só leitura) dos painéis públicos Bioinsumos (CORBIO) e Produtos Biológicos do portal indicadores.agro.gov.br:
descobre os apps Qlik, lista tabelas, campos e os valores dos campos de baixa cardinalidade (situação, status, etapa etc.),
para verificar se há dados de pedidos em análise / fila além dos registros concedidos."""
import json, re
from playwright.sync_api import sync_playwright

PORTAL = "https://indicadores.agro.gov.br/"
BASE_QLIK = "https://mapa-indicadores.agricultura.gov.br/publico/extensions/Fertilizantes/Fertilizantes.html"
CHAVES = ("bioinsum", "biol", "corbio")
UA = "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"

JS_APP = r"""async (appid) => {
  const qlik = await new Promise((ok, err) => require(['js/qlik'], ok, err));
  const app = qlik.openApp(appid, {host: location.hostname,
     prefix: location.pathname.substr(0, location.pathname.toLowerCase().lastIndexOf('/extensions') + 1),
     port: location.port, isSecure: location.protocol === 'https:'});
  const eng = app.model.engineApp;
  const out = {appid};
  try { const al = await eng.getAppLayout(); out.titulo = al.qLayout.qTitle; out.ultimaCarga = al.qLayout.qLastReloadTime; } catch (e) { out.erroLayout = String(e && e.message || e); }
  const tk = await eng.getTablesAndKeys({qcx: 1000, qcy: 1000}, {qcx: 0, qcy: 0}, 30, true, false);
  out.tabelas = tk.qtr.map(t => ({nome: t.qName, linhas: t.qNoOfRows, campos: t.qFields.map(f => [f.qName, f.qnTotalDistinctValues])}));
  const vistos = new Set(); out.valores = {};
  for (const t of tk.qtr) for (const f of t.qFields) {
    if (vistos.has(f.qName)) continue; vistos.add(f.qName);
    if (f.qnTotalDistinctValues > 0 && f.qnTotalDistinctValues <= 40) {
      try {
        const cb = await app.createCube({qDimensions: [{qDef: {qFieldDefs: [f.qName]}, qNullSuppression: true}],
          qMeasures: [{qDef: {qDef: 'Count(1)'}}], qInitialDataFetch: [{qTop: 0, qLeft: 0, qWidth: 2, qHeight: 45}]});
        const L = await cb.getLayout();
        out.valores[f.qName] = L.qHyperCube.qDataPages[0].qMatrix.map(r => [r[0].qText, r[1].qText]);
        app.destroySessionObject(L.qInfo.qId);
      } catch (e) { out.valores[f.qName] = 'erro: ' + String(e && e.message || e); }
    }
  }
  return out;
}"""

resultado = {"links": [], "paginas": [], "apps": []}
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(user_agent=UA); pg = ctx.new_page()
    pg.goto(PORTAL, wait_until="domcontentloaded", timeout=120000); pg.wait_for_timeout(8000)
    links = pg.evaluate("""() => [...document.querySelectorAll('a')].map(a => [a.innerText.trim().replace(/\\s+/g,' '), a.href])""")
    resultado["links"] = links
    alvo = []
    for txt, href in links:
        s = (txt + " " + href).lower()
        if any(k in s for k in CHAVES) and href.startswith("http") and href not in alvo: alvo.append(href)
    appids = {}
    for href in alvo[:8]:
        info = {"url": href, "websockets": [], "iframes": []}
        p2 = ctx.new_page()
        p2.on("websocket", lambda ws, info=info: info["websockets"].append(ws.url))
        try:
            p2.goto(href, wait_until="domcontentloaded", timeout=120000); p2.wait_for_timeout(25000)
            info["final"] = p2.url; info["titulo"] = p2.title()
            info["iframes"] = [f.url for f in p2.frames]
            html = p2.content()
            info["ids_html"] = sorted(set(re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", html)))
            info["texto"] = p2.evaluate("() => document.body.innerText.slice(0, 3000)")
        except Exception as e:
            info["erro"] = str(e)[:300]
        for u in info["websockets"] + info.get("iframes", []):
            m = re.search(r"/app/([0-9a-f-]{36})", u)
            if m: appids[m.group(1)] = href
        for i in info.get("ids_html", []): appids.setdefault(i, href)
        resultado["paginas"].append(info); p2.close()
    # abre cada app pelo mashup público de Fertilizantes (mesmo servidor Qlik)
    p3 = ctx.new_page()
    p3.goto(BASE_QLIK, wait_until="domcontentloaded", timeout=120000); p3.wait_for_timeout(20000)
    for appid, origem in appids.items():
        if appid == "76ef621a-8dc4-48de-8fe0-0aa7e5a47181": continue
        try:
            r = p3.evaluate(JS_APP, appid); r["origem"] = origem; resultado["apps"].append(r)
        except Exception as e:
            resultado["apps"].append({"appid": appid, "origem": origem, "erro": str(e)[:300]})
    b.close()
print("RESULTADO_JSON_INICIO"); print(json.dumps(resultado, ensure_ascii=False)); print("RESULTADO_JSON_FIM")

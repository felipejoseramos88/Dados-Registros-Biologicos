"""Teste: abre o painel público "SIPEAGRO - Fertilizantes" do MAPA num navegador comum (headless),
como qualquer visitante, e lê as tabelas exportáveis da aba "Sipeagro - Produtos" pela própria API
da página (a mesma usada pelo botão "Exportar dados"). Também verifica se a consulta pública do
SIPEAGRO responde. Não faz login e não grava nada no repositório: o resultado vai como artefato."""
import json, os, urllib.request
from playwright.sync_api import sync_playwright

PAINEL = "https://mapa-indicadores.agricultura.gov.br/publico/extensions/Fertilizantes/Fertilizantes.html"
SIPEAGRO = "https://sistemasweb.agricultura.gov.br/sipeagro/"
OBJETOS = []   # tabelas com botão "Exportar dados" no painel
OUT = "saida_teste"
os.makedirs(OUT, exist_ok=True)
rel = {}

try:
    with urllib.request.urlopen(urllib.request.Request(SIPEAGRO, headers={"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}), timeout=30) as r:
        rel["sipeagro_consulta"] = {"status": r.status}
except Exception as e:
    rel["sipeagro_consulta"] = {"erro": str(e)[:300]}

JS = """async (ids) => {
  const qlik = await new Promise((ok, err) => require(['js/qlik'], ok, err));
  const app = qlik.openApp('76ef621a-8dc4-48de-8fe0-0aa7e5a47181', {host: location.hostname,
     prefix: location.pathname.substr(0, location.pathname.toLowerCase().lastIndexOf('/extensions') + 1),
     port: location.port, isSecure: location.protocol === 'https:'});
  const out = {};
  for (const id of ids) {
    try {
      const m = await app.getObject(id);
      const L = await m.getLayout();
      const hc = L.qHyperCube || {};
      const nc = (hc.qSize || {}).qcx || 0, nr = (hc.qSize || {}).qcy || 0;
      const cols = [...(hc.qDimensionInfo || []).map(d => d.qFallbackTitle), ...(hc.qMeasureInfo || []).map(x => x.qFallbackTitle)];
      const rows = [];
      const passo = Math.max(1, Math.floor(10000 / Math.max(nc, 1)));
      for (let top = 0; top < nr && top < 200000; top += passo) {
        const pg = await m.getHyperCubeData('/qHyperCubeDef', [{qTop: top, qLeft: 0, qWidth: nc, qHeight: Math.min(passo, nr - top)}]);
        for (const r of pg[0].qMatrix) rows.push(r.map(c => c.qText));
      }
      const P = await m.getProperties();
      const hd = P.qHyperCubeDef || {};
      const dims = (hd.qDimensions || []).map(d => ({campo: (d.qDef.qFieldDefs || []).join('|'), rotulo: (d.qDef.qFieldLabels || []).join('|'), lib: d.qLibraryId || ''}));
      const meds = (hd.qMeasures || []).map(x => ({def: x.qDef.qDef, rotulo: x.qDef.qLabel || ''}));
      let cubo = null;
      if (!nr && dims.length) {
        const defs = dims.filter(d => d.campo).map(d => ({qDef: {qFieldDefs: [d.campo]}, qNullSuppression: false}));
        const cm = await app.createCube({qDimensions: defs, qMeasures: [], qInitialDataFetch: [{qTop: 0, qLeft: 0, qWidth: defs.length, qHeight: 8}]});
        const CL = await cm.getLayout();
        cubo = {campos: defs.map(d => d.qDef.qFieldDefs[0]), linhas: CL.qHyperCube.qSize.qcy,
                amostra: (CL.qHyperCube.qDataPages[0] || {qMatrix: []}).qMatrix.map(r => r.map(c => c.qText))};
        await app.destroySessionObject(cm.id);
      }
      out[id] = {titulo: L.title || '', tipo: L.qInfo && L.qInfo.qType, linhas: nr, colunas: cols, dados: rows,
                 condicao: hd.qCalcCondition || hd.qCalcCond || null, msgCond: hc.qCalcCondMsg || null, erro: hc.qError || null,
                 dims, meds, cubo};
    } catch (e) { out[id] = {erro: String(e).slice(0, 300)}; }
  }
  const cnt = async (dims) => {
    const cm = await app.createCube({qDimensions: dims.map(f => ({qDef: {qFieldDefs: [f]}, qNullSuppression: false})),
      qMeasures: [{qDef: {qDef: 'Count(DISTINCT FERTILIZANTE_PROD_SIPE_NUM_PRODUTO)'}}],
      qInitialDataFetch: [{qTop: 0, qLeft: 0, qWidth: dims.length + 1, qHeight: 300}]});
    const L = await cm.getLayout(); await app.destroySessionObject(cm.id);
    return {n: L.qHyperCube.qSize.qcy, linhas: (L.qHyperCube.qDataPages[0] || {qMatrix: []}).qMatrix.map(r => r.map(c => c.qText))};
  };
  out._situacao = await cnt(['FERTILIZANTE_PROD_SIPE_SITUACAO_REGISTRO']);
  out._categoria_situacao = await cnt(['FERTILIZANTE_PROD_SIPE_DS_CLASSIFICACA', 'FERTILIZANTE_PROD_SIPE_SITUACAO_REGISTRO']);
  out._campos = (await app.getList('FieldList')).layout ? null : null;
  return out;
}"""

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 1000})
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)[:200]))
    pg.goto(PAINEL, wait_until="domcontentloaded", timeout=90000)
    pg.wait_for_timeout(20000)
    rel["dialogo_erro_qlik"] = pg.locator("text=Unable to connect to the Qlik Sense engine").count() > 0
    pg.screenshot(path=f"{OUT}/painel.png")
    try:
        pg.get_by_role("button", name="Sipeagro - Produtos").click(timeout=10000)
        pg.wait_for_timeout(8000)
        pg.screenshot(path=f"{OUT}/aba_produtos.png", full_page=True)
    except Exception as e:
        rel["aba_produtos"] = str(e)[:200]
    try:
        dados = pg.evaluate(JS, OBJETOS)
        rel["objetos"] = dados
        for k, v in dados.items():
            if isinstance(v, dict) and v.get("dados"):
                json.dump({"colunas": v["colunas"], "dados": v["dados"]}, open(f"{OUT}/{k}.json", "w"), ensure_ascii=False)
    except Exception as e:
        rel["leitura"] = str(e)[:500]
    rel["erros_pagina"] = erros[:10]
    b.close()

json.dump(rel, open(f"{OUT}/relatorio.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(rel, ensure_ascii=False)[:20000])

"""Exploração (só leitura) do painel SIPEAGRO - Fertilizantes: produtos sem situação ("-") ou sem data de concessão,
lidos SEM supressão de nulos, e valores distintos de movimento/natureza das solicitações de estabelecimentos.
Objetivo: verificar se o painel expõe pedidos de registro de produto ainda em andamento."""
import json, collections
from playwright.sync_api import sync_playwright

JS = r"""async () => {
  const qlik = await new Promise((ok, err) => require(['js/qlik'], ok, err));
  const app = qlik.openApp('76ef621a-8dc4-48de-8fe0-0aa7e5a47181', {host: location.hostname,
     prefix: location.pathname.substr(0, location.pathname.toLowerCase().lastIndexOf('/extensions') + 1),
     port: location.port, isSecure: location.protocol === 'https:'});
  const P = 'FERTILIZANTE_PROD_SIPE_', E = 'FERTILIZANTE_ESTAB_SIPE_';
  const tab = async (dims, nulos, lim) => {
    const cb = await app.createCube({qDimensions: dims.map(f => ({qDef: {qFieldDefs: [f]}, qNullSuppression: !nulos})), qMeasures: []});
    const L = await cb.getLayout(); const nr = L.qHyperCube.qSize.qcy, nc = dims.length, passo = Math.floor(9000 / nc), rows = [];
    for (let top = 0; top < Math.min(nr, lim); top += passo) {
      const pg = await cb.getHyperCubeData('/qHyperCubeDef', [{qTop: top, qLeft: 0, qWidth: nc, qHeight: Math.min(passo, nr - top)}]);
      for (const r of pg[0].qMatrix) rows.push(r.map(c => c.qText));
    }
    app.destroySessionObject(L.qInfo.qId); return {nr, rows};
  };
  const out = {};
  // 1) contagem situação x categoria, com nulos
  const c1 = await app.createCube({qDimensions: [P + 'SITUACAO_REGISTRO', P + 'DS_CLASSIFICACA'].map(f => ({qDef: {qFieldDefs: [f]}, qNullSuppression: false})),
     qMeasures: [{qDef: {qDef: 'Count(DISTINCT ' + P + 'NUM_PRODUTO)'}}], qInitialDataFetch: [{qTop: 0, qLeft: 0, qWidth: 3, qHeight: 300}]});
  out.situacaoCategoria = (await c1.getLayout()).qHyperCube.qDataPages[0].qMatrix.map(r => r.map(c => c.qText));
  // 2) produtos com situação '-' ou sem data de concessão (linhas completas, com nulos)
  await app.field(P + 'SITUACAO_REGISTRO').selectMatch('-');
  out.semSituacao = await tab([P + 'NUM_PRODUTO', P + 'DS_CLASSIFICACA', P + 'NM_PRODUTO_SIPE', P + 'SITUACAO_REGISTRO', P + 'DT_CONCESSAO_REGISTRO',
     P + 'NUM_SOLICITACAO_PRODUTO', P + 'CD_REGISTRO_ESTABELECIMENTO', E + 'RAZAO_SOCIAL'], true, 2000);
  await app.clearAll();
  // 3) inoculantes com todos os campos sem supressão de nulos: quantos somem quando há nulos
  await app.field(P + 'DS_CLASSIFICACA').selectValues([{qText: 'INOCULANTE'}]);
  const comNulos = await tab([P + 'NUM_PRODUTO', P + 'SITUACAO_REGISTRO', P + 'DT_CONCESSAO_REGISTRO', P + 'NUM_SOLICITACAO_PRODUTO', P + 'CD_REGISTRO_ESTABELECIMENTO'], true, 20000);
  out.inoculantesComNulos = {total: comNulos.nr, semData: comNulos.rows.filter(r => !/\d\d\/\d\d\/\d{4}/.test(r[2])).slice(0, 300)};
  await app.clearAll();
  // 4) valores distintos de movimento e natureza nas solicitações de estabelecimento
  for (const f of [E + 'DS_MOVIMENTO', E + 'DS_NATUREZA_SOLICITACAO', E + 'SITUACAO_REGISTRO', 'SIPEAGRO_SITUACAO_REGISTRO_ESTABELECIMENTO_TEMP']) {
    try {
      const cb = await app.createCube({qDimensions: [{qDef: {qFieldDefs: [f]}, qNullSuppression: false}], qMeasures: [{qDef: {qDef: 'Count(1)'}}],
        qInitialDataFetch: [{qTop: 0, qLeft: 0, qWidth: 2, qHeight: 60}]});
      out[f] = (await cb.getLayout()).qHyperCube.qDataPages[0].qMatrix.map(r => [r[0].qText, r[1].qText]);
    } catch (e) { out[f] = 'erro ' + e; }
  }
  // 5) lista de todos os campos de produto (para achar algo como etapa/andamento)
  const tk = await app.model.engineApp.getTablesAndKeys({qcx: 1000, qcy: 1000}, {qcx: 0, qcy: 0}, 30, true, false);
  out.tabelas = tk.qtr.map(t => [t.qName, t.qNoOfRows, t.qFields.map(f => f.qName).join(', ')]);
  return out;
}"""
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    for t in range(3):
        try: pg.goto("https://mapa-indicadores.agricultura.gov.br/publico/extensions/Fertilizantes/Fertilizantes.html", wait_until="domcontentloaded", timeout=150000); break
        except Exception:
            if t == 2: raise
    pg.wait_for_timeout(25000)
    r = pg.evaluate(JS); b.close()
print("RESULTADO_JSON_INICIO"); print(json.dumps(r, ensure_ascii=False, indent=1)); print("RESULTADO_JSON_FIM")

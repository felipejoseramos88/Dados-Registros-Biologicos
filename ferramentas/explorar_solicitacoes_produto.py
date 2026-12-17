"""Exploração (só leitura): tabela de classificação por solicitação de produto do painel SIPEAGRO - Fertilizantes.
Verifica se há solicitações de inoculante sem produto concedido (possíveis pedidos em andamento)."""
import json, collections
from playwright.sync_api import sync_playwright
JS = r"""async () => {
  const qlik = await new Promise((ok, err) => require(['js/qlik'], ok, err));
  const app = qlik.openApp('76ef621a-8dc4-48de-8fe0-0aa7e5a47181', {host: location.hostname,
     prefix: location.pathname.substr(0, location.pathname.toLowerCase().lastIndexOf('/extensions') + 1),
     port: location.port, isSecure: location.protocol === 'https:'});
  const P = 'FERTILIZANTE_PROD_SIPE_';
  const dims = [P + 'NUM_SOLICITACAO_PRODUTO', 'AN_SOLICITACAO', 'DS_CLASSIFICACAO', 'DS_INFORMACAO_ADICIONAL', 'DS_DENOMINACAO',
                P + 'NUM_PRODUTO', P + 'DT_CONCESSAO_REGISTRO', P + 'SITUACAO_REGISTRO', P + 'CD_REGISTRO_ESTABELECIMENTO'];
  const cb = await app.createCube({qDimensions: [{qDef: {qFieldDefs: ['DS_CLASSIFICACAO']}}, {qDef: {qFieldDefs: ['AN_SOLICITACAO']}}],
     qMeasures: [{qDef: {qDef: 'Count(DISTINCT ' + P + 'NUM_SOLICITACAO_PRODUTO)'}}, {qDef: {qDef: 'Count(DISTINCT ' + P + 'NUM_PRODUTO)'}},
                 {qDef: {qDef: 'Count(DISTINCT {<' + P + 'NUM_PRODUTO={"*"}>} ' + P + 'NUM_SOLICITACAO_PRODUTO)'}}],
     qInitialDataFetch: [{qTop: 0, qLeft: 0, qWidth: 5, qHeight: 1500}]});
  const rows = (await cb.getLayout()).qHyperCube.qDataPages[0].qMatrix.map(r => r.map(c => c.qText));
  const vals = await app.createCube({qDimensions: [{qDef: {qFieldDefs: ['DS_CLASSIFICACAO']}}], qMeasures: [{qDef: {qDef: 'Count(1)'}}], qInitialDataFetch: [{qTop: 0, qLeft: 0, qWidth: 2, qHeight: 100}]});
  const porAno = (await vals.getLayout()).qHyperCube.qDataPages[0].qMatrix.map(r => r.map(c => c.qText)); const nr = rows.length;
  return {dims: [], nr, rows, porAno};
}"""
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    for t in range(3):
        try: pg.goto("https://mapa-indicadores.agricultura.gov.br/publico/extensions/Fertilizantes/Fertilizantes.html", wait_until="domcontentloaded", timeout=150000); break
        except Exception:
            if t == 2: raise
    pg.wait_for_timeout(25000); r = pg.evaluate(JS); b.close()
out = {"classes": r["porAno"], "classeAno": [x for x in r["rows"] if x[1] in ("2023","2024","2025","2026")]}
print("RESULTADO_JSON_INICIO"); print(json.dumps(out, ensure_ascii=False, indent=1)); print("RESULTADO_JSON_FIM")

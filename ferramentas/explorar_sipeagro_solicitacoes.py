"""Exploração (só leitura) do painel público SIPEAGRO - Fertilizantes: campos disponíveis, registros sem situação,
dados da BioCAZ e de Azospirillum/Nitrospirillum, para avaliar se há informação de pedidos em andamento."""
import json
from playwright.sync_api import sync_playwright
PAINEL = "https://mapa-indicadores.agricultura.gov.br/publico/extensions/Fertilizantes/Fertilizantes.html"
JS = r"""async () => {
  const qlik = await new Promise((ok, err) => require(['js/qlik'], ok, err));
  const app = qlik.openApp('76ef621a-8dc4-48de-8fe0-0aa7e5a47181', {host: location.hostname,
     prefix: location.pathname.substr(0, location.pathname.toLowerCase().lastIndexOf('/extensions') + 1),
     port: location.port, isSecure: location.protocol === 'https:'});
  const out = {};
  const fl = await new Promise(ok => app.getList('FieldList', r => ok(r)));
  out.campos = (fl.qFieldList.qItems || []).map(x => x.qName);
  const cubo = async (dims, n = 400) => {
    const cm = await app.createCube({qDimensions: dims.map(f => ({qDef: {qFieldDefs: [f]}, qNullSuppression: false})), qMeasures: [],
      qInitialDataFetch: [{qTop: 0, qLeft: 0, qWidth: dims.length, qHeight: Math.min(n, Math.floor(9000 / dims.length))}]});
    const L = await cm.getLayout(); await app.destroySessionObject(cm.id);
    return {n: L.qHyperCube.qSize.qcy, linhas: (L.qHyperCube.qDataPages[0] || {qMatrix: []}).qMatrix.map(r => r.map(c => c.qText))};
  };
  const F = 'FERTILIZANTE_PROD_SIPE_';
  const P = ['FERTILIZANTE_ESTAB_SIPE_RAZAO_SOCIAL', 'FERTILIZANTE_ESTAB_SIPE_SG_UF', F + 'NUM_PRODUTO', F + 'DS_CLASSIFICACA', F + 'SITUACAO_REGISTRO', F + 'DT_CONCESSAO_REGISTRO', F + 'NUM_SOLICITACAO_PRODUTO'];
  const datas = out.campos.filter(c => /^FERTILIZANTE_PROD_SIPE_.*(DT_|DATA|SOLIC|SITUA|STATUS|ANALISE|PROTOCOLO)/i.test(c));
  out.camposProdutoDataSituacao = datas;
  // 1) registros de produto sem situação
  await app.field(F + 'SITUACAO_REGISTRO').selectExcluded();
  out.semSituacao = await cubo([...P, ...datas.filter(d => !P.includes(d))], 60);
  await app.clearAll();
  // 2) tudo da BioCAZ (qualquer categoria e situação)
  await app.field('FERTILIZANTE_ESTAB_SIPE_RAZAO_SOCIAL').selectMatch('*BIOCAZ*', false);
  out.biocazProdutos = await cubo([...P, ...datas.filter(d => !P.includes(d))], 200);
  const est = out.campos.filter(c => /^FERTILIZANTE_ESTAB_SIPE_/.test(c));
  out.camposEstab = est;
  out.biocazEstab = await cubo(est.slice(0, 30), 100);
  await app.clearAll();
  // 3) Azospirillum e Nitrospirillum por situação
  for (const g of ['*zospirillum*', '*itrospirillum*']) {
    await app.field('DS_MATERIA_PRIMA_INOCULANTE').selectMatch(g, false);
    out['mp_' + g] = await cubo(['DS_MATERIA_PRIMA_INOCULANTE', ...P], 400);
    await app.clearAll();
  }
  return out;
}"""
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    for t in range(3):
        try: pg.goto(PAINEL, wait_until="domcontentloaded", timeout=120000); break
        except Exception:
            if t == 2: raise
    pg.wait_for_timeout(20000)
    r = pg.evaluate(JS); b.close()
print("RESULTADO_JSON_INICIO"); print(json.dumps(r, ensure_ascii=False)); print("RESULTADO_JSON_FIM")

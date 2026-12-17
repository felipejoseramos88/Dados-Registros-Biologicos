"""Lê, do painel público "SIPEAGRO - Fertilizantes" do MAPA (mesma fonte do botão "Exportar dados" da aba
"Sipeagro - Produtos"), os produtos registrados das categorias INOCULANTE e BIOFERTILIZANTE.
Abre o painel num navegador comum, sem login. Grava dados/sipeagro_produtos_bio.json."""
import json, os, datetime as dt
from playwright.sync_api import sync_playwright

PAINEL = "https://mapa-indicadores.agricultura.gov.br/publico/extensions/Fertilizantes/Fertilizantes.html"
CATEGORIAS = ["INOCULANTE", "BIOFERTILIZANTE"]
F = "FERTILIZANTE_PROD_SIPE_"
CAB = {"cnpj": "FERTILIZANTE_ESTAB_SIPE_CNPJ_MARCARADO", "empresa": "FERTILIZANTE_ESTAB_SIPE_RAZAO_SOCIAL",
       "uf": "FERTILIZANTE_ESTAB_SIPE_SG_UF", "municipio": "FERTILIZANTE_ESTAB_SIPE_NM_MUNICIPIO",
       "regEstab": F + "CD_REGISTRO_ESTABELECIMENTO", "registro": F + "NUM_PRODUTO", "categoria": F + "DS_CLASSIFICACA",
       "nome": F + "NM_PRODUTO_SIPE", "marca": F + "DS_MARCA_COMERCIAL", "natureza": F + "NATUREZA_FISICA",
       "situacao": F + "SITUACAO_REGISTRO", "dataRegistro": F + "DT_CONCESSAO_REGISTRO", "solicitacao": F + "NUM_SOLICITACAO_PRODUTO"}
DET = {"registro": F + "NUM_PRODUTO", "microrganismo": "DS_MATERIA_PRIMA_INOCULANTE", "colecao": "DS_COLECAO_OFICIAL_INOCULANTE",
       "garantia": F + "DS_GARANTIA", "valor": F + "VL_GARANTIA_COMPONENTE_PROD", "unidade": F + "SG_UNIDADE_MEDIDA_SIPE"}
CUL = {"registro": F + "NUM_PRODUTO", "cultura": F + "DS_CULTIVO", "aplicacao": F + "MODO_APLICACAO"}

JS = """async ([cats, cubos]) => {
  const qlik = await new Promise((ok, err) => require(['js/qlik'], ok, err));
  const app = qlik.openApp('76ef621a-8dc4-48de-8fe0-0aa7e5a47181', {host: location.hostname,
     prefix: location.pathname.substr(0, location.pathname.toLowerCase().lastIndexOf('/extensions') + 1),
     port: location.port, isSecure: location.protocol === 'https:'});
  await app.field('FERTILIZANTE_PROD_SIPE_DS_CLASSIFICACA').selectValues(cats.map(c => ({qText: c})), false, true);
  const out = {};
  for (const [nome, campos] of Object.entries(cubos)) {
    const cm = await app.createCube({qDimensions: campos.map(f => ({qDef: {qFieldDefs: [f]}, qNullSuppression: false})), qMeasures: []});
    const L = await cm.getLayout(); const nr = L.qHyperCube.qSize.qcy, nc = campos.length, passo = Math.floor(9000 / nc);
    const rows = [];
    for (let top = 0; top < nr; top += passo) {
      const pg = await cm.getHyperCubeData('/qHyperCubeDef', [{qTop: top, qLeft: 0, qWidth: nc, qHeight: Math.min(passo, nr - top)}]);
      for (const r of pg[0].qMatrix) rows.push(r.map(c => c.qText));
    }
    out[nome] = rows; out['_info_' + nome] = L.qHyperCube.qDimensionInfo.map(d => [d.qFallbackTitle, d.qError || null, d.qCardinal]);
    await app.destroySessionObject(cm.id);
  }
  const fl = await new Promise(ok => app.getList('FieldList', r => ok(r)));
  out._campos = (fl.qFieldList.qItems || []).map(x => x.qName).filter(n => /MARCA|PRODUTO_SIPE|SITUACAO|SOLICITA/i.test(n));
  return out;
}"""

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 1000})
    for tentativa in range(3):
        try:
            pg.goto(PAINEL, wait_until="domcontentloaded", timeout=120000); break
        except Exception:
            if tentativa == 2: raise
    pg.wait_for_timeout(20000)
    raw = pg.evaluate(JS, [CATEGORIAS, {"cab": list(CAB.values()), "det": list(DET.values()), "cul": list(CUL.values())}])
    b.close()

limpa = lambda v: "" if v in ("-", None) else v.strip()
prod = {}
print("info cab:", raw.get("_info_cab")); print("campos:", raw.get("_campos"))
for r in raw["cab"]:
    d = {k: limpa(v) for k, v in zip(CAB, r)}
    if not d["registro"]: continue
    prod.setdefault(d["registro"], d | {"microrganismos": [], "garantias": [], "culturas": [], "aplicacao": []})
for r in raw["det"]:
    d = {k: limpa(v) for k, v in zip(DET, r)}
    p_ = prod.get(d["registro"])
    if not p_: continue
    if d["microrganismo"] and d["microrganismo"] not in p_["microrganismos"]: p_["microrganismos"].append(d["microrganismo"])
    g = " ".join(x for x in (d["garantia"], d["valor"], d["unidade"]) if x)
    if g and g not in p_["garantias"]: p_["garantias"].append(g)
    if d["colecao"]: p_["colecao"] = d["colecao"]
for r in raw["cul"]:
    d = {k: limpa(v) for k, v in zip(CUL, r)}
    p_ = prod.get(d["registro"])
    if not p_: continue
    if d["cultura"] and d["cultura"] not in p_["culturas"]: p_["culturas"].append(d["cultura"])
    if d["aplicacao"] and d["aplicacao"] not in p_["aplicacao"]: p_["aplicacao"].append(d["aplicacao"])

brt = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
os.makedirs("dados", exist_ok=True)
json.dump({"fonte": "MAPA · painel público SIPEAGRO - Fertilizantes (aba Sipeagro - Produtos)", "url": PAINEL,
           "categorias": CATEGORIAS, "lidoEm": brt.strftime("%d/%m/%Y %Hh%M"), "total": len(prod),
           "produtos": sorted(prod.values(), key=lambda x: (x["categoria"], x["empresa"], x["registro"]))},
          open("dados/sipeagro_produtos_bio.json", "w"), ensure_ascii=False, indent=0)
print("produtos:", len(prod), {c: sum(1 for x in prod.values() if x["categoria"] == c) for c in CATEGORIAS},
      "linhas brutas:", {k: len(v) for k, v in raw.items()})

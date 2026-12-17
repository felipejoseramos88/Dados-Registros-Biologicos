"""Prévia (só leitura) de sinais antecipados de registro de inoculantes:
(a) pedidos de marca no INPI (RPI Marcas, XML semanal) na classe 01 com especificação ligada a inoculantes;
(b) estabelecimentos do painel SIPEAGRO - Fertilizantes com atividade ligada a inoculante e solicitação em 2025/2026."""
import io, json, re, collections, zipfile, urllib.request, xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright

UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
TERMOS = re.compile(r"inoculant|azospiril|nitrospiril|bradyrhizob|rhizobium|fixa[cç][aã]o biol[oó]gica|fixadora de nitrog|bioinsum|biofertiliz|micro-?organismos? para (uso )?agr", re.I)
saida = {"inpi": {"rpis": [], "itens": [], "erros": []}, "sipeagro": {}}

# (a) INPI
for n in range(2921, 2903, -1):
    url = f"https://revistas.inpi.gov.br/txt/RM{n}.zip"
    z = None
    for t in range(3):
        try:
            z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read())); break
        except Exception as e:
            err = str(e)[:80]
    if z is None:
        saida["inpi"]["erros"].append(f"{n}: {err}"); continue
    nome = [x for x in z.namelist() if x.lower().endswith(".xml")][0]
    raiz = ET.fromstring(z.read(nome)); data = raiz.get("dataPublicacao") or raiz.get("data") or ""
    saida["inpi"]["rpis"].append([n, data])
    for pr in raiz.iter("processo"):
        cls = [(c.get("codigo"), (c.findtext("especificacao") or "")) for c in pr.iter("classe-nice")]
        if not any(c == "01" and TERMOS.search(esp) for c, esp in cls): continue
        desp = [(d.get("codigo"), d.get("nome")) for d in pr.iter("despacho")]
        tit = [t.get("nome-razao-social") + " (" + (t.get("uf") or t.get("pais") or "") + ")" for t in pr.iter("titular")]
        esp = next(e for c, e in cls if c == "01" and TERMOS.search(e))
        saida["inpi"]["itens"].append({"rpi": n, "data": data, "processo": pr.get("numero"), "deposito": pr.get("data-deposito"),
            "marca": pr.findtext(".//marca/nome") or pr.findtext(".//nome") or "", "apresentacao": (pr.find(".//marca").get("apresentacao") if pr.find(".//marca") is not None else ""), "titulares": tit, "despachos": desp,
            "trecho": TERMOS.search(esp).group(0), "especificacao": esp[:300]})
    if len(saida["inpi"]["rpis"]) >= 12: break

# (b) SIPEAGRO estabelecimentos
JS = r"""async () => {
  const qlik = await new Promise((ok, err) => require(['js/qlik'], ok, err));
  const app = qlik.openApp('76ef621a-8dc4-48de-8fe0-0aa7e5a47181', {host: location.hostname,
     prefix: location.pathname.substr(0, location.pathname.toLowerCase().lastIndexOf('/extensions') + 1),
     port: location.port, isSecure: location.protocol === 'https:'});
  await new Promise(r => setTimeout(r, 3000));
  const tk = await app.model.engineApp.getTablesAndKeys({qcx: 1000, qcy: 1000}, {qcx: 0, qcy: 0}, 30, true, false);
  const todos = [...new Set(tk.qtr.flatMap(t => t.qFields.map(f => f.qName)))];
  const est = todos.filter(f => /ESTAB/i.test(f));
  const quer = ['CD_REGISTRO_ESTABELECIMENTO','RAZAO_SOCIAL','SG_UF','NM_MUNICIPIO','ATIVIDADE','CLASSIFICACAO','CARACTERISTICA_ADICIONAL','NUM_SOLICITACAO','DS_NATUREZA_SOLICITACAO','DS_MOVIMENTO','DT_PRIMEIRO_REGISTRO','DT_ULTIMA_RENOVACAO'].map(f => 'FERTILIZANTE_ESTAB_SIPE_' + f);
  const cb = await app.createCube({qDimensions: quer.map(f => ({qDef: {qFieldDefs: [f]}, qNullSuppression: false})), qMeasures: []});
  const L = await cb.getLayout(); const nr = L.qHyperCube.qSize.qcy, nc = quer.length, passo = Math.floor(9000 / nc); const rows = [];
  for (let top = 0; top < nr && top < 200000; top += passo) {
    const pg = await cb.getHyperCubeData('/qHyperCubeDef', [{qTop: top, qLeft: 0, qWidth: nc, qHeight: Math.min(passo, nr - top)}]);
    for (const r of pg[0].qMatrix) rows.push(r.map(c => c.qText));
  }
  return {campos: est, usados: quer, total: nr, rows};
}"""
try:
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page()
        pg.goto("https://mapa-indicadores.agricultura.gov.br/publico/extensions/Fertilizantes/Fertilizantes.html", wait_until="domcontentloaded", timeout=120000)
        pg.wait_for_timeout(20000); r = pg.evaluate(JS); b.close()
    u = r["usados"]; rows = r["rows"]
    isol = u.index("FERTILIZANTE_ESTAB_SIPE_NUM_SOLICITACAO")
    ino = [x for x in rows if any("INOCUL" in (c or "").upper() for c in x)]
    sel = [x for x in ino if re.search(r"(2025|2026)", x[isol] or "")]
    saida["sipeagro"] = {"usados": u, "linhas": r["total"], "amostra": rows[:5], "comInoculante": len(ino), "inoculante_2025_2026": sel[:500], "n": len(sel),
                         "anosSolic": sorted(collections.Counter((re.findall(r"(\d{4})", x[isol] or "") or ["?"])[-1] for x in ino).items())[-8:]}
except Exception as e:
    saida["sipeagro"]["erro"] = str(e)[:400]

print("RESULTADO_JSON_INICIO"); print(json.dumps(saida, ensure_ascii=False, indent=1)); print("RESULTADO_JSON_FIM")

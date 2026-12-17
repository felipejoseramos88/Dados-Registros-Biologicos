"""Exploração (só leitura) do painel público SIPEAGRO - Fertilizantes: nº da solicitação x data de concessão de todos os
produtos registrados, para estimar o ritmo de numeração e o tempo entre pedido e registro por categoria e UF (SFA)."""
import json, re, statistics as st, datetime as dt, collections
from playwright.sync_api import sync_playwright
PAINEL = "https://mapa-indicadores.agricultura.gov.br/publico/extensions/Fertilizantes/Fertilizantes.html"
JS = r"""async () => {
  const qlik = await new Promise((ok, err) => require(['js/qlik'], ok, err));
  const app = qlik.openApp('76ef621a-8dc4-48de-8fe0-0aa7e5a47181', {host: location.hostname,
     prefix: location.pathname.substr(0, location.pathname.toLowerCase().lastIndexOf('/extensions') + 1),
     port: location.port, isSecure: location.protocol === 'https:'});
  const F = 'FERTILIZANTE_PROD_SIPE_';
  const dims = [F + 'NUM_SOLICITACAO_PRODUTO', F + 'DT_CONCESSAO_REGISTRO', F + 'DS_CLASSIFICACA', F + 'CD_REGISTRO_ESTABELECIMENTO'];
  const cm = await app.createCube({qDimensions: dims.map(f => ({qDef: {qFieldDefs: [f]}, qNullSuppression: true})), qMeasures: []});
  const L = await cm.getLayout(); const nr = L.qHyperCube.qSize.qcy, nc = dims.length, passo = Math.floor(9000 / nc); const rows = [];
  for (let top = 0; top < nr; top += passo) {
    const pg = await cm.getHyperCubeData('/qHyperCubeDef', [{qTop: top, qLeft: 0, qWidth: nc, qHeight: Math.min(passo, nr - top)}]);
    for (const r of pg[0].qMatrix) rows.push(r.map(c => c.qText));
  }
  return rows;
}"""
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    for t in range(3):
        try: pg.goto(PAINEL, wait_until="domcontentloaded", timeout=120000); break
        except Exception:
            if t == 2: raise
    pg.wait_for_timeout(20000)
    rows = pg.evaluate(JS); b.close()
D = lambda s: dt.datetime.strptime(s, "%d/%m/%Y").date()
reg = []
for sol, data, cat, est in rows:
    m = re.match(r"(\d+)/(\d{4})$", sol or "")
    if not m or not re.match(r"\d\d/\d\d/\d{4}$", data or ""): continue
    reg.append((int(m.group(2)), int(m.group(1)), D(data), cat, (est or "")[:2]))
print("linhas:", len(rows), "validas:", len(reg))
saida = {}
for ano in (2024, 2025, 2026):
    xs = sorted((r for r in reg if r[0] == ano), key=lambda r: r[2])
    # fronteira: maior nº de solicitação do ano já concedido até cada semana
    fr = []; mx = 0; sem = collections.OrderedDict()
    for r in xs:
        mx = max(mx, r[1]); k = r[2].isocalendar()[:2]; sem[k] = (r[2].isoformat(), mx)
    saida[f"fronteira_{ano}"] = list(sem.values())
    saida[f"maxnum_{ano}"] = max((r[1] for r in xs), default=0)
# mês de concessão x nº: percentis por categoria INOCULANTE e UF MG
for cat in ("INOCULANTE", None):
    for uf in ("MG", None):
        k = f"{cat or 'TODAS'}_{uf or 'BR'}"
        xs = [r for r in reg if r[0] == 2026 and (cat is None or r[3] == cat) and (uf is None or r[4] == uf)]
        por_mes = collections.defaultdict(list)
        for r in xs: por_mes[r[2].strftime("%Y-%m")].append(r[1])
        saida[k] = {m: [len(v), min(v), int(st.median(v)), max(v)] for m, v in sorted(por_mes.items())}
print("RESULTADO_JSON_INICIO"); print(json.dumps(saida, ensure_ascii=False)); print("RESULTADO_JSON_FIM")

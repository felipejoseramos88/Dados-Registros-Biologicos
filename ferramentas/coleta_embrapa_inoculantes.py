"""Coleta (só leitura) do catálogo público de inoculantes da Embrapa (ATER+ Digital) e cruzamento com a coleta do painel
SIPEAGRO - Fertilizantes do MAPA (dados/sipeagro_produtos_bio.json), para conferência dos registros de inoculantes.
Saída: dados/embrapa_inoculantes.json"""
import json, re, datetime as dt, collections
from playwright.sync_api import sync_playwright

BASE = "https://www.atermaisdigital.cnptia.embrapa.br"
LISTA = BASE + "/web/inoculantes?delta=200&start={}"
UA = "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"
MAX_DETALHES = 300

JS_LISTA = r"""() => {
  const total = (document.body.innerText.match(/(\d+)\s+resultados encontrados/) || [])[1];
  const itens = [...document.querySelectorAll('a[href*="/web/inoculantes/-/"]')].map(a => {
    let c = a; while (c && !c.querySelector('h3')) c = c.parentElement;
    if (!c) return null;
    const ls = c.innerText.split('\n').map(s => s.trim()).filter(Boolean);
    const i = ls.findIndex(s => s.startsWith('Registro do Produto'));
    const reg = (c.querySelector('strong') || {}).innerText || ls[i + 1] || '';
    const fim = ls.lastIndexOf('Acesse');
    const cult = ls.slice(i + 1, fim > 0 ? fim : undefined).filter(s => !s.startsWith('Registro') && s !== reg.trim()).join('; ');
    return {empresa: (c.querySelector('h3') || {}).innerText || '', registro: reg.trim(), cultura: cult, url: a.href};
  }).filter(Boolean);
  return {total: total ? +total : null, itens};
}"""
JS_DET = r"""() => Object.fromEntries([...document.querySelectorAll('p')]
  .map(p => [p.innerText.trim(), p.nextElementSibling ? p.nextElementSibling.innerText.trim() : ''])
  .filter(([k, v]) => k && v && k.length < 40))"""

norm = lambda r: re.sub(r"\s+", "-", (r or "").strip().upper())

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_context(user_agent=UA).new_page()
    itens, total, start = [], None, 1
    while True:
        for t in range(3):
            try: pg.goto(LISTA.format(start), wait_until="domcontentloaded", timeout=90000); break
            except Exception:
                if t == 2: raise
        pg.wait_for_timeout(3000)
        r = pg.evaluate(JS_LISTA); total = total or r["total"]
        novos = [x for x in r["itens"] if x["url"] not in {i["url"] for i in itens}]
        if not novos: break
        itens += novos; start += 1
        if total and len(itens) >= total: break
    print("Embrapa: lidos", len(itens), "de", total)

    sip = json.load(open("dados/sipeagro_produtos_bio.json"))
    s_reg = {norm(x["registro"]): x for x in sip["produtos"]}
    e_reg = collections.OrderedDict()
    for x in itens:
        k = norm(x["registro"])
        e = e_reg.setdefault(k, {"registro": k, "empresa": x["empresa"], "culturas": [], "urls": []})
        if x["cultura"] and x["cultura"] not in e["culturas"]: e["culturas"].append(x["cultura"])
        e["urls"].append(x["url"])

    so_embrapa = [k for k in e_reg if k not in s_reg]
    so_sipeagro = [k for k, v in s_reg.items() if v["categoria"] == "INOCULANTE" and v["situacao"] == "Registrado" and k not in e_reg]
    vencidos_na_embrapa = [k for k in e_reg if k in s_reg and s_reg[k]["situacao"] != "Registrado"]

    for k in (so_embrapa + vencidos_na_embrapa)[:MAX_DETALHES]:
        try:
            pg.goto(e_reg[k]["urls"][0], wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(1200)
            d = pg.evaluate(JS_DET)
            e_reg[k].update({"tipo": d.get("Tipo de Fertilizante", ""), "especie": d.get("Espécie", ""),
                             "uf": d.get("UF", ""), "dataRegistro": d.get("Data de Registro", ""), "garantia": d.get("Garantia", "")})
        except Exception as ex:
            e_reg[k]["erroDetalhe"] = str(ex)[:120]
    b.close()

agora = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
saida = {
    "fonte": "Embrapa · ATER+ Digital · catálogo de inoculantes (dados do MAPA)", "url": BASE + "/web/inoculantes",
    "lidoEm": agora.strftime("%d/%m/%Y %Hh%M"), "totalListagem": total, "linhasLidas": len(itens), "registrosUnicos": len(e_reg),
    "cruzamento": {
        "baseSipeagro": sip.get("lidoEm"), "emAmbas": sum(1 for k in e_reg if k in s_reg),
        "sipeagroInoculanteRegistrado": sum(1 for v in s_reg.values() if v["categoria"] == "INOCULANTE" and v["situacao"] == "Registrado"),
        "emAmbasPorCategoria": dict(collections.Counter(s_reg[k]["categoria"] + " " + s_reg[k]["situacao"] for k in e_reg if k in s_reg)),
        "soEmbrapa": [e_reg[k] for k in so_embrapa],
        "soSipeagroInoculanteRegistrado": [{"registro": k, "empresa": s_reg[k]["empresa"], "dataRegistro": s_reg[k]["dataRegistro"],
                                            "microrganismos": s_reg[k]["microrganismos"]} for k in so_sipeagro],
        "naEmbrapaMasVencidoNoSipeagro": [{"registro": k, "empresa": e_reg[k]["empresa"], "situacaoSipeagro": s_reg[k]["situacao"]} for k in vencidos_na_embrapa],
    },
    "registros": list(e_reg.values()),
}
json.dump(saida, open("dados/embrapa_inoculantes.json", "w"), ensure_ascii=False, indent=1)
c = saida["cruzamento"]
print("únicos Embrapa:", len(e_reg), "| em ambas:", c["emAmbas"], "| só Embrapa:", len(c["soEmbrapa"]),
      "| só SIPEAGRO (inoculante registrado):", len(c["soSipeagroInoculanteRegistrado"]), "| vencidos no SIPEAGRO:", len(c["naEmbrapaMasVencidoNoSipeagro"]))

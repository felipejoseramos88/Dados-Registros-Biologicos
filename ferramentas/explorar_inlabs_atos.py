"""Teste (só leitura): baixa o DOU seção 1 em XML pelo INLABS (Imprensa Nacional), dia a dia,
e localiza os atos de registro do Departamento de Sanidade Vegetal e Insumos Agrícolas / CGAA (MAPA).
Mostra a estrutura dos atos para desenhar a extração dos produtos biológicos registrados.
Login lido dos segredos INLABS_EMAIL e INLABS_SENHA; nada de credencial é impresso."""
import io, os, re, sys, json, time, zipfile, html
from datetime import date, timedelta
import requests

EMAIL, SENHA = os.environ.get("INLABS_EMAIL", ""), os.environ.get("INLABS_SENHA", "")
if not EMAIL or not SENHA:
    print("Segredos INLABS_EMAIL e INLABS_SENHA não configurados no repositório."); sys.exit(1)

ARQ = "dados/dou_atos_cgaa_bruto.json"
anterior = json.load(open(ARQ)) if os.path.exists(ARQ) else {"periodo": [], "atos": [], "diasLidos": []}
lidos = set(anterior.get("diasLidos", []))
INICIO = date.fromisoformat(os.environ.get("INICIO") or (max(lidos) if lidos else "2026-08-14"))
FIM = date.fromisoformat(os.environ.get("FIM", date.today().isoformat()))
s = requests.Session()
s.headers["User-Agent"] = "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"

def logar():
    s.post("https://inlabs.in.gov.br/logar.php", data={"email": EMAIL, "password": SENHA},
           headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=60)
    return s.cookies.get("inlabs_session_cookie")

cookie = logar()
out = {"login": bool(cookie), "periodo": [INICIO.isoformat(), FIM.isoformat()], "dias": {}, "atos": [], "catMapa": {}}
if not cookie:
    print("RESULTADO_JSON_INICIO"); print(json.dumps(out)); print("RESULTADO_JSON_FIM"); sys.exit(1)

BIO = re.compile(r"Bacillus|Trichoderma|Beauveria|Metarhizium|Cordyceps|Isaria|Purpureocillium|Pochonia|"
                 r"Bradyrhizobium|Azospirillum|Pseudomonas|Paecilomyces|v[íi]rus|baculov|Chromobacterium|"
                 r"Streptomyces|Clonostachys|Saccharopolyspora|ferom[oô]nio|extrato|microbiol[oó]g|biol[oó]g", re.I)

d = INICIO
while d <= FIM:
    if d.weekday() < 5:
        nome = f"{d.isoformat()}-DO1.zip"
        url = f"https://inlabs.in.gov.br/index.php?p={d.isoformat()}&dl={nome}"
        r = s.get(url, headers={"Cookie": "inlabs_session_cookie=" + cookie, "origem": "736372697074"}, timeout=180)
        info = {"status": r.status_code, "bytes": len(r.content)}
        if r.status_code == 200 and r.content[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(r.content)); info["xml"] = 0
            for n in z.namelist():
                if not n.lower().endswith(".xml"): continue
                info["xml"] += 1
                x = z.read(n).decode("utf-8", "replace")
                x = re.sub(r"<!\[CDATA\[(.*?)\]\]>", lambda mm: mm.group(1), x, flags=re.S)
                m = re.search(r"<article\b([^>]*)>", x)
                if not m: continue
                at = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
                cat = html.unescape(at.get("artCategory", ""))
                ident = re.search(r"<Identifica>(.*?)</Identifica>", x, re.S)
                ident = html.unescape(re.sub(r"<[^>]+>", "", ident.group(1))).strip() if ident else ""
                if "Agricultura" in cat:
                    chave = cat.split("/")[-1][:80] + " :: " + at.get("artType", "")
                    out["catMapa"][chave] = out["catMapa"].get(chave, 0) + 1
                if re.search(r"Sanidade Vegetal|Agrot[oó]xicos", cat, re.I) and ident.upper().startswith("ATO"):
                    tx = re.search(r"<Texto>(.*?)</Texto>", x, re.S)
                    raw = html.unescape(tx.group(1)) if tx else ""
                    linhas = []
                    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", raw, re.S):
                        cels = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip()
                                for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
                        if any(cels): linhas.append(cels)
                    plano = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw)).strip()
                    out["atos"].append({
                        "data": at.get("pubDate"), "identifica": ident, "categoria": cat, "arquivo": n,
                        "atributos": sorted(at.keys()), "linhasTabela": len(linhas),
                        "linhas": linhas, "linhasBio": [l for l in linhas if BIO.search(" ".join(l))][:15],
                        "texto": plano if not linhas else plano[:3000]})
        elif r.status_code == 200:
            info["inicio"] = r.text[:200]
        out["dias"][d.isoformat()] = info
        if info.get("xml"): lidos.add(d.isoformat())
        time.sleep(1)
    d += timedelta(days=1)

out["catMapa"] = dict(sorted(out["catMapa"].items(), key=lambda kv: -kv[1])[:40])
out["resumo"] = {"diasComArquivo": sum(1 for v in out["dias"].values() if v.get("xml")),
                 "atos": len(out["atos"]), "linhasBio": sum(len(a["linhasBio"]) for a in out["atos"])}
os.makedirs("dados", exist_ok=True)
vistos = {a["arquivo"] for a in out["atos"]}
atos = [a for a in anterior.get("atos", []) if a["arquivo"] not in vistos] + out["atos"]
atos.sort(key=lambda a: (a["data"][6:] + a["data"][3:5] + a["data"][:2], a["identifica"]))
json.dump({"periodo": [min(lidos), max(lidos)] if lidos else [], "diasLidos": sorted(lidos), "atos": atos},
          open(ARQ, "w"), ensure_ascii=False, indent=1)
print("RESULTADO_JSON_INICIO"); print(json.dumps({"resumo": out["resumo"], "catMapa": out["catMapa"]}, ensure_ascii=False)); print("RESULTADO_JSON_FIM")

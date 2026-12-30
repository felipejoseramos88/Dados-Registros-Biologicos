"""Exploração pontual de fonte pública (roda só à mão, em Actions › Explorar fontes). Não grava nada.

Agora: onde o Diário Oficial (INLABS) traz as resoluções da Anvisa com o resultado da avaliação toxicológica e em que formato
elas saem. Imprime só o que está publicado; nenhuma credencial é impressa."""
import html, io, os, re, sys, zipfile
import requests

s = requests.Session(); s.headers["User-Agent"] = "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"
s.post("https://inlabs.in.gov.br/logar.php", data={"email": os.environ["INLABS_EMAIL"], "password": os.environ["INLABS_SENHA"]},
       headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=60)
cookie = s.cookies.get("inlabs_session_cookie")
if not cookie: sys.exit("login não aceito")
H = {"Cookie": "inlabs_session_cookie=" + cookie, "origem": "736372697074"}
txt = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()

for dia in (os.environ.get("DIAS") or "2026-08-24 2026-10-26 2026-11-30").split():
    r = s.get(f"https://inlabs.in.gov.br/index.php?p={dia}", headers=H, timeout=120)
    nomes = sorted(set(re.findall(rf"{dia}[-_A-Za-z0-9]*\.(?:zip|pdf)", r.text)))
    print(f"\n##### {dia}: arquivos na página: {nomes}")
    for nome in [n for n in nomes if n.lower().endswith(".zip") and "DO1" in n.upper()] or [f"{dia}-DO1.zip"]:
        r = s.get(f"https://inlabs.in.gov.br/index.php?p={dia}&dl={nome}", headers=H, timeout=240)
        if r.content[:2] != b"PK": print("  ", nome, "sem arquivo", r.status_code, len(r.content)); continue
        z = zipfile.ZipFile(io.BytesIO(r.content)); xs = [n for n in z.namelist() if n.lower().endswith(".xml")]
        print("  ", nome, len(r.content), "bytes,", len(xs), "xml")
        n = 0
        for a in xs:
            x = z.read(a).decode("utf-8", "replace")
            cat = html.unescape((re.search(r'artCategory="([^"]*)"', x) or [0, ""])[1])
            if "Vigilância Sanitária" not in cat or not re.search(r"toxicol[óo]gic", x, re.I): continue
            x = re.sub(r"<!\[CDATA\[(.*?)\]\]>", lambda m: m.group(1), x, flags=re.S)
            ident = txt((re.search(r"<Identifica>(.*?)</Identifica>", x, re.S) or [0, ""])[1]); corpo = html.unescape((re.search(r"<Texto>(.*?)</Texto>", x, re.S) or [0, ""])[1])
            n += 1; t = txt(corpo)
            print(f"   - {a} · {cat[-90:]} · {ident} · {len(corpo)} caracteres · tabelas {len(re.findall('<table', corpo))} · linhas {len(re.findall('<tr', corpo))} · processos {len(set(re.findall(r'2[0-9]{4}[.][0-9]{6}/[0-9]{4}-[0-9]{2}', t)))}")
            if n <= 3 or re.search(r"agrot[óo]xic", t[:1500], re.I): print("       INÍCIO:", t[:1300]); print("       BRUTO:", re.sub(r"\s+", " ", corpo)[1200:2600]); print("       FIM:", t[-500:])

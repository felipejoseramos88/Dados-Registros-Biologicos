"""Teste: baixa a planilha pública de andamento de processos do Ibama e guarda uma cópia para desenvolver o leitor."""
import http.cookiejar, urllib.request
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
U = "https://ibamagovbr.sharepoint.com/:x:/s/coordenaoCOASP/ER_pvx05o1tLrF431MoL3gIBTMg9LKBn8P4HLDP9qOO5iQ?e=WPyYpo&download=1"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
with op.open(urllib.request.Request(U, headers=UA), timeout=120) as r: b = r.read(); print(r.status, len(b), r.headers.get("Last-Modified"))
open("cconp.xlsx", "wb").write(b)

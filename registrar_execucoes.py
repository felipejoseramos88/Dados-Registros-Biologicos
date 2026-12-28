"""Registra a última execução de cada coleta automática (GitHub Actions) em dados/execucoes.json,
com data e hora de Brasília, resultado e horário agendado. Lê as listas de execuções passadas como argumento (uma por
workflow, saída de `gh api repos/<repo>/actions/workflows/<arquivo>/runs`, para as coletas mensais também aparecerem) e os
arquivos de .github/workflows."""
import glob, json, re, sys
from datetime import datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3))
runs = sorted({r["id"]: r for f in sys.argv[1:] for r in json.load(open(f))["workflow_runs"]}.values(), key=lambda r: r["created_at"], reverse=True)


def brt(iso):
    if not iso:
        return ""
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BRT).strftime("%d/%m/%Y %Hh%M")


agenda = {}
for f in glob.glob(".github/workflows/*.yml"):
    t = open(f, encoding="utf-8").read()
    m = re.search(r"^name:\s*(.+)$", t, re.M)
    if not m or "schedule" not in t:
        continue
    crons = re.findall(r'cron:\s*"([^"]+)"\s*(?:#\s*(.*))?', t)
    agenda[m.group(1).strip()] = [c[1].strip() or c[0] for c in crons]

saida = {}
for r in runs:
    n = r["name"]
    if r.get("head_branch") != "main" or n not in agenda:
        continue
    e = saida.setdefault(n, {"coleta": n, "agenda": agenda[n], "ultima": None, "ultimaComSucesso": None, "falhasSeguidas": 0, "_parou": False})
    item = {"quando": brt(r.get("run_started_at") or r["created_at"]), "origem": {"schedule": "agendada", "push": "após alteração",
            "workflow_run": "após outra coleta", "workflow_dispatch": "manual"}.get(r["event"], r["event"]),
            "resultado": {"success": "concluída", "failure": "falhou", "cancelled": "cancelada"}.get(r.get("conclusion") or "", r["status"]),
            "url": r["html_url"]}
    if e["ultima"] is None:
        e["ultima"] = item
    if r.get("conclusion") == "success":
        e["_parou"] = True
        if e["ultimaComSucesso"] is None:
            e["ultimaComSucesso"] = item
    elif r.get("conclusion") == "failure" and not e["_parou"]:
        e["falhasSeguidas"] += 1
for e in saida.values():
    e.pop("_parou", None)
for n in agenda:
    saida.setdefault(n, {"coleta": n, "agenda": agenda[n], "ultima": None, "ultimaComSucesso": None, "falhasSeguidas": 0})
out = {"geradoEm": datetime.now(BRT).strftime("%d/%m/%Y %Hh%M"), "coletas": sorted(saida.values(), key=lambda e: e["coleta"])}
json.dump(out, open("dados/execucoes.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps([[e["coleta"], (e["ultima"] or {}).get("quando"), (e["ultima"] or {}).get("resultado")] for e in out["coletas"]], ensure_ascii=False))

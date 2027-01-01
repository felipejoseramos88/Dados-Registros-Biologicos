"""Registra a última execução de cada coleta automática (GitHub Actions) em dados/execucoes.json, com data e hora de Brasília, resultado e
horário agendado. É o que a plataforma mostra no log das coletas.

Lê a lista de execuções na API do GitHub (GH_TOKEN e GITHUB_REPOSITORY, dados pelo próprio Actions) e dados/situacao_coletas, onde
executar_coleta.py anota a fonte que não respondeu. Uma execução sem leitura aparece como "fonte sem resposta", com o motivo, mesmo que o
GitHub a mostre como concluída. Se a API do GitHub falhar, a coleta fica com o último registro conhecido: o log nunca impede o cruzamento.
"""
import glob, json, os, pathlib, re, time, urllib.request
from datetime import datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3))
ARQ = pathlib.Path("dados/execucoes.json")
ORIGEM = {"schedule": "agendada", "push": "após alteração", "workflow_run": "após outra coleta", "workflow_dispatch": "manual"}
RESULTADO = {"success": "concluída", "failure": "falhou", "cancelled": "cancelada", "timed_out": "falhou", "in_progress": "em andamento", "queued": "na fila", "pending": "na fila", "waiting": "na fila", "requested": "na fila"}


def data(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def api(caminho):
    erro = None
    for espera in (0, 5, 15, 40):
        time.sleep(espera)
        try:
            req = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{caminho}",
                                         headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
        except Exception as e: erro = e
    raise IOError(f"API do GitHub sem resposta ({erro})")


def agendadas(pasta=".github/workflows"):
    """Workflows com horário: nome -> arquivo, horários (o comentário ao lado do cron) e as coletas que ele roda com executar_coleta.py."""
    out = {}
    for f in sorted(glob.glob(f"{pasta}/*.yml")):
        if os.path.basename(f) == "vigia.yml": continue   # não é fonte de dado: termina com erro de propósito, para mandar o e-mail
        t = pathlib.Path(f).read_text(encoding="utf-8")
        nome, crons = re.search(r"^name:\s*(.+)$", t, re.M), re.findall(r'cron:\s*"([^"]+)"\s*(?:#\s*(.*))?', t)
        if nome and crons:
            out[nome.group(1).strip()] = {"arquivo": os.path.basename(f), "agenda": [c[1].strip() or c[0] for c in crons], "coletas": re.findall(r"executar_coleta\.py\s+(\w+)", t)}
    return out


def resumir(nome, agenda, runs, situacoes, falhou_por_dentro=lambda r: False):
    """runs: execuções desta coleta, em qualquer ordem. situacoes: o que executar_coleta.py anotou das fontes dela.
    falhou_por_dentro(run): a etapa terminou com erro, embora a execução conste como concluída (continue-on-error)."""
    abertas = [s for s in situacoes if s.get("falhasSeguidas")]
    # a última é a que terminou por último (ou a que ainda roda): duas execuções ao mesmo tempo podem terminar fora da ordem em que começaram
    runs = sorted(runs, key=lambda r: (not r.get("conclusion"), r.get("updated_at") or r["created_at"]), reverse=True)

    def item(r, primeira):
        res = RESULTADO.get(r.get("conclusion") or r.get("status") or "", r.get("conclusion") or r.get("status"))
        if str(r["id"]) == os.environ.get("GITHUB_RUN_ID"): res = "concluída"   # é este cruzamento: se o log dele chega à plataforma, ele terminou
        if res == "concluída":
            if any(s.get("execucao") == str(r["id"]) for s in abertas): res = "fonte sem resposta"
            elif primeira and falhou_por_dentro(r): res = "falhou"
        quando = data(r.get("run_started_at") or r["created_at"]).astimezone(BRT)
        return {"quando": quando.strftime("%d/%m/%Y %Hh%M"), "origem": ORIGEM.get(r["event"], r["event"]), "resultado": res, "url": r["html_url"]}

    e = {"coleta": nome, "agenda": agenda, "ultima": None, "ultimaComSucesso": None, "falhasSeguidas": 0}
    seguidas = 0
    for i, r in enumerate(runs):
        it = item(r, i == 0)
        if i == 0: e["ultima"] = it
        # durante uma sequência sem leitura, execução posterior ao início dela não conta como concluída
        leu = it["resultado"] == "concluída" and not any(data(r.get("updated_at") or r["created_at"]) >= data(s["desdeIso"]) for s in abertas)
        if leu: e["ultimaComSucesso"] = it; break
        seguidas += it["resultado"] == "falhou"
    e["falhasSeguidas"] = max([seguidas] + [s["falhasSeguidas"] for s in abertas])
    if abertas: e["motivo"] = " · ".join(dict.fromkeys(s["motivo"] for s in abertas))
    return e


def main():
    antes = {c["coleta"]: c for c in (json.loads(ARQ.read_text(encoding="utf-8")) if ARQ.exists() else {}).get("coletas", [])}
    lidas, saida, sem_api = {}, [], []
    for nome, w in agendadas().items():
        situacoes = [json.loads(p.read_text(encoding="utf-8")) for c in w["coletas"] if (p := pathlib.Path(f"dados/situacao_coletas/{c}.json")).exists()]
        try:
            if sem_api: raise IOError(sem_api[0])   # já falhou nesta execução: não espera de novo por cada coleta
            runs = [r for r in api(f"actions/workflows/{w['arquivo']}/runs?branch=main&per_page=20")["workflow_runs"] if r.get("head_branch") == "main"]
            saida.append(resumir(nome, w["agenda"], runs, situacoes, lambda r: any(j.get("conclusion") == "failure" for j in api(f"actions/runs/{r['id']}/jobs")["jobs"])))
        except Exception as e:
            sem_api.append(str(e))
            saida.append({**{"coleta": nome, "ultima": None, "ultimaComSucesso": None, "falhasSeguidas": 0}, **antes.get(nome, {}), "agenda": w["agenda"]})
    if sem_api: print(f"::warning title=Log das coletas::{sem_api[0]}; {len(sem_api)} coletas ficam com o último registro conhecido")
    out = {"geradoEm": datetime.now(BRT).strftime("%d/%m/%Y %Hh%M"), "coletas": sorted(saida, key=lambda e: e["coleta"])}
    ARQ.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for e in out["coletas"]: print((e["ultima"] or {}).get("quando"), (e["ultima"] or {}).get("resultado"), "·", e["coleta"])


if __name__ == "__main__":
    main()

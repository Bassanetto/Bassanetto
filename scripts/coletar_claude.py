"""Coleta métricas de uso do Claude Code nesta máquina (todas as contas que
usam esta pasta de configuração) e salva só números em dados/claude.json.

Nada de conteúdo sai daqui: nem prompts, nem respostas, nem nomes de projeto
ou caminhos. Só contagens agregadas.

Uso:  python scripts/coletar_claude.py [--push]
  --push  faz commit e push do dados/claude.json (para o GitHub Actions usar)

Pastas lidas: ~/.claude/projects e, se existirem, as de CLAUDE_CONFIG_DIR.
"""

import collections
import datetime as dt
import glob
import json
import os
import subprocess
import sys

FUSO = dt.timezone(dt.timedelta(hours=-3))  # America/Sao_Paulo
PAUSA_MAX = 15 * 60  # intervalo máximo entre mensagens para contar como tempo ativo
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAIDA = os.path.join(RAIZ, "dados", "claude.json")

FERRAMENTAS = {  # nome amigável por ferramenta
    "Bash": "terminal", "PowerShell": "terminal", "Read": "leitura de arquivos", "Grep": "busca no código",
    "Glob": "busca no código", "Write": "edição de arquivos", "Edit": "edição de arquivos",
    "NotebookEdit": "edição de arquivos", "WebFetch": "pesquisa na web", "WebSearch": "pesquisa na web",
    "Agent": "subagentes", "Task": "subagentes",
}


def pastas():
    vistas = []
    for p in [os.path.expanduser("~/.claude"), *os.environ.get("CLAUDE_CONFIG_DIR", "").split(os.pathsep)]:
        p = os.path.join(p, "projects") if p else ""
        if p and os.path.isdir(p) and os.path.abspath(p) not in vistas:
            vistas.append(os.path.abspath(p))
    return vistas


def abrir(caminho):
    if os.name == "nt":  # caminhos longos no Windows
        caminho = "\\\\?\\" + os.path.abspath(caminho)
    return open(caminho, encoding="utf-8", errors="ignore")


def nome_modelo(m):
    # claude-opus-5-5 -> Opus 5.5
    partes = m.replace("claude-", "").split("-")
    if not partes or not partes[0].isalpha():
        return None
    versao = ".".join(p for p in partes[1:] if p.isdigit() and len(p) <= 2)
    return f"{partes[0].capitalize()} {versao}".strip()


INTERNAS = ("mcp__ccd_", "ToolSearch", "Skill", "TodoWrite", "TaskCreate", "TaskUpdate", "AskUserQuestion", "ExitPlanMode")


def ferramenta(nome):
    if nome.startswith(INTERNAS):
        return None
    if nome.startswith("mcp__claude-in-chrome") or nome.startswith("mcp__Claude_Browser"):
        return "navegador"
    if nome.startswith("mcp__"):
        return "conectores"
    return FERRAMENTAS.get(nome, nome)


def coletar():
    sessoes, dias = set(), set()
    respostas, edicoes = 0, 0
    tokens = collections.Counter()
    modelos, ferr, horas = collections.Counter(), collections.Counter(), collections.Counter()
    momentos = []
    for pasta in pastas():
        for arq in glob.glob(os.path.join(pasta, "**", "*.jsonl"), recursive=True):
            try:
                f = abrir(arq)
            except OSError:
                continue
            with f:
                for linha in f:
                    try:
                        d = json.loads(linha)
                    except ValueError:
                        continue
                    tipo = d.get("type")
                    if tipo not in ("user", "assistant"):
                        continue
                    if d.get("sessionId") and not d.get("isSidechain"):
                        sessoes.add(d["sessionId"])
                    if d.get("timestamp"):
                        t = dt.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).astimezone(FUSO)
                        momentos.append(t)
                        dias.add(t.date())
                        horas[t.hour] += 1
                    m = d.get("message")
                    if tipo != "assistant" or not isinstance(m, dict):
                        continue
                    respostas += 1
                    u = m.get("usage") or {}
                    for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
                        tokens[k] += u.get(k) or 0
                    nm = nome_modelo(m.get("model") or "")
                    if nm:
                        modelos[nm] += 1
                    for c in m.get("content") or []:
                        if isinstance(c, dict) and c.get("type") == "tool_use":
                            nome_f = ferramenta(c.get("name", ""))
                            if nome_f:
                                ferr[nome_f] += 1
                            if c.get("name") in ("Write", "Edit", "NotebookEdit"):
                                edicoes += 1

    momentos.sort()
    ativo = sum(s for s in ((b - a).total_seconds() for a, b in zip(momentos, momentos[1:])) if s < PAUSA_MAX)
    # sequência de dias seguidos com Claude, terminando hoje ou ontem
    hoje = dt.datetime.now(FUSO).date()
    d = hoje if hoje in dias else hoje - dt.timedelta(days=1)
    seq = 0
    while d in dias:
        seq += 1
        d -= dt.timedelta(days=1)

    return {
        "atualizado": dt.datetime.now(FUSO).isoformat(timespec="minutes"),
        "desde": min(momentos).date().isoformat() if momentos else None,
        "sessoes": len(sessoes),
        "respostas": respostas,
        "horas_ativas": round(ativo / 3600, 1),
        "dias_ativos": len(dias),
        "sequencia_dias": seq,
        "tokens_gerados": tokens["output_tokens"],
        "tokens_total": sum(tokens.values()),
        "arquivos_editados": edicoes,
        "modelos": dict(modelos.most_common()),
        "ferramentas": dict(ferr.most_common(6)),
        "horas_do_dia": [horas.get(h, 0) for h in range(24)],
    }


def main():
    dados = coletar()
    os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
    with open(SAIDA, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    print(f"✔ {dados['sessoes']} sessões · {dados['horas_ativas']} h ativas · {dados['respostas']} respostas → dados/claude.json")
    if "--push" in sys.argv:
        g = lambda *a: subprocess.run(["git", "-C", RAIZ, *a], check=False, capture_output=True, text=True)
        g("add", SAIDA)
        if g("diff", "--cached", "--quiet").returncode != 0:
            g("commit", "-m", "Atualiza métricas do Claude Code")
            g("pull", "--rebase", "-q")
            r = g("push", "-q")
            print("✔ enviado pro GitHub" if r.returncode == 0 else f"⚠ push falhou: {r.stderr.strip()}")
        else:
            print("nada mudou")


if __name__ == "__main__":
    main()

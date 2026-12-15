"""Gera as artes do perfil (home broker, código C# e álbum) com dados reais,
em versão clara e escura, no visual nativo do GitHub (fundo transparente,
fontes e cores do próprio GitHub).

Fontes:
  - GitHub GraphQL (precisa de GITHUB_TOKEN): contribuições e repositórios
  - WakaTime (perfil público, sem token): horas por linguagem e editor

Uso:  python scripts/gerar_perfil.py [pasta_de_saida]
Só usa a biblioteca padrão do Python.
"""

import json
import os
import sys
import urllib.parse
import urllib.request
from collections import OrderedDict
from datetime import date, datetime, timedelta
from xml.sax.saxutils import escape

GITHUB_USER = "Bassanetto"
WAKATIME_USER = "Bassanetto"
CARREIRA_DESDE = date(2021, 11, 1)  # início como dev (LinkedIn)

MESES = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
NAO_LINGUAGEM = {"JSON", "XML", "Markdown", "YAML", "Text", "Other", "INI", "Git Config", "Docker", "Bash"}

FAIXAS = {  # nome da faixa e "participação" por linguagem
    "C#": ("C# &amp; .NET (Backend Mix)", "CQRS · DDD"),
    "TypeScript": ("TypeScript (feat. Angular)", "Ionic · React Native"),
    "HTML": ("HTML &amp; SCSS", "front-end"),
    "JavaScript": ("JavaScript (Versão Acústica)", "Node.js"),
    "Python": ("Python (Lado B)", "scripts"),
    "Java": ("Java (Faixa da Faculdade)", "POO"),
}
COR_LINGUAGEM = {"C#": "#a371f7", "TypeScript": "#4493f8", "HTML": "#f0883e", "JavaScript": "#d4a72c",
                 "Python": "#3fb950", "Java": "#f85149"}

# Cores do próprio GitHub (Primer) para cada tema
TEMAS = {
    "dark": dict(fg="#f0f6fc", mut="#9198a1", linha="#3d444d", painel="#151b23", borda="#3d444d",
                 laranja="#fb8c00", verde="#3fb950", vermelho="#f85149", trilho="#262c36",
                 kw="#ff7b72", ent="#d2a8ff", str="#a5d6ff", const="#79c0ff", com="#9198a1", var="#ffa657",
                 capa1="#fb8c00", capa2="#61dafb", disco="#010409", sulco="#262c36"),
    "light": dict(fg="#1f2328", mut="#59636e", linha="#d1d9e0", painel="#f6f8fa", borda="#d1d9e0",
                  laranja="#d97000", verde="#1a7f37", vermelho="#cf222e", trilho="#e6eaef",
                  kw="#cf222e", ent="#8250df", str="#0a3069", const="#0550ae", com="#59636e", var="#953800",
                  capa1="#fb8c00", capa2="#61dafb", disco="#1f2328", sulco="#3d444d"),
}
FONTE = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"


# ---------------------------------------------------------------- dados

def http_json(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "perfil-readme", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def graphql(query, token):
    r = http_json("https://api.github.com/graphql", json.dumps({"query": query}).encode(),
                  {"Authorization": f"bearer {token}", "Content-Type": "application/json"})
    if "errors" in r:
        sys.exit(f"Erro no GitHub: {r['errors']}")
    return r["data"]["user"]


def dados_github():
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("Defina GITHUB_TOKEN para consultar o GitHub.")
    anos = range(CARREIRA_DESDE.year, date.today().year + 1)
    por_ano = " ".join(
        f'a{a}: contributionsCollection(from:"{a}-01-01T00:00:00Z", to:"{a}-12-31T23:59:59Z")'
        " { contributionCalendar { totalContributions } }" for a in anos)
    u = graphql(f"""{{ user(login:"{GITHUB_USER}") {{
        repositories(ownerAffiliations:OWNER) {{ totalCount }}
        contributionsCollection {{ contributionCalendar {{ totalContributions
          weeks {{ contributionDays {{ contributionCount date }} }} }} }}
        {por_ano} }} }}""", token)
    cal = u["contributionsCollection"]["contributionCalendar"]
    dias = [(date.fromisoformat(d["date"]), d["contributionCount"])
            for w in cal["weeks"] for d in w["contributionDays"]]
    total_carreira = sum(u[f"a{a}"]["contributionCalendar"]["totalContributions"] for a in anos)
    return {"total": cal["totalContributions"], "dias": dias, "repos": u["repositories"]["totalCount"],
            "total_carreira": total_carreira}


def dados_claude():
    """Commits públicos coautorados com o Claude (busca do GitHub)."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    q = urllib.parse.quote(f'author:{GITHUB_USER} "Co-Authored-By: Claude"')
    try:
        r = http_json(f"https://api.github.com/search/commits?q={q}&sort=author-date&order=asc&per_page=1",
                      headers={"Authorization": f"bearer {token}", "Accept": "application/vnd.github+json"})
        desde = date.fromisoformat(r["items"][0]["commit"]["author"]["date"][:10]) if r["items"] else None
        return {"commits": r["total_count"], "desde": desde}
    except Exception as e:  # a busca às vezes falha por limite; não derruba o resto
        print(f"aviso: busca de commits falhou ({e})")
        return {"commits": None, "desde": None}


def dados_wakatime():
    d = http_json(f"https://wakatime.com/api/v1/users/{WAKATIME_USER}/stats/all_time")["data"]
    return {
        "segundos": d["total_seconds"],
        "linguagens": [(l["name"], l["total_seconds"], l["percent"]) for l in d["languages"]],
        "editores": [(e["name"], e["total_seconds"]) for e in d["editors"]],
        "modelos": [(m["name"], m["percent"]) for m in (d.get("ai_models") or [])],
    }


# ---------------------------------------------------------------- formatação pt-BR

def milhar(n, sep="."):
    return f"{int(n):,}".replace(",", sep)


def horas(seg):
    return milhar(seg // 3600)


def duracao(seg):  # 795:17 (horas:minutos), como duração de faixa
    return f"{int(seg // 3600)}:{int(seg % 3600 // 60):02d}"


def pct(v):
    return f"{v:.1f}".replace(".", ",") + "%"


# ---------------------------------------------------------------- cálculos

def sequencia_atual(dias):
    contagem = dict(dias)
    d = max(contagem)
    if contagem.get(d, 0) == 0:  # hoje ainda sem commit não quebra a sequência
        d -= timedelta(days=1)
    n = 0
    while contagem.get(d, 0) > 0:
        n += 1
        d -= timedelta(days=1)
    return n


def resumir(gh, wk):
    hoje = max(d for d, _ in gh["dias"])
    por_mes = OrderedDict()
    for d, c in gh["dias"]:
        por_mes[(d.year, d.month)] = por_mes.get((d.year, d.month), 0) + c
    langs = [l for l in wk["linguagens"] if l[0] not in NAO_LINGUAGEM]
    top = langs[:3]
    return dict(
        hoje=hoje, meses=list(por_mes.items())[-13:], total=gh["total"], repos=gh["repos"],
        total_carreira=gh["total_carreira"], sequencia=sequencia_atual(gh["dias"]),
        ult30=sum(c for d, c in gh["dias"] if d > hoje - timedelta(days=30)),
        ant30=sum(c for d, c in gh["dias"] if hoje - timedelta(days=60) < d <= hoje - timedelta(days=30)),
        melhor=max(gh["dias"], key=lambda x: x[1]), top=top, ult70=[c for _, c in gh["dias"][-70:]],
        outros=max(0.0, 100 - sum(p for _, _, p in top)), horas_total=wk["segundos"],
        editor=wk["editores"][0] if wk["editores"] else ("VS Code", 0),
        claude_seg=next((s for n, s in wk["editores"] if n == "Claude Code"), 0),
        modelos=wk["modelos"], claude=dados_claude(), cc=dados_claude_code(), dias_lista=gh["dias"],
        anos=(date.today() - CARREIRA_DESDE).days // 365,
    )


def variacao(r, t):
    a, b = r["ult30"], r["ant30"]
    if b == 0:
        return (t["verde"], f"▲ {a} nos últimos 30 dias") if a else (t["mut"], "— nada nos últimos 30 dias")
    v = (a - b) / b * 100
    return (t["verde"], f"▲ +{v:.0f}% nos últimos 30 dias") if v >= 0 else (t["vermelho"], f"▼ {v:.0f}% nos últimos 30 dias")


def estilo_base(t, extra=""):
    return (f"<style>.s{{font-family:{FONTE}}}.m{{font-family:{MONO}}}"
            f".fg{{fill:{t['fg']}}}.mut{{fill:{t['mut']}}}.lar{{fill:{t['laranja']}}}"
            "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
            f"{extra}</style>")


# ---------------------------------------------------------------- arte 1: home broker

def svg_broker(r, t):
    vals = [c for _, c in r["meses"]]
    mx = max(vals) or 1
    x0, x1, base, alt = 8, 470, 230, 130
    passo = (x1 - x0) / (len(vals) - 1)
    pts = [(x0 + i * passo, base - v / mx * alt) for i, v in enumerate(vals)]
    linha = " ".join(f"{x:.0f},{y:.0f}" for x, y in pts)
    lx, ly = pts[-1]
    cor_var, txt_var = variacao(r, t)

    def rot(i):
        (a, m), _ = r["meses"][i]
        return f"{MESES[m-1]}/{str(a)[2:]}" if i in (0, len(vals) - 1) else MESES[m - 1]
    idx = [0, len(vals) // 3, 2 * len(vals) // 3, len(vals) - 1]
    rotulos = "".join(
        f'<text x="{pts[i][0]:.0f}" y="252" text-anchor="{"start" if i == 0 else "end" if i == idx[-1] else "middle"}">{rot(i)}</text>'
        for i in idx)

    barras, y = [], 160
    itens = [(n, p, COR_LINGUAGEM.get(n, t["mut"])) for n, _, p in r["top"]] + [("Outros", r["outros"], t["mut"])]
    for nome, p, cor in itens:
        barras.append(
            f'<text x="540" y="{y}" class="s fg" font-size="13">{escape(nome)}</text>'
            f'<text x="812" y="{y}" text-anchor="end" class="m mut" font-size="12">{pct(p)}</text>'
            f'<rect x="540" y="{y+8}" width="272" height="6" rx="3" fill="{t["trilho"]}"/>'
            f'<rect x="540" y="{y+8}" width="{max(6, 272*p/100):.0f}" height="6" rx="3" fill="{cor}"/>')
        y += 36

    fita = "".join(f'<tspan class="mut">{escape(n.upper())}</tspan><tspan fill="{t["verde"]}"> ▲{horas(s)}h</tspan><tspan class="mut">   ·   </tspan>'
                   for n, s, _ in r["top"])
    fita += (f'<tspan class="mut">{milhar(r["total_carreira"])} CONTRIBUIÇÕES DESDE {CARREIRA_DESDE.year}   ·   '
             f'{r["repos"]} REPOS   ·   50+ MICROSSERVIÇOS   ·   .NET · ANGULAR · AWS · DOCKER   ·   </tspan>')

    num = milhar(r["total"])

    # saldo: tudo desde 2021, e quanto ele rendeu nos últimos 12 meses
    saldo = r["total_carreira"]
    antes = max(saldo - r["total"], 1)
    rend = 100 * r["total"] / antes
    saldo_txt = milhar(saldo)

    # indicadores do pregão (últimos 12 meses fechados + mês atual)
    ult12 = vals[-12:]
    d_melhor, c_melhor = r["melhor"]
    ano = [c for d, c in r["dias_lista"] if d > r["hoje"] - timedelta(days=365)]
    maior = seq = 0
    for c in ano:
        seq = seq + 1 if c else 0
        maior = max(maior, seq)
    indicadores = [
        ("MÁX. MENSAL", milhar(max(ult12))),
        ("MÉDIA/MÊS", milhar(round(sum(ult12) / len(ult12)))),
        ("MELHOR DIA", f"{c_melhor} · {d_melhor.day:02d}/{d_melhor.month:02d}"),
        ("DIAS NO VERDE", f"{sum(1 for c in ano if c)}/{len(ano)}"),
        ("SEQUÊNCIA", f"{r['sequencia']} dias") if r["sequencia"] else ("MAIOR SEQUÊNCIA", f"{maior} dias"),
    ]
    pregao = "".join(
        f'<text x="{8 + i*96}" y="284" class="m mut" font-size="9.5" letter-spacing=".5">{rot_}</text>'
        f'<text x="{8 + i*96}" y="302" class="m fg" font-size="13" font-weight="600">{val}</text>'
        for i, (rot_, val) in enumerate(indicadores))

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="820" height="350" viewBox="0 0 820 350">
<defs>
<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t['laranja']}" stop-opacity=".35"/><stop offset="1" stop-color="{t['laranja']}" stop-opacity="0"/></linearGradient>
<clipPath id="fita"><rect x="0" y="322" width="820" height="28"/></clipPath>
{estilo_base(t, ".linha{stroke-dasharray:1200;animation:d 2.2s ease-out forwards}@keyframes d{from{stroke-dashoffset:1200}to{stroke-dashoffset:0}}"
             ".pulso{animation:p 1.6s infinite}@keyframes p{50%{opacity:.15}}"
             ".fita{transform-box:fill-box;animation:f 40s linear infinite}@keyframes f{to{transform:translateX(-50%)}}")}
</defs>
<text x="8" y="22" class="m lar" font-size="12" font-weight="700">BSNT3</text>
<circle cx="66" cy="18" r="3.5" fill="{t['verde']}" class="pulso"/><text x="75" y="22" class="m" font-size="11" fill="{t['verde']}">AO VIVO</text>
<text x="8" y="68" class="s fg" font-size="40" font-weight="600">{num}</text>
<text x="{18 + 24*len(num)}" y="68" class="s mut" font-size="14">contribuições no último ano</text>
<text x="8" y="92" class="m" font-size="13" fill="{cor_var}">{txt_var}</text>
<g stroke="{t['linha']}" stroke-dasharray="2 4"><line x1="8" y1="100" x2="470" y2="100"/><line x1="8" y1="165" x2="470" y2="165"/></g>
<line x1="8" y1="230" x2="470" y2="230" stroke="{t['linha']}"/>
<polygon fill="url(#area)" points="{linha} {x1},{base} {x0},{base}"/>
<polyline class="linha" fill="none" stroke="{t['laranja']}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" points="{linha}"/>
<circle cx="{lx:.0f}" cy="{ly:.0f}" r="4.5" fill="{t['laranja']}"/><circle cx="{lx:.0f}" cy="{ly:.0f}" r="10" fill="{t['laranja']}" opacity=".3" class="pulso"/>
<text x="{lx-10:.0f}" y="{ly+18:.0f}" text-anchor="end" class="m lar" font-size="11">{vals[-1]}</text>
<g class="m mut" font-size="10">{rotulos}</g>
<text x="540" y="22" class="s mut" font-size="11" font-weight="600" letter-spacing="1">SALDO · DESDE {CARREIRA_DESDE.year}</text>
<text x="540" y="64" class="s fg" font-size="34" font-weight="600">{saldo_txt}</text>
<text x="{550 + 20*len(saldo_txt)}" y="64" class="s mut" font-size="13">contribuições</text>
<text x="540" y="88" class="m" font-size="13" fill="{t['verde']}">▲ +{pct(rend)} em 12 meses</text>
<line x1="540" y1="106" x2="812" y2="106" stroke="{t['linha']}"/>
<text x="540" y="128" class="s mut" font-size="11" font-weight="600" letter-spacing="1">CARTEIRA · {horas(r["horas_total"])} h DE CÓDIGO</text>
{"".join(barras)}
<line x1="8" y1="266" x2="470" y2="266" stroke="{t['linha']}"/>
{pregao}
<g clip-path="url(#fita)"><g class="fita m" font-size="11"><text x="0" y="342">{fita}{fita}</text></g></g>
</svg>'''


# ---------------------------------------------------------------- arte 2: código C# (bloco de código do GitHub)

STACK = [  # do LinkedIn e dos repositórios
    ("Linguagens", ["C#", "TypeScript", "JavaScript", "Python", "Java", "SQL"]),
    ("Backend", [".NET", "Node.js", "REST APIs", "Swagger"]),
    ("Frontend", ["Angular", "React", "Ionic", "React Native", "SCSS"]),
    ("Dados", ["SQL Server", "PostgreSQL", "MySQL"]),
    ("Infra", ["AWS", "Docker", "CI/CD", "Git"]),
    ("Testes", ["Cypress", "TDD", "BDD"]),
    ("Arquitetura", ["Microsserviços", "CQRS", "DDD", "Clean Architecture"]),
]

def svg_codigo(r, t):
    d, c = r["melhor"]

    def ln(n, y):
        return f'<text x="44" y="{y}" text-anchor="end" class="mut">{n}</text>'

    def s(v):
        return f'<tspan fill="{t["str"]}">"{v}"</tspan>'

    def arr(*vs):
        return '<tspan class="fg">[</tspan>' + '<tspan class="fg">, </tspan>'.join(s(v) for v in vs) + '<tspan class="fg">];</tspan>'

    kw = lambda v: f'<tspan fill="{t["kw"]}">{v}</tspan>'
    ent = lambda v: f'<tspan fill="{t["ent"]}">{v}</tspan>'
    var = lambda v: f'<tspan fill="{t["var"]}">{v}</tspan>'
    num = lambda v: f'<tspan fill="{t["const"]}">{v}</tspan>'
    com = lambda v: f'<tspan fill="{t["com"]}">{v}</tspan>'
    fg = lambda v: f'<tspan class="fg">{v}</tspan>'

    linhas = [
        f'{kw("namespace")}{fg(" Sorocaba.SP;")}',
        "",
        com(f"// compilando desde {CARREIRA_DESDE.year}, sem warnings (quase)"),
        f'{kw("public record")} {ent("Developer")}{fg("(")}{kw("string")} {var("Nome")} {fg("=")} {s("Gustavo Bassanetto")}{fg(")")}',
        fg("{"),
        *[f'    {kw("public string")}{fg("[]")} {var(nome.ljust(11))} {fg("=&gt;")} {arr(*itens)}' for nome, itens in STACK],
        "",
        f'    {kw("public int")} {var("MicrosservicosEntregues")} {fg("=&gt;")} {num("50")}{fg(";")}  {com("// plataforma de onboarding, do zero")}',
        f'    {kw("public int")} {var("Contribuicoes")}           {fg("=&gt;")} {num(milhar(r["total_carreira"], "_"))}{fg(";")}  {com(f"// no GitHub, desde {CARREIRA_DESDE.year}")}',
        f'    {kw("public int")} {var("SequenciaAtual")}          {fg("=&gt;")} {num(r["sequencia"])}{fg(";")}     {com("// dias seguidos 🔥")}',
        f'    {kw("public")} {ent("DateOnly")} {var("MelhorDia")}          {fg("=&gt;")} {kw("new")}{fg("(")}{num(d.year)}{fg(", ")}{num(d.month)}{fg(", ")}{num(d.day)}{fg(");")} {com(f"// {c} contribuições")}',
        fg("}"),
    ]
    y0, lh = 64, 21
    corpo = "".join(ln(i + 1, y0 + i * lh) + (f'<text x="62" y="{y0 + i*lh}" xml:space="preserve">{l}</text>' if l else "")
                    for i, l in enumerate(linhas))
    altura = y0 + len(linhas) * lh + 4
    cy = y0 + (len(linhas) - 1) * lh
    ed_nome, ed_seg = r["editor"]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="820" height="{altura}" viewBox="0 0 820 {altura}">
<defs>{estilo_base(t, ".cur{animation:c 1.1s steps(1) infinite}@keyframes c{50%{opacity:0}}")}</defs>
<rect x=".5" y=".5" width="819" height="{altura-1}" rx="6" fill="{t['painel']}" stroke="{t['borda']}"/>
<path d="M.5 36.5h819" stroke="{t['borda']}"/>
<text x="16" y="23" class="s fg" font-size="12" font-weight="600">Bassanetto.cs</text>
<text x="804" y="23" text-anchor="end" class="s mut" font-size="12">{len(linhas)} linhas · C# · {horas(ed_seg)} h no {escape(ed_nome)}</text>
<g class="m" font-size="13">{corpo}</g>
<rect x="72" y="{cy-12}" width="2" height="15" fill="{t['laranja']}" class="cur"/>
</svg>'''


# ---------------------------------------------------------------- arte 3: álbum

def svg_album(r, t):
    faixas, y = [], 118
    for i, (nome, seg, _) in enumerate(r["top"], 1):
        titulo, sub = FAIXAS.get(nome, (escape(nome), ""))
        cor = f'fill="{t["laranja"]}" font-weight="600"' if i == 1 else 'class="fg"'
        faixas.append(f'<text x="300" y="{y}" class="mut m" font-size="12">{i:02d}</text><text x="328" y="{y}" {cor}>{titulo}</text>'
                      f'<text x="640" y="{y}" class="mut" font-size="12">{sub}</text><text x="812" y="{y}" text-anchor="end" class="m mut" font-size="12">{duracao(seg)}</text>')
        y += 26
    n = len(r["top"])
    for i, (titulo, sub, dur) in enumerate([
            ("50 Microsserviços (Ao Vivo na AWS)", "Docker · CI/CD", "∞"),
            (f"{milhar(r['total'])} Contribuições (Remix {r['hoje'].year})", "faixa bônus", "12m")], n + 1):
        faixas.append(f'<text x="300" y="{y}" class="mut m" font-size="12">{i:02d}</text><text x="328" y="{y}" class="fg">{escape(titulo)}</text>'
                      f'<text x="640" y="{y}" class="mut" font-size="12">{sub}</text><text x="812" y="{y}" text-anchor="end" class="m mut" font-size="12">{dur}</text>')
        y += 26

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="820" height="260" viewBox="0 0 820 260">
<defs>
<linearGradient id="capa" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{t['capa1']}"/><stop offset="1" stop-color="{t['capa2']}"/></linearGradient>
{estilo_base(t, ".b{transform-box:fill-box;transform-origin:bottom;animation:eq .9s ease-in-out infinite}@keyframes eq{0%,100%{transform:scaleY(.3)}50%{transform:scaleY(1)}}"
             ".disco{transform-origin:150px 128px;animation:g 6s linear infinite}@keyframes g{to{transform:rotate(360deg)}}")}
</defs>
<g class="disco"><circle cx="150" cy="128" r="104" fill="{t['disco']}"/><circle cx="150" cy="128" r="88" fill="none" stroke="{t['sulco']}"/><circle cx="150" cy="128" r="70" fill="none" stroke="{t['sulco']}"/><circle cx="150" cy="128" r="16" fill="{t['laranja']}"/></g>
<rect x="8" y="24" width="208" height="208" rx="6" fill="url(#capa)"/>
<text x="26" y="186" class="s" font-size="32" font-weight="800" fill="#0d1117">FULL</text><text x="26" y="218" class="s" font-size="32" font-weight="800" fill="#0d1117">STACK</text>
<text x="200" y="48" text-anchor="end" class="m" font-size="12" fill="#0d1117">{{ }}</text>
<text x="300" y="38" class="s mut" font-size="11" font-weight="600" letter-spacing="1">ÁLBUM · {CARREIRA_DESDE.year}–{r["hoje"].year}</text>
<text x="300" y="70" class="s fg" font-size="26" font-weight="700">Full-stack <tspan class="mut" font-size="16" font-weight="400">(Deluxe Edition)</tspan></text>
<g transform="translate(300 80)"><rect class="b" x="0" width="3" height="12" rx="1" fill="{t['laranja']}"/><rect class="b" x="5" width="3" height="12" rx="1" fill="{t['laranja']}" style="animation-delay:.2s"/><rect class="b" x="10" width="3" height="12" rx="1" fill="{t['laranja']}" style="animation-delay:.45s"/></g>
<text x="320" y="91" class="s mut" font-size="12">{n+2} faixas · {horas(r["horas_total"])} h de código · tocando agora: <tspan class="lar">dotnet run</tspan></text>
<g class="s" font-size="13">{"".join(faixas)}</g>
</svg>'''


# ---------------------------------------------------------------- apresentação

CHIPS = ["C#", ".NET", "Angular", "TypeScript", "AWS", "Docker", "PostgreSQL"]
INTRO = [
    "Passei quatro anos na Milanezi e Rodrigues construindo do zero uma plataforma",
    "de onboarding com mais de 50 microsserviços. Gosto de back-end bem arquitetado,",
    "com CQRS, DDD e clean architecture, e também curto front com Angular e mobile.",
]


def svg_intro(r, t):
    # mini mapa de contribuições das últimas 10 semanas (dado real)
    vals = r["ult70"]
    mx = max(vals) or 1
    quad = []
    for i, v in enumerate(vals):
        col, lin = divmod(i, 7)
        if v == 0:
            cor, op = t["trilho"], 1
        else:
            cor, op = t["laranja"], (.35, .6, .8, 1)[min(3, int(v / mx * 4))]
        quad.append(f'<rect x="{620 + col*19}" y="{70 + lin*19}" width="15" height="15" rx="3" fill="{cor}" opacity="{op}"'
                    f' class="q" style="animation-delay:{i*0.012:.2f}s"/>')

    chips, x = [], 8
    for c in CHIPS:
        w = 18 + 7.4 * len(c)
        chips.append(f'<rect x="{x:.0f}" y="226" width="{w:.0f}" height="26" rx="13" fill="{t["painel"]}" stroke="{t["borda"]}"/>'
                     f'<text x="{x + w/2:.0f}" y="243" text-anchor="middle" class="m fg" font-size="12">{escape(c)}</text>')
        x += w + 8

    paragrafo = "".join(f'<text x="8" y="{160 + i*21}" class="s mut" font-size="14">{escape(l)}</text>' for i, l in enumerate(INTRO))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="820" height="260" viewBox="0 0 820 260">
<defs>{estilo_base(t, ".cur{animation:c 1.1s steps(1) infinite}@keyframes c{50%{opacity:0}}"
                     ".q{animation:a .5s ease-out both}@keyframes a{from{opacity:0}}")}</defs>
<text x="8" y="24" class="m lar" font-size="13">// oi, eu sou o</text><rect x="128" y="12" width="7" height="15" fill="{t['laranja']}" class="cur"/>
<text x="6" y="70" class="s fg" font-size="40" font-weight="700">Gustavo Bassanetto</text>
<text x="8" y="104" class="s fg" font-size="17">Dev full-stack há {r["anos"]} anos, hoje na <tspan class="lar" font-weight="600">Warren Investimentos</tspan></text>
<text x="8" y="124" class="s mut" font-size="13">Sorocaba/SP · via Cedro Technologies · escrevo muito C# e TypeScript</text>
{paragrafo}
{"".join(chips)}
{"".join(quad)}
<text x="620" y="56" class="m mut" font-size="10" letter-spacing="1">ÚLTIMAS 10 SEMANAS</text>
<text x="806" y="222" text-anchor="end" class="m mut" font-size="10">{sum(vals)} contribuições</text>
</svg>'''


SECOES = {
    "secao-1": ("01", "SOBRE", "Em C#", ["Se eu fosse uma classe, seria essa."]),
    "secao-2": ("02", "MERCADO", "Como anda o código",
                ["Trabalho com mercado financeiro, então acompanho meu GitHub como um ativo:",
                 "contribuições mês a mês e onde investi minhas horas de código, segundo a WakaTime."]),
    "secao-3": ("03", "PLAYLIST", "Trilha sonora",
                ["Se a carreira fosse um álbum, seria esse. Logo abaixo, o que está tocando de verdade."]),
    "secao-4": ("04", "PARCERIA", "Com o Claude",
                ["Uma sessão de verdade: foi assim que este perfil nasceu."]),
    "secao-5": ("05", "CONTATO", "Bora conversar", ["Me chama em qualquer um desses."]),
}


def svg_secao(numero, rotulo, titulo, linhas, t):
    alt = 66 + 20 * len(linhas)
    sub = "".join(f'<text x="18" y="{70 + i*20}" class="s mut" font-size="14">{escape(l)}</text>' for i, l in enumerate(linhas))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="820" height="{alt}" viewBox="0 0 820 {alt}">
<defs>{estilo_base(t, ".bar{transform-box:fill-box;transform-origin:top;animation:b .6s ease-out both}@keyframes b{from{transform:scaleY(0)}}")}</defs>
<rect x="2" y="4" width="3" height="{alt-12}" rx="1.5" fill="{t['laranja']}" class="bar"/>
<text x="18" y="18" class="m" font-size="11" letter-spacing="1"><tspan class="lar" font-weight="700">{numero}</tspan><tspan class="mut"> / {rotulo}</tspan></text>
<text x="17" y="46" class="s fg" font-size="22" font-weight="600">{escape(titulo)}</text>
<line x1="{24 + 12.2*len(titulo):.0f}" y1="39" x2="812" y2="39" stroke="{t['linha']}"/>
{sub}
</svg>'''


BOTOES = {"linkedin": "LinkedIn", "email": "E-mail", "instagram": "Instagram", "discord": "Discord"}


def svg_botao(rotulo, t):
    w = 150
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="40" viewBox="0 0 {w} 40">
<defs>{estilo_base(t)}</defs>
<rect x=".5" y=".5" width="{w-1}" height="39" rx="8" fill="{t['painel']}" stroke="{t['borda']}"/>
<text x="16" y="25" class="s fg" font-size="14" font-weight="600">{rotulo}</text>
<text x="{w-16}" y="25" text-anchor="end" class="s lar" font-size="15">↗</text>
</svg>'''


# ---------------------------------------------------------------- arte: parceria com o Claude

SPRITE = [  # Claudinho em pixel art (e = olho)
    "..#######..",
    ".#########.",
    ".##e###e##.",
    ".##e###e##.",
    "###########",
    ".#########.",
]
CICLO = 14  # segundos do ciclo de ações (aceno, digitação, caça ao bug)


def compacto(n):
    for lim, suf in ((1e9, " bi"), (1e6, " mi"), (1e3, " mil")):
        if n >= lim:
            return f"{n/lim:.1f}".replace(".", ",").replace(",0", "") + suf
    return str(int(n))


def dados_claude_code():
    caminho = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dados", "claude.json")
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return None


def estado_claudinho(r):
    ultimo = max((d for d, c in r["dias_lista"] if c > 0), default=None)
    if ultimo is None or (r["hoje"] - ultimo).days >= 3:
        return "dormindo"
    if (r["hoje"] - r["melhor"][0]).days <= 7:
        return "festa"
    return "feliz"


def claudinho(ox, oy, p, t, estado):
    corpo, olhos = [], []
    for lin, linha in enumerate(SPRITE):
        for col, ch in enumerate(linha):
            x, y = ox + col * p, oy + lin * p
            if ch == "#":
                corpo.append(f'<rect x="{x}" y="{y}" width="{p}" height="{p}"/>')
            elif ch == "e":
                if estado == "dormindo":  # olhos fechados: só um tracinho
                    corpo.append(f'<rect x="{x}" y="{y}" width="{p}" height="{p}"/>')
                    if lin == 3:
                        olhos.append(f'<rect x="{x - 2}" y="{y + 3}" width="{p + 4}" height="3"/>')
                else:
                    olhos.append(f'<rect x="{x}" y="{y}" width="{p}" height="{p}"/>')
    classe_olho = "" if estado == "dormindo" else ' class="olho"'
    return (f'<g class="pulo"><g class="boneco" shape-rendering="crispEdges"><g fill="{t["laranja"]}">{"".join(corpo)}</g>'
            f'<g class="olhar"><g{classe_olho} fill="{t["disco"]}">{"".join(olhos)}</g></g></g></g>')


def extras_claudinho(t, estado, topo, coruja):
    ox = 650
    partes = []
    if coruja:  # caneca de café no parapeito, com fumacinha
        partes.append(
            f'<g shape-rendering="crispEdges"><rect x="604" y="{topo-18}" width="22" height="18" fill="{t["fg"]}"/>'
            f'<rect x="608" y="{topo-14}" width="14" height="4" fill="{t["laranja"]}"/>'
            f'<rect x="626" y="{topo-14}" width="6" height="3" fill="{t["fg"]}"/><rect x="629" y="{topo-14}" width="3" height="9" fill="{t["fg"]}"/>'
            f'<rect x="626" y="{topo-8}" width="6" height="3" fill="{t["fg"]}"/></g>'
            f'<path class="fumaca" d="M610 {topo-24} q4 -6 0 -12 q-4 -6 0 -12" fill="none" stroke="{t["mut"]}" stroke-width="2" stroke-linecap="round"/>'
            f'<path class="fumaca f2" d="M619 {topo-24} q4 -6 0 -12 q-4 -6 0 -12" fill="none" stroke="{t["mut"]}" stroke-width="2" stroke-linecap="round"/>')
    if estado == "dormindo":
        partes.append("".join(
            f'<text x="{ox + 112 + i*12}" y="{topo - 40 - i*12}" class="m mut zz" font-size="{12 + i*3}" style="animation-delay:{i*0.8}s">z</text>'
            for i in range(3)))
    else:
        # bugzinho andando pela borda até ser pego
        partes.append(
            f'<g class="bug" shape-rendering="crispEdges" fill="{t["verde"]}">'
            f'<rect x="778" y="{topo-12}" width="8" height="4"/><rect x="774" y="{topo-8}" width="16" height="4"/>'
            f'<rect x="774" y="{topo-4}" width="4" height="4"/><rect x="786" y="{topo-4}" width="4" height="4"/>'
            f'<rect x="776" y="{topo-14}" width="2" height="2"/><rect x="786" y="{topo-14}" width="2" height="2"/></g>'
            f'<text x="770" y="{topo-26}" class="s pego" font-size="14" font-weight="700" fill="{t["verde"]}">✓ bug!</text>')
    if estado == "festa":
        cores = [t["laranja"], t["capa2"], t["verde"], t["ent"]]
        partes.append("".join(
            f'<rect class="confete" x="{ox - 20 + (i*37) % 150}" y="{topo - 80}" width="5" height="5" fill="{cores[i % 4]}" '
            f'style="animation-delay:{(i*0.37) % 2.4:.2f}s"/>' for i in range(14)))
    return "".join(partes)


def maos(t, topo, estado):
    cls = ("", "") if estado == "dormindo" else (' class="mao m1"', ' class="mao m2"')
    return (f'<g class="pulo"><g fill="{t["laranja"]}" shape-rendering="crispEdges">'
            f'<rect{cls[0]} x="660" y="{topo-4}" width="20" height="9"/><rect{cls[1]} x="740" y="{topo-4}" width="20" height="9"/></g></g>')


def svg_claude(r, t):
    cc = r["cc"] or {}
    estado = estado_claudinho(r)
    cl = r["claude"]
    commits = cl["commits"] if cl["commits"] is not None else "vários"
    desde_iso = cc.get("desde")
    desde = date.fromisoformat(desde_iso) if desde_iso else cl["desde"]
    desde_txt = f'{MESES[desde.month - 1].lower()}/{desde.year}' if desde else "agora"

    horas_dia = cc.get("horas_do_dia") or [0] * 24
    pico = max(range(24), key=lambda h: horas_dia[h]) if any(horas_dia) else 22
    coruja = pico >= 20 or pico <= 3
    modelos = cc.get("modelos") or {m: p for m, p in r["modelos"]}
    total_mod = sum(modelos.values()) or 1
    ferr = cc.get("ferramentas") or {}
    fav, fav_n = next(iter(ferr.items()), ("terminal", 0))

    ok = f'<tspan fill="{t["verde"]}">✓</tspan>'
    seta = '<tspan class="mut">  ⎿ </tspan>'
    voce = lambda s: f'<tspan class="lar" font-weight="700">&gt; </tspan><tspan class="fg">{s}</tspan>'
    claude = lambda s: f'<tspan class="lar">● </tspan><tspan class="fg">{s}</tspan>'

    topo, lh = 96, 22
    y = topo + 60
    blocos, atraso = [], 0.4

    def linha(conteudo):
        nonlocal y, atraso
        blocos.append(f'<text x="28" y="{y}" class="m l" font-size="13" style="animation-delay:{atraso:.2f}s" xml:space="preserve">{conteudo}</text>')
        y += lh
        atraso += 0.4

    linha(voce("bora deixar meu README do GitHub mais bonito?"))
    linha(claude("Bora! Li seu LinkedIn, testei cada widget e desenhei tudo do zero."))
    linha(f'{seta}{ok}<tspan class="mut"> {r["artes"]} artes geradas · {commits} commits coautorados · juntos desde {desde_txt}</tspan>')
    y += 10
    linha(voce("/stats"))

    # ---- painel /stats
    py = y - 6
    painel = [f'<g class="l" style="animation-delay:{atraso:.2f}s">',
              f'<rect x="28" y="{py}" width="764" height="196" rx="6" fill="none" stroke="{t["borda"]}" stroke-dasharray="3 3"/>']
    tiles = [(f'{cc.get("horas_ativas", r["claude_seg"]/3600):.0f} h', "juntos no Claude Code"),
             (str(cc.get("sessoes", "—")), "sessões"),
             (compacto(cc["respostas"]) if cc else "—", "respostas"),
             (compacto(cc["tokens_gerados"]) if cc else "—", "tokens gerados")]
    for i, (v, rot) in enumerate(tiles):
        x = 44 + i * 186
        painel.append(f'<text x="{x}" y="{py+40}" class="s lar" font-size="26" font-weight="600">{v}</text>'
                      f'<text x="{x}" y="{py+60}" class="s mut" font-size="12">{rot}</text>')
    painel.append(f'<line x1="44" y1="{py+78}" x2="776" y2="{py+78}" stroke="{t["linha"]}"/>')

    # horário favorito: 24 barrinhas
    hy = py + 100
    painel.append(f'<text x="44" y="{hy}" class="m mut" font-size="11" letter-spacing="1">HORÁRIO FAVORITO · <tspan class="lar">{pico}h</tspan>{" · CORUJA 🦉" if coruja else ""}</text>')
    mx = max(horas_dia) or 1
    for h, v in enumerate(horas_dia):
        alt = max(2, 54 * v / mx)
        cor = t["laranja"] if h == pico else t["laranja"]
        op = 1 if h == pico else 0.25 + 0.5 * v / mx
        painel.append(f'<rect x="{44 + h*15}" y="{hy + 66 - alt:.0f}" width="11" height="{alt:.0f}" rx="2" fill="{cor}" opacity="{op:.2f}"/>')
    painel.append("".join(f'<text x="{44 + h*15}" y="{hy+82}" class="m mut" font-size="10">{h}h</text>' for h in (0, 6, 12, 18)))

    # modelos e ferramenta favorita
    mxo = 440
    painel.append(f'<text x="{mxo}" y="{hy}" class="m mut" font-size="11" letter-spacing="1">MODELOS</text>')
    cores = [t["laranja"], t["capa2"], t["mut"], t["ent"]]
    x, legenda = mxo, []
    for i, (nome, n) in enumerate(list(modelos.items())[:4]):
        w = 336 * n / total_mod
        painel.append(f'<rect x="{x:.1f}" y="{hy+12}" width="{max(w, 2):.1f}" height="10" fill="{cores[i]}"/>')
        legenda.append(f'<tspan fill="{cores[i]}">■</tspan><tspan class="mut"> {escape(nome)} {100*n/total_mod:.0f}%   </tspan>')
        x += w
    painel.append(f'<text x="{mxo}" y="{hy+40}" class="s" font-size="12">{"".join(legenda)}</text>')
    painel.append(f'<text x="{mxo}" y="{hy+64}" class="s fg" font-size="13">Ferramenta favorita: <tspan class="lar" font-weight="600">{escape(fav)}</tspan><tspan class="mut"> · {compacto(fav_n)} usos</tspan></text>')
    if cc:
        painel.append(f'<text x="{mxo}" y="{hy+84}" class="s mut" font-size="12">{milhar(cc["arquivos_editados"])} arquivos editados · {cc["dias_ativos"]} dias juntos · {cc["sequencia_dias"]} seguidos</text>')
    painel.append("</g>")
    y = py + 196 + 28
    atraso += 0.6

    humor = {"dormindo": "Zzz… (você sumiu uns dias. Bora voltar a codar?)",
             "festa": "Agora é festa: dia recorde essa semana! 🎉 Sigo aqui em cima, de olho.",
             "feliz": "Agora é só codar. Eu fico aqui em cima, de olho. 👀"}[estado]
    linha(voce("e agora?"))
    linha(claude(humor))
    yc = y - lh
    altura = y + 4
    texto_final = "● " + humor

    t_ciclo = CICLO
    anim = (
        ".boneco{animation:bob 2.4s ease-in-out infinite}@keyframes bob{50%{transform:translateY(-3px)}}"
        ".olho{transform-box:fill-box;transform-origin:center;animation:pisca 4s infinite}@keyframes pisca{0%,92%,100%{transform:scaleY(1)}95%{transform:scaleY(.15)}}"
        f".l{{animation:surge .35s ease-out both}}@keyframes surge{{from{{opacity:0;transform:translateY(4px)}}to{{opacity:1;transform:none}}}}"
        f".cur{{animation:surge .1s {atraso:.2f}s both,c 1.1s {atraso + .1:.2f}s steps(1) infinite}}@keyframes c{{50%{{fill-opacity:0}}}}"
        ".fumaca{animation:fum 2.6s ease-out infinite;opacity:0}.f2{animation-delay:1.3s}@keyframes fum{0%{opacity:0;transform:translateY(4px)}30%{opacity:.8}100%{opacity:0;transform:translateY(-10px)}}"
    )
    if estado == "dormindo":
        anim += ".zz{opacity:0;animation:zz 2.4s ease-out infinite}@keyframes zz{0%{opacity:0;transform:translate(0,0)}30%{opacity:1}100%{opacity:0;transform:translate(10px,-14px)}}"
    else:
        anim += (
            f".olhar{{animation:olha {t_ciclo}s steps(1) infinite}}@keyframes olha{{0%,40%{{transform:translateX(0)}}42%,66%{{transform:translateX(7px)}}68%,100%{{transform:translateX(0)}}}}"
            f".pulo{{animation:pulo {t_ciclo}s ease-in-out infinite}}@keyframes pulo{{0%,62%,100%{{transform:translateY(0)}}66%{{transform:translateY(-18px)}}70%{{transform:translateY(0)}}}}"
            f".bug{{animation:bug {t_ciclo}s linear infinite}}@keyframes bug{{0%{{transform:translateX(60px);opacity:1}}64%{{transform:translateX(0);opacity:1}}66%,100%{{transform:translateX(0);opacity:0}}}}"
            f".pego{{opacity:0;animation:pego {t_ciclo}s ease-out infinite}}@keyframes pego{{0%,65%{{opacity:0;transform:translateY(0)}}68%{{opacity:1}}82%,100%{{opacity:0;transform:translateY(-10px)}}}}"
            ".mao{transform-box:fill-box}"
            ".m2{animation:acena .45s ease-in-out 0s 4,digita .22s 1.8s 18 alternate}"
            ".m1{animation:digita .22s 1.91s 18 alternate}"
            "@keyframes acena{50%{transform:translateY(-16px) rotate(-12deg)}}@keyframes digita{to{transform:translateY(-5px)}}"
        )
        if estado == "festa":
            anim += ".confete{opacity:0;animation:cai 2.4s linear infinite}@keyframes cai{0%{opacity:1;transform:translateY(0) rotate(0)}100%{opacity:0;transform:translateY(70px) rotate(220deg)}}"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="820" height="{altura}" viewBox="0 0 820 {altura}">
<defs>{estilo_base(t, anim)}</defs>
{claudinho(650, topo - 46, 10, t, estado)}
<rect x=".5" y="{topo}.5" width="819" height="{altura - topo - 1}" rx="8" fill="{t['painel']}" stroke="{t['borda']}"/>
{maos(t, topo, estado)}
{extras_claudinho(t, estado, topo, coruja)}
<path d="M.5 {topo + 36}.5h819" stroke="{t['borda']}"/>
<text x="20" y="{topo + 23}" class="s fg" font-size="13"><tspan class="lar" font-size="15">✻</tspan>  <tspan font-weight="600">Claude Code</tspan><tspan class="mut">  ·  sessão: README do perfil</tspan></text>
<text x="800" y="{topo + 23}" text-anchor="end" class="m mut" font-size="11">todas as contas · ~/Bassanetto</text>
{"".join(blocos[:4])}
{"".join(painel)}
{"".join(blocos[4:])}
<rect x="{28 + 7.8*len(texto_final) + 16:.0f}" y="{yc - 12}" width="8" height="15" fill="{t['laranja']}" class="cur"/>
</svg>"""


# ---------------------------------------------------------------- main

def main():
    saida = sys.argv[1] if len(sys.argv) > 1 else os.path.join("assets", "perfil")
    os.makedirs(saida, exist_ok=True)
    r = resumir(dados_github(), dados_wakatime())
    for tema, t in TEMAS.items():
        r["artes"] = 2 * (5 + len(SECOES) + len(BOTOES))  # 5 artes principais + seções + botões, nos 2 temas
        artes = {"intro": svg_intro(r, t), "home-broker": svg_broker(r, t),
                 "codigo": svg_codigo(r, t), "album": svg_album(r, t), "claude": svg_claude(r, t)}
        artes.update({nome: svg_secao(*dados, t) for nome, dados in SECOES.items()})
        artes.update({f"botao-{nome}": svg_botao(rot, t) for nome, rot in BOTOES.items()})
        for nome, svg in artes.items():
            with open(os.path.join(saida, f"{nome}-{tema}.svg"), "w", encoding="utf-8") as f:
                f.write(svg)
    print(f"{datetime.now():%d/%m/%Y %H:%M} | {r['total']} no ano | {r['total_carreira']} desde {CARREIRA_DESDE.year} | "
          f"sequência {r['sequencia']} | {horas(r['horas_total'])}h | artes em {saida}")


if __name__ == "__main__":
    main()

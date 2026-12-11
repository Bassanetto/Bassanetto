// Card "tocando agora" do Spotify, no mesmo visual das artes do perfil.
// Sem dependências: só Node 18+ (fetch nativo).
//
// Variáveis de ambiente:
//   SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, SPOTIFY_REFRESH_TOKEN, PORT (opcional)
//
// Rotas:
//   GET /now-playing.svg?theme=dark|light   card em SVG
//   GET /open                               redireciona para a música atual no Spotify
//   GET /health                             verificação simples

const http = require("node:http");

const { SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, SPOTIFY_REFRESH_TOKEN } = process.env;
const PORT = process.env.PORT || 3000;

const TEMAS = {
  dark: { fg: "#f0f6fc", mut: "#9198a1", laranja: "#fb8c00", trilho: "#262c36", painel: "#151b23", borda: "#3d444d", disco: "#010409", sulco: "#262c36" },
  light: { fg: "#1f2328", mut: "#59636e", laranja: "#d97000", trilho: "#e6eaef", painel: "#f6f8fa", borda: "#d1d9e0", disco: "#1f2328", sulco: "#3d444d" },
};
const FONTE = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif";
const MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace";

// ------------------------------------------------------------ Spotify

let token = { valor: null, expira: 0 };
let refreshAtual = SPOTIFY_REFRESH_TOKEN; // o Spotify pode trocar o refresh token a cada renovação

async function accessToken() {
  if (token.valor && Date.now() < token.expira - 60_000) return token.valor;
  const r = await fetch("https://accounts.spotify.com/api/token", {
    method: "POST",
    headers: {
      Authorization: "Basic " + Buffer.from(`${SPOTIFY_CLIENT_ID}:${SPOTIFY_CLIENT_SECRET}`).toString("base64"),
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: new URLSearchParams({ grant_type: "refresh_token", refresh_token: refreshAtual }),
  });
  if (!r.ok) throw new Error(`token: ${r.status} ${await r.text()}`);
  const j = await r.json();
  token = { valor: j.access_token, expira: Date.now() + j.expires_in * 1000 };
  if (j.refresh_token) refreshAtual = j.refresh_token;
  return token.valor;
}

async function api(caminho) {
  const r = await fetch(`https://api.spotify.com/v1${caminho}`, { headers: { Authorization: `Bearer ${await accessToken()}` } });
  if (r.status === 204) return null;
  if (!r.ok) throw new Error(`${caminho}: ${r.status}`);
  return r.json();
}

const capas = new Map(); // url -> data URI (o GitHub não carrega imagens externas dentro de SVG)

async function capaBase64(url) {
  if (!url) return null;
  if (capas.has(url)) return capas.get(url);
  const r = await fetch(url);
  const uri = `data:${r.headers.get("content-type") || "image/jpeg"};base64,${Buffer.from(await r.arrayBuffer()).toString("base64")}`;
  if (capas.size > 50) capas.delete(capas.keys().next().value);
  capas.set(url, uri);
  return uri;
}

let cache = { em: 0, dados: null };

async function musicaAtual() {
  if (Date.now() - cache.em < 10_000 && cache.dados) return cache.dados; // segura picos de acesso
  let dados = null;
  const agora = await api("/me/player/currently-playing?additional_types=track,episode");
  if (agora && agora.item) {
    dados = { tocando: agora.is_playing, item: agora.item, progresso: agora.progress_ms || 0 };
  } else {
    const rec = await api("/me/player/recently-played?limit=1");
    const ult = rec && rec.items && rec.items[0];
    if (ult) dados = { tocando: false, item: ult.track, progresso: 0 };
  }
  if (dados) {
    const it = dados.item;
    const imagens = (it.album && it.album.images) || it.images || [];
    const img = imagens.find((i) => i.width && i.width <= 300) || imagens[0];
    dados = {
      tocando: dados.tocando,
      titulo: it.name,
      artista: it.artists ? it.artists.map((a) => a.name).join(", ") : it.show ? it.show.name : "",
      album: it.album ? it.album.name : "",
      duracao: it.duration_ms || 0,
      progresso: dados.progresso,
      url: it.external_urls && it.external_urls.spotify,
      capa: await capaBase64(img && img.url),
    };
  }
  cache = { em: Date.now(), dados };
  return dados;
}

// ------------------------------------------------------------ SVG

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const corta = (s, n) => (s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s);
const mmss = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor((ms % 60000) / 1000)).padStart(2, "0")}`;

function svg(d, t) {
  const W = 820, H = 132, x0 = 170, barraW = 520;
  const tocando = d && d.tocando;
  const rotulo = !d ? "SPOTIFY · OFFLINE" : tocando ? "TOCANDO AGORA" : "TOCADO POR ÚLTIMO";
  const titulo = d ? corta(d.titulo, 48) : "Nada tocando no momento";
  const sub = d ? corta([d.artista, d.album].filter(Boolean).join(" · "), 70) : "Volte daqui a pouco 🎧";

  const pct = d && d.duracao ? Math.min(1, d.progresso / d.duracao) : 0;
  const restante = d && tocando ? Math.max(1, (d.duracao - d.progresso) / 1000) : 0;
  const larguraIni = (barraW * pct).toFixed(1);
  const barra = d
    ? `<rect x="${x0}" y="104" width="${barraW}" height="4" rx="2" fill="${t.trilho}"/>
<rect x="${x0}" y="104" width="${tocando ? barraW : larguraIni}" height="4" rx="2" fill="${t.laranja}" ${tocando ? `class="prog" style="animation-duration:${restante.toFixed(0)}s"` : ""}/>
<text x="${x0}" y="124" class="m mut" font-size="11">${mmss(d.progresso)}</text>
<text x="${x0 + barraW}" y="124" text-anchor="end" class="m mut" font-size="11">${mmss(d.duracao)}</text>`
    : "";

  const eq = tocando
    ? `<g transform="translate(${x0} 12)">${[0, 0.2, 0.45].map((dl, i) => `<rect class="b" x="${i * 5}" width="3" height="12" rx="1" fill="${t.laranja}" style="animation-delay:${dl}s"/>`).join("")}</g>`
    : "";
  const capa = d && d.capa
    ? `<clipPath id="cc"><rect x="8" y="8" width="116" height="116" rx="6"/></clipPath><image href="${d.capa}" x="8" y="8" width="116" height="116" clip-path="url(#cc)" preserveAspectRatio="xMidYMid slice"/>`
    : `<rect x="8" y="8" width="116" height="116" rx="6" fill="${t.painel}" stroke="${t.borda}"/><text x="66" y="74" text-anchor="middle" class="m mut" font-size="22">♪</text>`;

  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
<defs><style>
.s{font-family:${FONTE}}.m{font-family:${MONO}}.fg{fill:${t.fg}}.mut{fill:${t.mut}}.lar{fill:${t.laranja}}
.disco{transform-origin:110px 66px;animation:g 5s linear infinite;animation-play-state:${tocando ? "running" : "paused"}}@keyframes g{to{transform:rotate(360deg)}}
.b{transform-box:fill-box;transform-origin:bottom;animation:eq .9s ease-in-out infinite}@keyframes eq{0%,100%{transform:scaleY(.3)}50%{transform:scaleY(1)}}
.prog{animation-name:p;animation-timing-function:linear;animation-fill-mode:both}@keyframes p{from{width:${larguraIni}px}to{width:${barraW}px}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
</style></defs>
<g class="disco"><circle cx="110" cy="66" r="56" fill="${t.disco}"/><circle cx="110" cy="66" r="46" fill="none" stroke="${t.sulco}"/><circle cx="110" cy="66" r="36" fill="none" stroke="${t.sulco}"/><circle cx="110" cy="66" r="9" fill="${t.laranja}"/></g>
${capa}
${eq}
<text x="${tocando ? x0 + 22 : x0}" y="23" class="m ${tocando ? "lar" : "mut"}" font-size="11" letter-spacing="1" font-weight="700">${rotulo}</text>
<text x="${x0}" y="58" class="s fg" font-size="22" font-weight="600">${esc(titulo)}</text>
<text x="${x0}" y="82" class="s mut" font-size="14">${esc(sub)}</text>
${barra}
<text x="812" y="23" text-anchor="end" class="s mut" font-size="11">Spotify ↗</text>
</svg>`;
}

// ------------------------------------------------------------ servidor

const servidor = http.createServer(async (req, res) => {
    const url = new URL(req.url, "http://x");
    try {
      if (url.pathname === "/now-playing.svg") {
        const t = TEMAS[url.searchParams.get("theme")] || TEMAS.dark;
        let d = null;
        try {
          d = await musicaAtual();
        } catch (e) {
          console.error(e.message);
        }
        res.writeHead(200, { "Content-Type": "image/svg+xml; charset=utf-8", "Cache-Control": "no-cache, no-store, max-age=0, must-revalidate" });
        return res.end(svg(d, t));
      }
      if (url.pathname === "/open") {
        const d = await musicaAtual().catch(() => null);
        res.writeHead(302, { Location: (d && d.url) || "https://open.spotify.com" });
        return res.end();
      }
      if (url.pathname === "/health" || url.pathname === "/") {
        res.writeHead(200, { "Content-Type": "text/plain" });
        return res.end("ok");
      }
      res.writeHead(404).end();
    } catch (e) {
      console.error(e);
      res.writeHead(500).end();
    }
});

if (require.main === module) servidor.listen(PORT, () => console.log(`spotify-card na porta ${PORT}`));

module.exports = { svg, TEMAS };

// Autoriza o card a ler o que você está ouvindo e salva as credenciais no Railway.
// Rode você mesmo, no terminal:  node autorizar.js
// Os segredos são digitados aqui e vão direto para o Railway; nada é impresso na tela.

const http = require("node:http");
const readline = require("node:readline");
const { spawnSync, exec } = require("node:child_process");

const PORTA = 8888;
const REDIRECT = `http://127.0.0.1:${PORTA}/callback`;
const ESCOPOS = "user-read-currently-playing user-read-recently-played";

function perguntar(texto) {
  return new Promise((ok) => {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    rl.question(texto, (r) => {
      rl.close();
      ok(r.trim());
    });
  });
}

// Lê sem eco: cada caractere (inclusive colado) vira um "*" na tela.
function perguntarOculto(texto) {
  if (!process.stdin.isTTY) return perguntar(texto);
  return new Promise((ok) => {
    let valor = "";
    process.stdout.write(texto);
    process.stdin.setRawMode(true);
    process.stdin.setEncoding("utf8");
    process.stdin.resume();
    const aoDigitar = (chunk) => {
      for (const ch of chunk) {
        if (ch === "\r" || ch === "\n") {
          process.stdin.setRawMode(false);
          process.stdin.pause();
          process.stdin.off("data", aoDigitar);
          process.stdout.write("\n");
          return ok(valor.trim());
        }
        if (ch === "\u0003") process.exit(130); // Ctrl+C
        if (ch === "\u007f" || ch === "\b") {
          if (valor) {
            valor = valor.slice(0, -1);
            process.stdout.write("\b \b");
          }
          continue;
        }
        if (ch >= " ") {
          valor += ch;
          process.stdout.write("*");
        }
      }
    };
    process.stdin.on("data", aoDigitar);
  });
}

function abrir(url) {
  const cmd = process.platform === "win32" ? `start "" "${url}"` : process.platform === "darwin" ? `open "${url}"` : `xdg-open "${url}"`;
  exec(cmd);
}

function esperarCodigo() {
  return new Promise((ok, falha) => {
    const srv = http.createServer((req, res) => {
      const u = new URL(req.url, REDIRECT);
      if (u.pathname !== "/callback") return res.writeHead(404).end();
      const codigo = u.searchParams.get("code");
      res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
      res.end(codigo ? "<h2>Pronto! Pode fechar esta aba e voltar pro terminal.</h2>" : "<h2>Autorização cancelada.</h2>");
      srv.close();
      codigo ? ok(codigo) : falha(new Error(u.searchParams.get("error") || "sem código"));
    });
    srv.listen(PORTA, "127.0.0.1");
  });
}

(async () => {
  console.log("\n🎧 Autorização do card do Spotify\n");
  const id = process.env.SPOTIFY_CLIENT_ID || (await perguntar("Client ID: "));
  const secret = process.env.SPOTIFY_CLIENT_SECRET || (await perguntarOculto("Client Secret: "));

  const auth = new URL("https://accounts.spotify.com/authorize");
  auth.search = new URLSearchParams({ client_id: id, response_type: "code", redirect_uri: REDIRECT, scope: ESCOPOS }).toString();
  console.log("\nAbrindo o navegador para você autorizar. Se não abrir, acesse:\n" + auth + "\n");
  const espera = esperarCodigo();
  abrir(auth.toString());
  const codigo = await espera;

  const r = await fetch("https://accounts.spotify.com/api/token", {
    method: "POST",
    headers: {
      Authorization: "Basic " + Buffer.from(`${id}:${secret}`).toString("base64"),
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: new URLSearchParams({ grant_type: "authorization_code", code: codigo, redirect_uri: REDIRECT }),
  });
  if (!r.ok) {
    console.error("❌ O Spotify recusou:", r.status, await r.text());
    process.exit(1);
  }
  const { refresh_token } = await r.json();

  console.log("✔ Autorizado. Salvando as variáveis no Railway…");
  const win = process.platform === "win32";
  const args = ["variables", "--set", `SPOTIFY_CLIENT_ID=${id}`, "--set", `SPOTIFY_CLIENT_SECRET=${secret}`, "--set", `SPOTIFY_REFRESH_TOKEN=${refresh_token}`];
  const res = win
    ? spawnSync(["railway", ...args.map((a) => `"${a}"`)].join(" "), { shell: true, stdio: ["inherit", "ignore", "inherit"] })
    : spawnSync("railway", args, { stdio: ["inherit", "ignore", "inherit"] });
  if (res.status === 0) {
    console.log("✔ Variáveis salvas no Railway. O serviço vai reiniciar sozinho em alguns segundos.\n");
  } else {
    console.log("\n⚠ Não consegui salvar pelo Railway CLI. Cole estas 3 variáveis no painel do Railway (Variables):");
    console.log(`SPOTIFY_CLIENT_ID=${id}\nSPOTIFY_CLIENT_SECRET=${secret}\nSPOTIFY_REFRESH_TOKEN=${refresh_token}\n`);
  }
})().catch((e) => {
  console.error("❌", e.message);
  process.exit(1);
});

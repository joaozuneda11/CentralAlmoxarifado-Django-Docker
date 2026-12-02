#!/usr/bin/env bash
# Gera a cópia do htmx 4.0.0 que as páginas servem, compatível com o Chrome 79 dos tablets
# (VERSAO_CHROME_TABLET_SAEP no .env.example). O htmx vendorizado usa `?.`, `??`, `??=`, `||=` e
# métodos privados de classe (Chrome 80 a 84): no Chrome 79 o arquivo inteiro falha na leitura e
# nenhum `hx-*` funciona. O esbuild reescreve essa sintaxe sem mudar o comportamento; o arquivo
# original fica ao lado, sem alteração, como referência da versão vendorizada.
#
# Além da sintaxe, dois trechos são trocados antes da transpilação, cada um conferido (exatamente uma
# ocorrência, senão o script para): a busca do <title> em toda resposta,
# `querySelector("title:not(svg title)")`, usa um `:not()` com seletor composto (Chrome 88) e, no 79,
# lança erro a cada troca de conteúdo (o equivalente acha o primeiro <title> sem um <svg> acima); e o
# `event?.detail` do texto que o htmx compila para os `hx-on`, que o esbuild não alcança.
#
# As APIs que faltam no Chrome 79 (`replaceChildren`, `replaceAll`) vêm de interface/js/compat.js.
#
# Uso, na raiz do repositório (precisa do Node; baixa o esbuild pelo npx na primeira vez):
#   scripts/htmx_chrome79.sh
set -euo pipefail

ESBUILD_VERSAO=0.24.2
ALVO=chrome79
PASTA=interface/static/interface/vendor/htmx
ORIGEM="$PASTA/htmx-4.0.0.min.js"
DESTINO="$PASTA/htmx-4.0.0.chrome79.min.js"

cd "$(dirname "$0")/.."

TROCADO=$(node -e '
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
const trocas = [
  [`s.querySelector("title:not(svg title)")`,
   `Array.prototype.find.call(s.querySelectorAll("title"),function(t){return!t.closest("svg")})`],
  // Código que o htmx compila em tempo de execução para os `hx-on` (o esbuild não o vê: é texto).
  ["with(event?.detail||{}){", "with(event&&event.detail||{}){"],
];
let saida = src;
for (const [antes, depois] of trocas) {
  const vezes = saida.split(antes).length - 1;
  if (vezes !== 1) { console.error("esperava 1 ocorrência de " + antes + ", achei " + vezes); process.exit(1); }
  saida = saida.replace(antes, () => depois);
}
process.stdout.write(saida);
' "$ORIGEM")

# Gera num temporário da mesma pasta e só troca o arquivo servido no fim: uma falha do esbuild ou
# do download não deixa um bundle cortado.
TEMPORARIO=$(mktemp "$DESTINO.XXXXXX")
trap 'rm -f "$TEMPORARIO"' EXIT
{
  echo "/* htmx 4.0.0 (licença em LICENSE), transpilado para $ALVO por scripts/htmx_chrome79.sh (esbuild $ESBUILD_VERSAO). Não edite: gere de novo. */"
  # O esbuild põe os ajudantes da transpilação no escopo global (nomes curtos como `p` e `E`): a
  # função em volta os mantém locais, e só o `htmx` vai para a janela, como no original.
  echo "(function(){"
  printf '%s' "$TROCADO" | npx --yes "esbuild@$ESBUILD_VERSAO" --loader=js --target="$ALVO" --minify --log-level=warning
  echo "window.htmx=htmx;})();"
} > "$TEMPORARIO"
# O mktemp cria com 600; o arquivo servido precisa ser legível por quem roda o servidor (644).
chmod 644 "$TEMPORARIO"
mv "$TEMPORARIO" "$DESTINO"

echo "Gerado $DESTINO"

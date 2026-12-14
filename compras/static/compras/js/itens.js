/*
 * Tabela de itens do pedido de compra (`compras:pedido`).
 *
 * 1. Copiar: o código e o nome do material são botões (`button[data-copiar]`) que copiam o texto
 *    para a área de transferência. A produção é HTTP direto, onde `navigator.clipboard` não existe
 *    (só em contexto seguro): ele é usado quando há, e senão cai no `textarea` com
 *    `document.execCommand("copy")`. O retorno é um "Copiado" (ou a falha) no `role="status"`
 *    `[data-copiado-voz]` e num chip visível `[data-copiado-aviso]` junto do botão: texto, nunca
 *    só cor.
 * 2. Dica do corte: com JavaScript e na tabela larga (acima de 1024px), a linha do material
 *    (`[data-material-linha]`) fica numa linha só, com reticências; só quando o nome está de fato
 *    cortado (`scrollWidth > clientWidth`) a linha ganha a `data-dica` (`interface/js/dica.js`) com o
 *    código e o nome inteiros, refeita ao redimensionar. No toque, tocar no nome abre a dica e também
 *    copia (a dica fica acima, o "Copiado" embaixo). Sem JavaScript, ou até 1024px, o nome quebra
 *    linha normalmente.
 *
 * Escrito sem `?.` e `??` (o projeto roda em navegadores antigos). Carregado no <head> com defer.
 */
(function () {
  "use strict";

  var DURACAO_MS = 1800;
  var temporizador = null;

  function copiarPorTextarea(texto) {
    var ativo = document.activeElement;
    var area = document.createElement("textarea");
    area.value = texto;
    area.setAttribute("readonly", "");
    area.setAttribute("aria-hidden", "true");
    area.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
    document.body.appendChild(area);
    area.select();
    area.setSelectionRange(0, texto.length);
    var ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (erro) {
      ok = false;
    }
    document.body.removeChild(area);
    if (ativo && ativo.focus) ativo.focus();
    return ok;
  }

  // Devolve uma Promise que resolve com true (copiou) ou false.
  function copiar(texto) {
    if (navigator.clipboard && navigator.clipboard.writeText && window.isSecureContext) {
      return navigator.clipboard.writeText(texto).then(
        function () { return true; },
        function () { return copiarPorTextarea(texto); }
      );
    }
    return Promise.resolve(copiarPorTextarea(texto));
  }

  function avisar(botao, mensagem) {
    var voz = document.querySelector("[data-copiado-voz]");
    var chip = document.querySelector("[data-copiado-aviso]");
    if (voz) {
      // Esvazia antes: a mesma mensagem duas vezes seguidas precisa mudar para ser anunciada.
      voz.textContent = "";
      setTimeout(function () { voz.textContent = mensagem; }, 30);
    }
    if (chip) {
      chip.textContent = mensagem;
      chip.hidden = false;
      var caixa = botao.getBoundingClientRect();
      var largura = chip.offsetWidth;
      var esquerda = Math.max(8, Math.min(caixa.left, window.innerWidth - largura - 8));
      chip.style.left = esquerda + "px";
      chip.style.top = caixa.bottom + 4 + "px";
    }
    clearTimeout(temporizador);
    temporizador = setTimeout(function () {
      if (chip) chip.hidden = true;
      if (voz) voz.textContent = "";
    }, DURACAO_MS);
  }

  document.addEventListener("click", function (e) {
    var botao = e.target.closest ? e.target.closest("button[data-copiar]") : null;
    if (!botao) return;
    var texto = botao.getAttribute("data-copiar");
    var o_que = botao.getAttribute("data-copiar-o-que") || "Texto";
    copiar(texto).then(function (ok) {
      avisar(botao, ok ? o_que + " copiado" : "Não foi possível copiar");
    });
  });

  // Esconder o chip ao rolar: ele é `fixed` e ficaria para trás do botão.
  window.addEventListener("scroll", function () {
    var chip = document.querySelector("[data-copiado-aviso]");
    if (chip && !chip.hidden) chip.hidden = true;
  }, { passive: true });

  function medir() {
    var linhas = document.querySelectorAll("[data-material-linha]");
    var larga = window.matchMedia("(min-width: 1025px)").matches;
    Array.prototype.forEach.call(linhas, function (linha) {
      var nome = linha.querySelector(".copiavel-nome");
      if (larga && nome && nome.scrollWidth > nome.clientWidth) {
        var codigo = linha.querySelector("[data-copiar-o-que='Código']");
        linha.setAttribute(
          "data-dica",
          (codigo ? codigo.getAttribute("data-copiar") + " " : "") + nome.getAttribute("data-copiar")
        );
      } else {
        linha.removeAttribute("data-dica");
      }
    });
  }

  var agendado = false;
  function agendarMedida() {
    if (agendado) return;
    agendado = true;
    window.requestAnimationFrame(function () {
      agendado = false;
      medir();
    });
  }

  window.addEventListener("resize", agendarMedida);
  window.addEventListener("load", medir);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(medir);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", medir);
  else medir();
})();

/*
 * Dica (balão) para qualquer elemento com `data-dica="<texto>"`: o texto abre num balão escuro acima
 * do elemento (embaixo, se não couber em cima), ao passar o mouse e ao focar, sem a espera nem o
 * estilo do `title` nativo (que nem aparece em todo navegador embutido). O balão é um só, criado aqui
 * e posicionado com `position: fixed` pelo `getBoundingClientRect`: o `overflow` de uma
 * `tabela-rolagem` cortaria um balão feito de pseudo-elemento.
 *
 * Atributos opcionais, no elemento da dica:
 * - `data-dica-min-largura="N"`: só vale com a janela de N px ou mais (a tabela do pedido de compra
 *   mostra as notas por extenso até 1024px). Dentro dele, o que tem `data-dica-foco` ganha
 *   `tabindex="0"` (o teclado abre a dica no foco) só nessa faixa de largura;
 * - `data-dica-sem-toque`: o toque não abre a dica.
 *
 * Acessibilidade: o balão é `aria-hidden`; o texto da dica tem de estar também no DOM, para o leitor de
 * tela (no pedido de compra, a `cel-nota` escondida). Sem mouse (toque, tela larga) o toque no
 * elemento alterna a dica e o toque fora, a rolagem e o Esc a fecham.
 *
 * Os eventos são delegados no `document`. Sem `?.` nem `??`: o projeto roda em navegadores antigos.
 * Carregado no <head> com `defer`.
 */
(function () {
  "use strict";

  var balao = null;
  var atual = null;
  var ultimoToque = 0;
  var ultimoX = null;

  function criarBalao() {
    if (balao) return balao;
    balao = document.createElement("div");
    balao.className = "dica-balao";
    balao.setAttribute("aria-hidden", "true");
    document.body.appendChild(balao);
    return balao;
  }

  function permitido(el) {
    var minimo = parseInt(el.getAttribute("data-dica-min-largura"), 10);
    return !minimo || window.matchMedia("(min-width: " + minimo + "px)").matches;
  }

  function esconder() {
    if (balao) balao.removeAttribute("data-aberta");
    atual = null;
  }

  function mostrar(el, doMouse) {
    var texto = el.getAttribute("data-dica");
    if (!texto || !permitido(el)) return;
    var b = criarBalao();
    b.textContent = texto;
    b.style.left = "0px";
    b.style.top = "0px";
    var caixa = el.getBoundingClientRect();
    var largura = b.offsetWidth;
    var altura = b.offsetHeight;
    // Elemento largo (a linha do material): o balão fica junto do ponteiro, não no meio da coluna.
    var centro = caixa.left + caixa.width / 2;
    if (doMouse && ultimoX !== null && caixa.width > 320) centro = ultimoX;
    var esquerda = Math.max(8, Math.min(centro - largura / 2, window.innerWidth - largura - 8));
    var topo = caixa.top - altura - 8;
    if (topo < 8) topo = caixa.bottom + 8;
    b.style.left = esquerda + "px";
    b.style.top = topo + "px";
    b.setAttribute("data-aberta", "");
    atual = el;
  }

  function daDica(alvo) {
    return alvo && alvo.closest ? alvo.closest("[data-dica]") : null;
  }

  function aposToque() {
    return Date.now() - ultimoToque < 800;
  }

  document.addEventListener("touchstart", function () { ultimoToque = Date.now(); }, { passive: true });

  document.addEventListener("mouseover", function (e) {
    if (aposToque()) return;
    var el = daDica(e.target);
    if (!el) return;
    ultimoX = e.clientX;
    if (el !== atual) mostrar(el, true);
  });
  document.addEventListener("mouseout", function (e) {
    var el = daDica(e.target);
    if (!el || el !== atual) return;
    if (e.relatedTarget && el.contains(e.relatedTarget)) return;
    esconder();
  });
  document.addEventListener("focusin", function (e) {
    if (aposToque()) return;
    var el = daDica(e.target);
    if (el && el !== atual) mostrar(el, false);
  });
  document.addEventListener("focusout", function (e) {
    var el = daDica(e.target);
    if (el && el === atual) esconder();
  });
  document.addEventListener("keydown", function (e) {
    if ((e.key === "Escape" || e.key === "Esc") && atual) esconder();
  });
  document.addEventListener("click", function (e) {
    if (!aposToque()) return;
    var el = daDica(e.target);
    if (!el || el.hasAttribute("data-dica-sem-toque")) {
      esconder();
      return;
    }
    if (el === atual) esconder();
    else mostrar(el, false);
  });
  window.addEventListener("scroll", esconder, { passive: true, capture: true });
  window.addEventListener("resize", esconder);

  // O foco por teclado só onde a dica vale (acima da largura mínima).
  function sincronizarFoco() {
    var dicas = document.querySelectorAll("[data-dica][data-dica-min-largura]");
    Array.prototype.forEach.call(dicas, function (el) {
      var focaveis = el.querySelectorAll("[data-dica-foco]");
      var vale = permitido(el);
      Array.prototype.forEach.call(focaveis, function (f) {
        if (vale) f.setAttribute("tabindex", "0");
        else f.removeAttribute("tabindex");
      });
    });
  }
  window.addEventListener("resize", sincronizarFoco);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", sincronizarFoco);
  else sincronizarFoco();
})();

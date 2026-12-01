// Compatibilidade com o Chrome 79 dos tablets (VERSAO_CHROME_TABLET_SAEP no .env.example): só as APIs
// que o htmx usa e que esse Chrome não tem. Cada uma só é definida quando falta, então os navegadores
// atuais seguem com a sua. Carrega antes do htmx (base.html). Os scripts do projeto não precisam de
// nada daqui: são escritos para rodar no Chrome 79 (tests/test_compat_navegador.py).
(function () {
  "use strict";

  // Element/Document/DocumentFragment.replaceChildren (Chrome 86): a troca padrão do htmx (innerHTML).
  function replaceChildren() {
    while (this.lastChild) this.removeChild(this.lastChild);
    if (arguments.length) this.append.apply(this, arguments);
  }
  [Element, Document, DocumentFragment].forEach(function (Tipo) {
    if (!Tipo.prototype.replaceChildren) {
      Object.defineProperty(Tipo.prototype, "replaceChildren", {
        value: replaceChildren,
        writable: true,
        configurable: true,
      });
    }
  });

  // String.replaceAll (Chrome 85): o htmx a chama com texto (o prefixo `data-hx-`), nunca com regex.
  if (!String.prototype.replaceAll) {
    Object.defineProperty(String.prototype, "replaceAll", {
      value: function (busca, troca) {
        if (busca instanceof RegExp) {
          if (!busca.global) throw new TypeError("replaceAll exige uma expressão com a marca g");
          return this.replace(busca, troca);
        }
        return this.split(String(busca)).join(String(troca));
      },
      writable: true,
      configurable: true,
    });
  }
})();

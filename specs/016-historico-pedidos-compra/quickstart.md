# Quickstart: validar o histórico dos pedidos de compra

Roteiro de validação; o *como* está nos [contratos](contracts/) e no [modelo](data-model.md). Tudo numa
cópia de desenvolvimento (nunca na produção) com `LANCAMENTO_REAL` desligado.

## Pré-requisitos

```bash
uv sync
uv run python manage.py migrate
uv run pytest tests/test_compras_situacao.py tests/test_compras_entregas.py tests/test_compras_lista.py
```

Os portões de cada PR: `uv run pytest`, `uv run ruff check . && uv run ruff format --check .` e
`uv run python manage.py makemigrations --check --dry-run`.

## 1. Modo filtrado, lista (PR 1)

Com um banco de desenvolvimento que já tenha pedidos importados (ou o cenário de
`tests/compras_cenario.py` carregado por um script local):

1. Abra `/painel/compras/`. A lista padrão tem exatamente os mesmos pedidos de antes do PR (compare com
   a branch `develop` no mesmo banco). → SC-006.
2. Importe um CSV sintético do 07.13 sem um pedido que tinha recebimentos lançados cobrindo cada item
   (`uv run python manage.py importar_pedidos_compra --arquivo <csv>`). Em "Concluídos", ele aparece com "Conclusão deduzida ·
   deduzida pelos recebimentos". → US1.1, P2.
3. Tire um recebimento desse pedido (cenário com soma menor que `QTD − QTDANU`): ele passa a "Outras
   situações finais", "Situação final não confirmada".
4. Busque a NF de um recebimento cancelado com zeros à esquerda (`001234`): o pedido aparece em "Todos".
   No filtro padrão, a lista diz quantos casam em outras situações e o link "Ver em Todos" mantém o
   termo e o exercício. → US1.3, US1.6, SC-002.
5. Troque para `exercicio=todos` com o mesmo número em dois anos: duas linhas, cada uma abrindo o
   próprio pedido. Num pedido do ano anterior, `compras:receber` recusa. → US1.7, US1.8.
6. Reimporte o CSV com o pedido de volta e saldo: ele sai de "Concluídos" e volta a "Com saldo". → US1.11.

## 2. Página do pedido (PR 1)

Num pedido com dois recebimentos lançados, um cancelado e uma entrada de fora:
- Entregas mostra três linhas na ordem do contrato; o cancelado não entra;
- a entrada de fora com o código em dois itens aparece como "Item do pedido não identificado (itens …)"
  e não muda a última entrada deles;
- um material com par de/para mostra o estoque do canônico com o código consultado e a data; o canônico
  oculto mostra "Estoque indisponível". → US2.

## 3. Linha do tempo (PR 2)

1. Rode a mesma importação duas vezes: a segunda não acrescenta evento. → US3.2.
2. Rode uma importação que aborta pelo corte de 20% (sem `--forcar`): nenhum evento nem classificação
   novos. → US3.3.
3. Edite um recebimento duas vezes e cancele: três eventos com versão e motivo. → US3.4.
4. Num pedido criado antes da implantação, a seção diz "Histórico completo desde …" e só mostra fatos
   datados. → US3.6.
5. Gere 5.000 eventos sintéticos num pedido (script local, nunca no repositório de produção) e abra: 100
   eventos e "Ver eventos anteriores"; os blocos seguintes não repetem nem pulam. → US3.8.

### Voltar à versão anterior depois da 0011

- Voltar a imagem (`deploy/AMBIENTES.md`) mantém o esquema e os eventos já gravados, mas a versão
  anterior não grava a linha do tempo: o período em que ela roda fica sem eventos, e a cobertura
  ("Histórico completo desde…") não mostra a lacuna. Anote o início e o fim da volta no registro da
  ocorrência; reinstalar a versão nova não recompõe o que faltou.
- Nunca `migrate compras 0010` para voltar: apaga as quatro tabelas da linha do tempo (o passo de
  dados é `noop` só na volta). Se o esquema precisar mesmo ser revertido, faça antes o backup
  (`backup_banco`) e um dump à parte de `compras_mudancaitempedido`, `compras_transicaopedido`,
  `compras_classificacaopedido` e `compras_alteracaorecebimento`.

## 4. Medição de P7 (SC-007)

Antes do merge do PR 1 (lista e pedido) e do PR 2 (linha do tempo), numa cópia com volume igual ou maior
que o do fim do exercício e o pedido de 5.000 eventos:

- aquecer com 20 requisições por operação;
- medir com 5 clientes simultâneos e pelo menos 100 respostas por operação, autenticados (sessão de um
  usuário com `receber_compras`), da requisição HTTP até a resposta completa;
- operações, cada uma no PR que a entrega:
  - antes do merge do PR 1: lista padrão; busca por NF repetida entre fornecedores; busca sem resultado
    no filtro atual; abertura do pedido (ainda sem linha do tempo);
  - antes do merge do PR 2: primeira abertura do pedido de 5.000 eventos (com os 100 mais recentes) e o
    bloco seguinte;
- aprovar se cada uma tiver p95 ≤ 2,0 s, sem erro, e sem perder nem duplicar pedidos ou eventos;
- registrar o resultado na descrição do PR (ambiente, volume, p50, p95, máximo).

Ferramentas (T052, T053): `scripts/carga_historico.py` gera numa cópia o volume do fim do exercício e o
pedido de 5.000 eventos sintéticos (nunca dados reais) e `scripts/medir_compras.py` faz o aquecimento, os
5 clientes e o p50/p95/máximo por operação; também reprova se a busca pela NF repetida não achar os pedidos dela (`--nf-minimo`) ou se o filtro Todos, percorrido página a página, não trouxer exatamente `--esperado` pedidos distintos (obrigatório). Ficam em `scripts/`, fora da suíte; nenhum teste mede tempo.

**Duração da importação (PR 2)**: na mesma cópia, rode `uv run python manage.py importar_pedidos_compra --arquivo <csv sintético>`
antes e depois do PR 2 e registre a diferença no PR (a classificação de todo o exercício roda na
transação da importação). Se o aumento passar de 1 minuto, aplicar a seleção reduzida da T056.

## 5. Aprovação do 07.13 sem filtro (P6, antes do PR 4)

Protocolo integral em [spec.md](spec.md#aprovação-do-0713-sem-filtro-p6) e [decisoes.md](decisoes.md).
Resumo operacional:

1. Em três ciclos diários distintos, dentro da janela do SCPI (7h–17h), o responsável de Compras gera o
   07.13 do exercício inteiro **sem** "Apenas com saldo a entregar", Analítico, e salva o CSV fora do
   repositório.
2. Leia cada arquivo só com a leitura (sem gravar): `ler_pedidos_compra` precisa aceitar o arquivo
   inteiro. Registre pedidos, itens, linhas, tamanho e os tempos (geração, download, leitura, gravação
   numa cópia, total).
3. Confira no SCPI 30 pedidos (saldo positivo, entrega integral, anulação, entrega com anulação,
   subpedido, `T` e misto); confira o Log do SCPI.
4. Registre a decisão (responsável técnico e responsável de Compras). Sem os dois registros, o PR 4 não
   é aberto e tudo continua no modo filtrado.

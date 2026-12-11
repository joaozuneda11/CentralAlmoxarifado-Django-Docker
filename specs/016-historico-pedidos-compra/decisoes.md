# Decisões P1 a P7 da spec 016

Texto do usuário em 2026-12-11, transcrito sem mudanças. A `spec.md` incorpora estas decisões e vale
por elas; onde a redação da spec parecer divergir, vale este texto.

---

**Ficam decididas as pendências P1 a P7.** US1, US2 e US3 podem ser planejadas no modo filtrado. A ativação do modo completo e da US4 depende da aprovação do 07.13 pelo protocolo de P6. A autorização para decidir as regras de produto não comprova o comportamento do SCPI real.

## P1. Situação do pedido e prova de exclusão

*Aplica-se à matriz de situações, US1.8, US4.1–7 e FR-005, FR-019–020.*

No modo completo, aplicar as regras abaixo na ordem apresentada. `Q` é o item controlado por quantidade. `T` é o item controlado por valor.

| Condição | Situação exibida |
|---|---|
| Pedido antes presente em uma importação completa aceita deixa de constar na próxima importação completa aceita do mesmo exercício | **Excluído do SCPI**. A data exibida é a da detecção. |
| Pedido presente com algum item `Q` presente e saldo positivo | **Com saldo**, preservando a disponibilidade, as travas e a necessidade de conferência da spec 014. |
| Pedido presente, sem saldo positivo conhecido em `Q`, mas com item anteriormente conhecido que desapareceu | **Situação final não confirmada**. Na linha ausente, mostrar **Item ausente do relatório**, a última posição e sua data. |
| Pedido presente composto apenas por itens `T` | **Controle por valor**. Exibir os valores do SCPI. |
| Todos os `Q` presentes e zerados, com quantidade destinada a subpedido em pelo menos um deles | **Saldo encerrado com subpedido**. Vale para subpedido integral ou parcial, inclusive se outra parte foi entregue ou anulada. |
| Todos os `Q` presentes e zerados, sem subpedido, com alguma quantidade entregue | **Concluído**. Inclui entrega parcial com o restante anulado. |
| Todos os `Q` presentes e zerados, sem entrega nem subpedido, com toda a quantidade originalmente pedida comprovadamente anulada e alguma quantidade anulada positiva | **Anulado**. |
| Os dados disponíveis não satisfazem nenhuma prova de encerramento | **Situação final não confirmada**. |

No pedido misto `Q` + `T`, aplicar a matriz aos itens `Q` e acrescentar ao rótulo **“quanto aos itens por quantidade”**. Os itens `T` permanecem visíveis individualmente. **De outro exercício** é uma indicação adicional, preserva a situação histórica e impede novo recebimento. **Travado** e **Com recebimento aberto** continuam pesquisáveis mesmo quando coexistem com outra situação.

**Prova de exclusão.** Somente a extração automática homologada, com exercício e filtro conhecidos e importação aceita, estabelece a sequência de posições completas. CSV enviado manualmente pode atualizar os itens nele presentes conforme a spec 014. Sua ausência de linhas não prova exclusão, ainda que o operador use `--forcar`. Um pedido ausente antes da primeira posição completa permanece com situação final não confirmada até surgir evidência nova.

## P2. Conclusão deduzida

*Aplica-se ao modo filtrado, US1, FR-005 e ao primeiro PR.*

**Adotar “Conclusão deduzida” desde o primeiro PR e incluí-la no filtro “Concluídos”**, sempre com a indicação **“deduzida pelos recebimentos”**.

A fórmula proposta no anexo precisa de correção. Por exemplo, em um item de 10 unidades cujo último “Já entrou” é 5, um único recebimento lançado de 5 pode ser justamente a entrega já refletida no SCPI. Compará-lo com o saldo restante de 5 produziria uma conclusão falsa.

A regra decidida é:

- O pedido está ausente da última importação filtrada, tem pelo menos um item `Q`, só tem itens `Q` conhecidos, não tem recebimento aberto e não registra quantidade passada a subpedido.
- Para **cada item conhecido**, a soma dos recebimentos lançados vinculados àquela linha e unidade deve ser **igual a `QTD − QTDANU`**, usando a última posição conhecida do item. Deve haver pelo menos uma entrega positiva no pedido. Excesso, unidade incompatível ou dados insuficientes resultam em **Situação final não confirmada**.
- O “Já entrou”, as entradas externas e as entregas anteriores ao Central não são parcelas dessa soma. Isso torna a dedução conservadora. O relatório filtrado também pode omitir itens que o Central nunca viu, razão para manter a origem **deduzida** visível.

Quando surgir uma posição oficial completa, ela prevalece. Se confirmar a dedução, registrar **“Conclusão confirmada pelo SCPI”**. Se divergir, registrar **“Classificação revista”**, com situação anterior, nova situação, data e importação. Se o pedido reaparecer ainda no modo filtrado com saldo, registrar o retorno e retirar imediatamente a conclusão deduzida. O histórico preserva a classificação anterior.

## P3. Entrada externa em pedido zerado

*Aplica-se a D5, US4.8, US5 e FR-022–023.*

**D5 usa a posição oficial mais recente já aceita no instante em que o Central decide o vínculo.** A exceção exige pedido presente naquela posição, saldo zero comprovado em todos os itens e ausência de recebimento aberto, verificada na mesma transação. Ausência do relatório, saldo livre zerado apenas por reservas ou conclusão deduzida são insuficientes.

| Caso | Comportamento decidido |
|---|---|
| Pedido conhecido, com zero comprovado e sem recebimento aberto | Registrar a requisição uma vez, mostrar em Entregas e na linha do tempo, **sem reserva e sem nova trava**. |
| Última posição ainda mostra saldo, há recebimento aberto ou a posição é inconclusiva | Preservar a proteção da spec 014, inclusive a tentativa de vínculo com recebimento existente. A conciliação não antecipa o resultado da importação seguinte. |
| Uma trava `FORA_DO_CENTRAL` já está aberta quando chega a posição zerada | Manter a trava e o procedimento vigente de destrave com motivo. D5 só decide a criação de uma nova trava. |
| Requisição com número de pedido, mas pedido ainda desconhecido | Manter a requisição pendente de vínculo. Após cada importação aceita do mesmo exercício, revisitar as pendentes ainda retidas cujos pedidos passaram a existir, inclusive no mesmo ciclo diário. Usar a requisição já extraída, independentemente da janela de nove dias. Preservar a retenção vigente de 60 dias para as que continuarem sem vínculo. |

A decisão usa o **saldo do SCPI**, e não muda a regra de explicar aumentos de “Já entrou”. Uma divergência independente continua sujeita à US4.8. O aceite deve distinguir dois casos: pedido **já comprovadamente zerado** antes da entrada e pedido cuja posição local **ainda mostrava saldo** quando a entrada foi conciliada.

## P4. Busca, entregas, estoque e colunas da lista

*Aplica-se a US1.3–6, US2.2–9, FR-003, FR-006, FR-009–012 e SC-002.*

| Tema | Decisão |
|---|---|
| **Estados pesquisáveis por NF** | Incluir **todos os estados**, inclusive preparado e cancelado, além das requisições externas vinculadas. A busca localiza o pedido. O estado continua visível no detalhe, e o cancelado contribui zero para entregas, quantidades e última entrada. Normalizar zeros à esquerda nas duas origens e retornar cada pedido uma vez. |
| **Entrada externa com código repetido** | Mostrar **uma linha em Entregas**, com código, unidade, quantidade e a indicação **“Item do pedido não identificado”**. Se houver dois itens candidatos, informar seus números. A entrada não altera a última entrada de nenhuma das linhas candidatas. Enquanto a atribuição for ambígua, apresentar a diferença para o SCPI apenas no total daquele código e unidade, se comparáveis. Não publicar diferenças individuais potencialmente falsas. |
| **De/para e código oculto** | Preservar o código comprado. Resolver o de/para antes de consultar estoque. Se o canônico estiver cadastrado, visível e com posição de estoque conhecida, mostrar seu saldo e a data, mesmo que o original esteja oculto. O original oculto permanece sem nome. Se o canônico estiver oculto, ausente ou sem posição, mostrar **“Estoque indisponível”**. Sem par, aplicar a mesma regra ao original. Zero com posição conhecida aparece como **0**, com data. |
| **Colunas da lista** | Incluir **Última entrega**: maior data entre recebimentos lançados e requisições externas vinculadas ao **pedido**. Uma entrada externa ambígua por item ainda tem pedido conhecido e conta nessa coluna. Sem entrega identificada, mostrar **“Sem entrega identificada”**. **% entregue fica fora da spec 016**, pois o pedido pode combinar unidades e tipos de controle distintos. |
| **SC-002** | Aceitar **um clique em “Todos”**, preservando termo e exercício e sem exigir redigitação. O filtro deve estar acessível também quando a busca padrão encontra outro pedido com a mesma NF. A contagem de FR-004 continua obrigatória quando o resultado do filtro atual é vazio. |

## P5. Busca entre exercícios

*Aplica-se a Edge Cases, US1.6–7, FR-002, FR-004 e SC-001.*

**Incluir “Todos os exercícios” como opção explícita.** O padrão continua sendo o exercício corrente. Com um ano selecionado, resultados e contagens ficam limitados àquele exercício. Com “Todos os exercícios”, a mesma busca pode retornar duas linhas com o mesmo número de pedido. Cada linha identifica o exercício da importação e abre seu próprio histórico. A restrição de recebimento de exercício anterior continua sendo aplicada no servidor.

## P6. Aprovação do 07.13 sem filtro

*Aplica-se a F8, US4, FR-018–021, SC-003 e SC-005.*

**O responsável técnico registra a medição e o responsável de Compras que opera o SCPI confirma a cobertura funcional e o Log.** A ativação exige os dois registros. O aceite terá os seguintes limites:

1. **Amostra.** Usar o exercício corrente integral, em **três ciclos diários distintos**, incluindo pelo menos um dia útil com a importação periódica de estoque ativa. Registrar número de pedidos, itens, linhas e tamanho do arquivo. Conferir no SCPI **30 pedidos distintos, ou todos se houver menos**, contemplando saldo positivo, entrega integral, anulação, entrega com anulação, subpedido, controle `T` e pedido misto. Se uma categoria não existir na população, registrar esse fato e cobri-la com teste sintético, identificando a origem da evidência.
2. **Integridade e ausência de escrita.** Exigir correspondência das chaves e quantidades dos pedidos conferidos, presença dos itens zerados conhecidos, aprovação das validações do arquivo inteiro e ausência de alteração atribuível à extração no Log dos pedidos conferidos. O corte contra relatório incompleto permanece ativo. Ausência de evidência suficiente mantém a fonte pendente.
3. **Janela operacional.** Nos três ciclos, a geração deve terminar dentro do limite vigente de **5 minutos**, e todas as etapas da rotina devem terminar com sucesso. Medir geração, download, processamento, gravação e duração total. Após o término da rotina, deve restar tempo até as 17h para **repetir uma importação completa de pedidos**, usando a maior duração observada dessa etapa, **mais 30 minutos de margem**.
4. **Resultado.** Registrar datas, volumes, tempos, casos conferidos e decisão. Com qualquer falha de cobertura, indício de escrita ou estouro de limite, entregar a spec em **modo filtrado**. A US4 permanece fora da entrega e D5 segue a regra restrita de P3. Uma aprovação futura exige nova medição do critério que falhou e confirmação do ciclo completo.

## P7. Desempenho da consulta

*Aplica-se a FR-003–004, FR-016 e SC-007.*

**Aprovar p95 ≤ 2,0 segundos por operação**, medido da requisição HTTP autenticada até o recebimento completo da resposta, em ambiente equivalente ao de implantação. Medir separadamente:

- lista padrão;
- busca por NF repetida entre fornecedores;
- busca sem resultado no filtro atual que exige contagem em outras situações;
- primeira abertura de pedido com **pelo menos 5.000 eventos**, retornando apenas os 100 mais recentes;
- abertura do próximo bloco de até 100 eventos.

Usar o volume observado no fim do exercício ou uma base de homologação com volume igual ou superior, **cinco usuários simultâneos e pelo menos 100 respostas medidas por operação**, após aquecimento. Cada operação deve cumprir o limite individualmente, sem erros e sem perda ou duplicação de pedidos ou eventos.

**Estado da spec:** as decisões de produto estão fechadas. Os números de P6 e P7 são critérios de homologação definidos agora. A aprovação do 07.13 e o desempenho da aplicação continuam pendentes de medição.

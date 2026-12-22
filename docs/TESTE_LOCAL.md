# Teste local — o agente escreve o código, o desenvolvedor testa

O Claude Code na nuvem não tem GPU, Ollama, Qdrant nem Postgres com os dados
reais. Além disso, a rede do container bloqueia o download de modelos do
Hugging Face, então ~17 testes do Qdrant e do MCP B2B falham lá mesmo com o
código certo. Por isso a validação de verdade roda **na máquina do
desenvolvedor**, e o resultado volta para o agente num arquivo só.

## O loop

1. **Agente:** implementa no branch de trabalho, deixa o teste certo
   configurado (`SUITE_ATUAL` em `backend/scripts/teste_local.py`), faz push
   e pede "roda o teste".
2. **Você:** na raiz do repositório, roda:

   ```bash
   ./testar.sh
   ```

   Ele faz tudo sozinho:
   1. `git pull --rebase` (para se houver alteração local sem commit em
      arquivo versionado; arquivos soltos não atrapalham);
   2. `docker compose up -d`, `uv sync` e `alembic upgrade head`;
   3. confere se o Ollama responde;
   4. reinicia o backend (porta 8000, log em `/tmp/tcc-backend.log`), o
      MCP B2B (porta 8100, log em `/tmp/tcc-mcp-b2b.log`) e o frontend
      (porta 3001, log em `/tmp/tcc-frontend.log`, com `npm install` antes),
      e inicia o Caddy (porta 8443) se ele não estiver no ar e estiver
      configurado;
   5. roda o roteiro (`ruff` + `pytest` + a suíte `SUITE_ATUAL`);
   6. faz commit e push do relatório em `testes_locais/`, atualizando e
      tentando de novo se o branch remoto mudou durante o teste.

   Pode usar o chat no navegador enquanto ele roda: cada linha de log do
   backend carrega o `conversation_id`, e o roteiro só pega as linhas das
   conversas dele.
3. **Você:** avisa o agente: "rodei o teste".
4. **Agente:** lê o relatório no branch, corrige o que falhou e volta ao
   passo 1.

**Primeira vez:** o `testar.sh` testa o branch em que você está. Antes da
primeira execução, entre no branch de trabalho do agente
(`git fetch origin && git checkout <branch>`).

Opções, repassadas ao roteiro: `./testar.sh --sem-pytest` pula ruff +
pytest; `./testar.sh --so V3` roda só um cenário; `./testar.sh --suite <nome>`
roda outra suíte.

## O que o relatório contém

- **Checks automáticos:** resultado de `ruff check` e do `pytest` completo,
  com a lista de testes que falharam.
- **Cenários de chat:** para cada mensagem enviada a
  `POST /api/chat/messages`:
  - domínio, backend, motivo de escalonamento, modelo e `rag_retrieval_ms`
    (evento SSE `done`);
  - o texto completo da resposta;
  - as linhas de log do backend relevantes para a suíte.
- **Veredito automático:** só onde dá para decidir pelo log (ex.: em qual
  etapa a consulta de vendas parou e o que entrou no bloco do prompt).
  Cenários marcados como exploratórios têm veredito `—` e servem para
  observar o comportamento. Se alguma mensagem do cenário terminou em erro
  (ex.: 429 do OpenRouter no plano gratuito), o veredito vira
  `INCONCLUSIVO`: os logs podem estar certos, mas a resposta não chegou.

## Suítes disponíveis

| Suíte | O que cobre | Logs usados |
| --- | --- | --- |
| `vendas` | Integração do Orquestrador com o catálogo (R12, Fase 5): estoque, cotação com e sem desconto por volume, compatibilidade sim/não, produto inexistente, domínio que não é vendas, duas conversas de acompanhamento em que a 2ª mensagem não cita o produto (V8, V9) uma consulta genérica por categoria sem citar modelo (V10, "tem geradores no estoque?", bug de 2026-09-26) e pedidos de dados técnicos, direto e na mensagem seguinte (V11, V12: o bloco traz a descrição comercial e as especificações técnicas, correção de 2026-09-27) | `vendas_catalogo_consulta` (campo `resultado`: `sem_termos`, `sem_candidatos`, `llm_sem_produto`, `produto_inexistente`, `ok`, `ok_categoria` ou `categoria_vazia`, mais `termos`, `termos_historico`, `candidatos`, `slots` e o `bloco` injetado no prompt), `vendas_catalogo_consulta_falhou`, `rag_indisponivel` |
| `mcp_b2b` | MCP B2B com chave por parceiro (R12, Fase 5, `docs/ARCHITECTURE.md` §6): M1/M2 `401` sem chave e com chave errada; M3 sessão MCP completa com a chave (`initialize`, as 5 ferramentas, `cotar`) e log com o nome do parceiro; M4 porta 8100 fechada para a rede; M5 Caddy local com o certificado do domínio (`curl --resolve`); M6 URL pública de dentro da rede (`—` se o roteador não tiver NAT loopback). Não chama `reservar_pedido`, que cria pedido de verdade. O teste de fora da rede é manual, com `scripts/cliente_mcp_b2b.py` (ver `goup.md`, "MCP B2B público") | `mcp_b2b_ferramenta` em `/tmp/tcc-mcp-b2b.log` |
| `memoria` | Memória da conversa e classificação do usuário (R9/R10, Fase 6, `docs/ARCHITECTURE.md` §5): R1 conversa gravada (4 mensagens pelo `GET /api/chat/conversations/{id}`); R2 resumo gerado em segundo plano (espera até 120 s) e usado na resposta seguinte; R3 pós-venda sem e-mail pede o e-mail; R4 a R7 perfil pelo e-mail da base fictícia (se a tabela `clientes` foi limpa, `cd backend && uv run python scripts/semear_clientes_ficticios.py` a recria) (Ana = cliente, Bruno e Carla = esporádico, e-mail novo com intenção de compra = lead); R8 sem sinais; R9 e-mail lembrado entre mensagens; R10 mensagem só com o e-mail recebe resposta fixa, sem LLM e sem revelar se há cadastro. A retomada no widget é conferida à mão no navegador (instrução no fim do relatório) | `perfil_classificado`, `resumo_atualizado`, `resumo_falhou`, `memoria_indisponivel` |
| `pedidos` | Fluxo de cotação e validação de pedidos B2C/B2B (R12, Fase 7): P1 cotação sem desconto por volume; P2 cotação em lote com desconto de 10% por volume; P3 validação de compatibilidade no contexto de montagem de pedido. | `vendas_catalogo_consulta` |

Os cenários de `vendas` assumem os dados semeados pelas migrações
`0003`/`0008`/`0009`: 5 produtos, 17 unidades de cada, desconto de 5% a
partir de 5 unidades e de 10% a partir de 10. Se você alterou o catálogo
local, os vereditos que conferem números podem falhar sem que o código esteja
errado. Nesse caso, anote nas observações.

Novas suítes entram no dicionário `SUITES` de `backend/scripts/teste_local.py`
e numa linha desta tabela, na mesma tarefa que implementa a funcionalidade. O
agente aponta `SUITE_ATUAL` para a suíte que o próximo `./testar.sh` deve rodar.

## Roteiro manual: agendamento (R11)

Sem suíte automática: cria eventos de verdade na agenda. Trazido do antigo
`docs/Manuais/GUIA_TESTE_AGENDAMENTO.md` (consolidação de 2026-09-28).
Pré-requisitos: configuração única do passo 0.7 do `goup.md` e o
`calendar-mcp-server` no ar (passo 4). O chat fica em
`http://localhost:3001`.

O assistente coleta data e hora, nome, e-mail e telefone; valida contra o
expediente (seg–sex, 09:00–18:00, `America/Sao_Paulo`) e contra a agenda
(`list_events`); só cria o evento depois de um "sim" explícito; o convite
sai pelo próprio Google Calendar (`sendUpdates: "all"`).

| Caso | Mensagens | Esperado |
| --- | --- | --- |
| CT-01 tudo de uma vez | "Gostaria de agendar uma visita para terça que vem às 14h. Meu nome é Carlos Silva, e-mail carlos.silva@email.com, telefone (11) 98888-7777." → "Sim, pode confirmar!" | Resumo com pedido de confirmação; depois, evento criado e aviso do convite por e-mail |
| CT-02 em vários turnos | "Quero agendar uma visita à empresa." → "Meu nome é Maria Oliveira e meu e-mail é maria@empresa.com" → "Pode ser quinta às 10h? Meu telefone é 11977776666" → "Isso mesmo, pode marcar." | A cada turno pede só o que falta, sem perder o que já foi dito; confirma e cria |
| CT-03 fora do expediente | "…em nome de João, joao@email.com, 11999990000 para ontem às 14h" / "neste domingo às 10h" / "quarta às 20:00" → "então quarta às 15:00" | Recusa passado, fim de semana e fora do horário antes de pedir confirmação; na correção, reaproveita nome, e-mail e telefone |
| CT-04 conflito | Crie à mão um evento na próxima sexta das 11:00 às 11:30 e peça uma visita às 11:00 | Informa que o horário está ocupado e pede outro |
| CT-05 correção na confirmação | "Agendar visita para sexta às 15h. Nome Pedro, pedro@email.com, 11922223333." → "Não, altera o e-mail para pedro.novo@email.com" → "Agora sim, pode agendar!" | Nova confirmação com o e-mail corrigido; evento com o e-mail novo |
| CT-06 MCP fora do ar | Derrube o `calendar-mcp-server` (`fuser -k 8090/tcp`) e confirme um agendamento; depois suba de novo e confirme outra vez | Mensagem de contingência ("No momento não consegui confirmar o agendamento automaticamente…") e log `google_calendar_indisponivel`; com o servidor de volta, o agendamento conclui |

Conferir no Google Calendar: evento "Visita — <nome>", 30 minutos, com o
telefone na descrição, e o convite no e-mail informado. No log do backend,
nenhum dado confirmado diferente do que o cliente escreveu. Problemas
comuns (servidor fora do ar, token expirado, fuso, dados perdidos após
reiniciar o backend): `goup.md`, "Solução de problemas e logs".

`# MVP: roteiro de apoio ao teste manual, não avaliação experimental — a
avaliação do TCC continua em eval/ (docs/EVALUATION.md).`

## Roteiro de demonstração (Fase 11)

Percurso único pela interface completa (site + widget), na ordem em que
mostra cada requisito. Subir tudo com `./g.sh` (ver `goup.md`). Os passos 3 e 4
foram conferidos em 2026-11-07, depois da nova ingestão (`DocsGeral` 349
pontos, `catalogo_imagens` 157, 89 produtos com foto); as ressalvas de cada um
estão nos próprios passos.

1. **Site e catálogo** (`/`, produtos): mostrar a apresentação da empresa e o
   catálogo; abrir o widget de chat.
2. **Roteador e domínios (R3, R7):** uma pergunta de cada domínio (Vendas,
   Suporte, Atendimento ao Usuário, Agendamento); o indicador de domínio
   mostra a intenção e, no menu ⚙️ > Métricas, o modelo local x externo.
3. **RAG de documentos (R4):** pergunta de suporte técnico respondida sem
   `[Fonte:]` no texto (a fonte aparece no painel ⚙️ de métricas) e com o card de
   download do manual. Use uma pergunta cujo trecho de maior score venha de um
   arquivo (ex.: `idbox-guia.md`); "primeiros passos do IDBox" cai numa página
   do crawler e o card mostra a URL como título.
4. **Imagem (R6):** enviar a foto de um produto (identificação) e, depois de o
   assistente pedir, um comprovante (OCR + conversão de reserva). Várias
   variantes do mesmo modelo compartilham a mesma foto (ex.: iDFace Max FP/A e
   FP/M), então a foto não separa as variantes: use um produto de foto única.
   O comprovante exige uma reserva pendente do mesmo valor (o chat só propõe,
   quem grava a reserva é o MCP B2B). Se o valor não aparecer no texto lido
   (imagem pequena ou comprimida, fonte grande sobre fundo texturizado), o
   sistema nega e pede um comprovante legível; use o arquivo original, não uma
   cópia reduzida.
5. **Áudio (R2, R5):** gravar uma pergunta e ver a transcrição entrar no chat.
   O microfone só funciona em `https://augustoglauco.duckdns.org:3443` ou em
   `http://localhost:3001`; pelo IP da LAN ou pelo domínio em `http://`, o
   botão fica desativado ("exige conexão segura").
6. **Agendamento (R11):** pedir uma visita; conferir o evento no Google
   Calendar (roteiro detalhado na seção anterior).
7. **Tom e atendimento humano (R8):** escrever com frustração; a conversa vai
   para a fila em `/admin/atendimento`, onde um atendente assume.
8. **Memória e perfil (R9, R10):** reabrir a conversa e mostrar o resumo; em
   `/admin`, a classificação Cliente / Lead / Esporádico.
9. **MCP B2B (R12):** `cliente-b2b` (Streamlit) consultando estoque/preço e
   reservando; ver `docs/Manuais/MANUAL_INTEGRACAO_MCP_B2B.md`.
10. **Agente de estoque (R13):** após uma reserva, mostrar o aviso em
    `/admin/mensagens`.
11. **Resultados (Fase 10):** `/avaliacao` com os gráficos e os balões "i".

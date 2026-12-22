# Roadmap de Implementação

Checklist de tarefas do MVP, organizado por fases com dependências (sem
prazos fixos — a ordem é lógica, não temporal). Cada item referencia o
requisito funcional (`Rn`, ver `docs/ARCHITECTURE.md`, Seção 3). Marque
`- [x]` ao concluir e mantenha os comentários `# MVP: ...` combinados no
código (ver `CLAUDE.md`).

Convenção de status: `- [ ]` pendente · `- [~]` em andamento · `- [x]` feito.

## Fase 0 — Fundamentos e Infraestrutura

- [x] Provisionar ambiente com GPU (mínimo 16GB de VRAM) e stack de
      inferência local (Ollama ou vLLM) — confirmado: NVIDIA RTX 4080 com
      16376MiB de VRAM (`nvidia-smi`), Ollama 0.30.6 instalado e rodando
      (`localhost:11434`), modelo carregado 100% na GPU (`ollama ps`)
- [x] Criar estrutura inicial do repositório conforme `docs/CONVENTIONS.md`
      (monorepo `backend/` + `frontend/`, pastas de módulo vazias)
- [x] Configurar `.env.example` e carregamento de configuração
      (pydantic-settings ou equivalente) — `backend/src/app/config.py`
- [x] Configurar logging estruturado com ID de conversa (pré-requisito de R9)
      — `backend/src/app/logging_config.py` (contextvar + formatter JSON).
      Correção de 2026-09-25: nada preenchia o contextvar e todo log saía com
      `conversation_id: null`; agora `POST /api/chat/messages` o define no
      início da requisição e do stream SSE (`app.api.chat`).
- [x] Configurar lint/format (ruff/black) e pipeline de testes (pytest) —
      `backend/pyproject.toml` ([tool.ruff], [tool.pytest.ini_options])
- [x] Roteiro de teste local para o loop "agente implementa na nuvem,
      desenvolvedor valida na máquina com GPU" —
      `./testar.sh` na raiz atualiza o código, reinicia o backend, roda
      `backend/scripts/teste_local.py` e dá push do relatório em
      `testes_locais/` (primeira suíte: `vendas`, R12). Ver
      `docs/TESTE_LOCAL.md`.

## Fase 1 — Modelo Local e Roteador Básico (R1, R3)

- [x] Subir modelo open-source quantizado 7B–8B via **Ollama** (decisão
      fechada, ver `docs/ARCHITECTURE.md` tabela de escopo) — cliente HTTP
      implementado (`app.router.ollama_client`) com testes; Ollama instalado
      e rodando no ambiente de desenvolvimento (`ollama --version` 0.30.6,
      API respondendo em `localhost:11434`); `OllamaClient` verificado com
      chamada real (não mockada) contra `gemma4:12b-it-q4_K_M`, já disponível
      localmente — resposta correta, todos os campos de `LLMResponse`
      (tokens, breakdown de duração, custo zero) conferidos. A comparação
      entre os 9 candidatos (qual modelo usar como `LOCAL_MODEL_NAME` final)
      fica para a Fase 10 — ver nota ali
- [x] Implementar cliente de modelo externo via **OpenRouter**
- [x] Implementar classificador de intenção simples (regras + LLM) para
      decidir entre modelo local, modelo externo e RAG — domínios
      Vendas/Suporte/Atendimento tentam local+RAG primeiro, escalando para
      externo se fora de escopo, RAG vazio ou complexidade alta;
      Agendamento sempre local. Estratégia de sinal de complexidade
      (heurística ou LLM) selecionável por config
      (`ROUTER_COMPLEXITY_STRATEGY`)
- [x] **Revisitar a resolução de ambiguidade entre domínios no
      classificador (2026-10-04).** Medindo o matcher de verdade mensagem a
      mensagem contra o dataset de `eval/router_intents/` (não só a nota de
      prosa da rodada de 2026-09-30, que estava imprecisa): dos 19 erros da
      heurística pura, só 11 eram "0 domínios casados" (sinônimo fora da
      lista de `_DOMAIN_KEYWORDS`), 7 já casavam 2 domínios ao mesmo tempo
      (conflito real, não lacuna de vocabulário) e 1 era um match único
      errado. Ampliadas 12 keywords (`vendas`: desconto/vende/compatível;
      `suporte`: não liga/manutenção/barulho/resetar/configurar/biometria;
      `atendimento`: reclamar/atraso; `agendamento`: técnico), cada uma
      validada contra as 40 mensagens rotuladas antes de aplicar (zero
      regressão). **Decisão consciente de não resolver os 7 casos de
      conflito por ordem de prioridade fixa**: a mesma dupla de keywords tem
      o gabarito esperado em direções opostas em casos diferentes do
      dataset — uma prioridade fixa acertaria um e erraria o outro, e
      destravaria o atalho rápido da heurística, pulando a consulta ao LLM
      que hoje resolve esses 7 casos corretamente em produção
      (`heuristica_llm`). Resultado: heurística pura sobe de 52,5% para
      77,5% (31/40); `heuristica_llm` continua em 95,0% (não dependia da
      heurística para os 7 casos de conflito) — o caso de match-único-errado
      corrigido (agora cai no LLM em vez de decidir sozinho) passou a errar
      por julgamento genuíno do LLM, mesma categoria de caso discutível já
      documentada. Detalhes completos e tabela comparativa em
      `backend/eval/router_intents/README.md`; testes novos em
      `backend/tests/test_classifier.py`.
- [x] Garantir que o classificador considera as últimas 1–3 mensagens da
      conversa (não só a mensagem isolada), para resolver confirmações
      curtas a ofertas feitas pelo próprio assistente (ex.: aceite de
      agendamento proposto)
- [x] Adicionar log básico de decisões do roteador (intenção escolhida,
      custo/latência estimados)
- [x] Atalho de saudação/cortesia pura no classificador (2026-10-13):
      "bom dia!", "olá", "obrigado" viram `fora_escopo`/`baixa` sem LLM nem
      RAG (`provider_efetivo="regras"`). Antes, o LLM local classificava
      "bom dia" em `atendimento`, o RAG voltava vazio (~10 s) e o roteador
      escalava ao externo por `rag_vazio`. Cortesia com conteúdo ("bom dia,
      quero um orçamento") segue o fluxo normal.
- [x] Consistência de quantidade e fechamento em Vendas (2026-10-13): o
      texto citava 2 unidades (estoque do CD-RJ) com card de 1, e "sim feche
      o pedido" virava `quantidade: 2` e "vou iniciar o fechamento" (o chat
      não cria pedidos). Corrigido com a linha "Quantidade do pedido do
      cliente" no bloco do catálogo e regra de quantidade no extrator.
      Playbook de Vendas (a pedido do usuário): logado → oferece prosseguir
      com o fechamento; não logado → só a proposta e aviso de que fechar
      exige login; visita só se o cliente desistir.

## Fase 2 — Entrada Multimodal e RAG Textual (R2, R4, R5)

- [x] Implementar entrada de texto e áudio no chat — `POST
      /api/chat/messages` (`backend/src/app/api/chat.py`,
      `backend/src/app/models/chat.py`), encaminhando ao orchestrator com
      histórico em memória por processo (últimas 1-3 mensagens por
      `conversation_id`; desde a Fase 6 esse histórico vem do Postgres, ver
      `app.memory.store`); campo `audio` (base64) processado via STT quando
      presente, com fallback para `payload.message` se a transcrição vier
      vazia (`# MVP: ...`). Resposta passou a ser **streaming via SSE**
      (`text/event-stream`, eventos `conversation`/`transcription`/`status`/
      `token`/`done`/`error`) em vez do JSON síncrono original — ver decisão
      registrada em `docs/ARCHITECTURE.md` §5 ("Streaming SSE do chat") e
      contrato completo em `docs/FRONTEND.md` §4. A busca do RAG
      (`orchestrator.handle_message`) tenta primeiro a mensagem isolada e,
      se vier vazia e houver histórico recente, tenta de novo com o
      histórico concatenado — evita escalar desnecessariamente para o
      externo em mensagens de acompanhamento (ex.: "quais outras opções?")
      — ver decisão registrada em `docs/ARCHITECTURE.md` §5 ("RAG com
      contexto de fallback")
- [x] Implementar STT (áudio → texto) com suporte a pelo menos dois formatos
      comuns (ex.: wav e mp3) — `backend/src/app/stt/whisper_client.py`
      (faster-whisper, GPU local), formato detectado pelo conteúdo dos bytes
- [x] Implementar ingestão de PDFs/textos e busca vetorial (RAG) —
      `backend/src/app/rag/` (`embeddings.py`: sentence-transformers
      `paraphrase-multilingual-MiniLM-L12-v2`, config `RAG_EMBEDDING_MODEL`;
      `chunking.py`: tamanho fixo com overlap, preferindo cortar em quebra
      de linha quando há uma dentro da janela; `pdf_extract.py`:
      `pdfplumber` com detecção de layout em 2 colunas (ver decisão
      registrada em `docs/ARCHITECTURE.md` §5, 2026-09-17 — trocado de
      `pypdf`, que embaralhava a ordem de leitura em catálogos com produtos
      lado a lado);
      `qdrant_client.py`: `QdrantRAGClient`, busca filtrada por `domain` via
      payload filtering na collection `docs_texto`). `NullRAGClient` trocado
      pelo cliente real em `app.main`; conteúdo dos documentos recuperados
      passa a ser injetado no prompt do LLM em `orchestrator.py`
      (`_build_prompt`), preservando a decisão de roteamento (sinal vazio x
      não-vazio) já existente. Ingestão de exemplo:
      `backend/scripts/ingest_sample_docs.py` +
      `backend/scripts/sample_docs/{vendas,suporte,atendimento}/*.txt`.
      Testado contra o Qdrant real (`docker-compose.yml`, porta 6335) e com
      `AsyncQdrantClient(location=":memory:")` nos testes automatizados.
      Fora deste item: reranking (BM25 + score, ver tabela de escopo),
      deduplicação/re-ingestão incremental, conector de BD relacional e
      crawler de sites (itens separados da Fase 2, ver abaixo)
- [x] Implementar conector de leitura a um banco de dados relacional
      (`# MVP: somente leitura, sem sincronização incremental`) —
      `backend/src/app/rag/db_connector.py` (leitura genérica via reflexão de
      tabela do SQLAlchemy, `read_table_as_text`), tabela fixture `produtos`
      criada/semeada por migração
      (`backend/migrations/versions/0003_produtos_fixture.py`), script CLI
      `backend/scripts/ingest_db_table.py` (mesmo padrão de
      `ingest_sample_docs.py`) reaproveitando `app.rag.ingest.ingest_bytes`
      (um documento por linha lida) — decisão registrada em
      `docs/ARCHITECTURE.md` §5
- [x] Implementar crawler disparado manualmente pelo admin a partir de uma
      URL semente (interna ou externa), com profundidade e teto de páginas
      parametrizáveis por execução, sem agendamento (`# MVP: escopo
      restrito`) — ver
      `docs/superpowers/specs/2026-09-19-crawler-paginas-design.md`
- [x] Progresso do crawler em tempo real (SSE): endpoint
      `GET /api/rag/crawler/run/stream` emite eventos por página
      (`visitando`/`ingerida`/`enfileirada`/`erro`/`done`); `crawl_stream()`
      é um gerador assíncrono que centraliza o BFS. No frontend,
      `runCrawlerStream()` consome o SSE (fetch+getReader, mesmo padrão do
      chat) e o `CrawlerPanel` mostra URL atual, contadores ao vivo e um
      heartbeat ("última atividade há Xs") com aviso de possível travamento
      após silêncio prolongado. O `POST /api/rag/crawler/run` clássico
      (síncrono), mantido em paralelo durante a validação do novo fluxo, foi
      **removido** depois que o streaming foi confirmado — o SSE é agora o
      único endpoint de disparo do crawl (dívida técnica quitada). Junto,
      caíram o wrapper `crawl()` e os schemas `CrawlRunRequest`/
      `CrawlRunResponse` do backend e a função `runCrawler()` clássica do
      frontend (o tipo `CrawlRunResponse` do frontend segue como shape do
      evento `done`).
- [x] Crawler com escolha de collection e de domínio (2026-10-31): o stream
      recebe `collection_id`; **toda** página vai para a fila com o domínio
      sugerido pelo LLM e nada é ingerido sem aprovação (o caminho automático
      por limiar foi removido a pedido); a fila troca domínio e collection por
      página; `crawler_pending_pages.collection_id` (migração `0029`). Decisão
      em `docs/ARCHITECTURE.md`.
- [x] Crawler corrigido para sites de documentação (2026-10-31): links do
      `<nav>` coletados antes do descarte, deduplicação por URL final após
      redirect e retry com recuo em 429/5xx/timeout na classificação (falha
      esgotada = confiança 0, vai para a fila). Decisão em
      `docs/ARCHITECTURE.md`.
- [x] Implementar endpoint HTTP de upload para ingestão de documentos no RAG
      (`POST /api/rag/documents`, `backend/src/app/api/rag.py`), complementando
      `backend/scripts/ingest_sample_docs.py` — decisão registrada em
      `docs/ARCHITECTURE.md` §5. Reaproveita `app.rag.ingest.ingest_bytes`
      (refatorado a partir de `ingest_file`, que agora delega para a mesma
      função a partir de `path.read_bytes()`); erros de formato de arquivo
      (`.csv` etc.) viram 400, domínio inválido 422 (`Literal` do Pydantic),
      texto não-UTF-8/PDF corrompido também 400 (`UnicodeDecodeError`/
      `PdfExtractionError` tratados explicitamente — sem isso viravam 500
      crus),
      Qdrant indisponível 503

## Extra fora do MVP — Registro e Configuração de Ingestão do RAG

> Pedido explícito do usuário, fora do escopo original do MVP (ver
> `docs/ARCHITECTURE.md` §5 e
> `docs/superpowers/specs/2026-09-14-registro-documentos-rag-design.md`).
> Três entregas combinadas na mesma sessão de brainstorming (2026-09-14).

- [x] **Entrega A** — registro de documentos ingeridos (Postgres,
      `rag_documents`) + exclusão (registro + pontos no Qdrant), com página
      `/admin/ingestao` reorganizada em abas (Radix UI)
- [x] **Entregas B+C+D** — perfis de collection configuráveis (chunk
      size/overlap, modelo de embedding/dimensão/métrica de distância,
      HNSW, quantização de vetores, payload indexing) combinadas numa só
      entrega (ficaram interdependentes na sessão de brainstorming de
      2026-09-15), com playground de busca comparativo entre collections e
      reingestão de um documento em outra collection. Ver
      `docs/superpowers/specs/2026-09-15-rag-collections-config-design.md`.
- [x] **Ingestão restrita ao canal MCP B2B** — collections ganham finalidade
      (`purpose`: `chat` vs `mcp_b2b`); o admin ingere documentação exclusiva
      do canal MCP B2B numa collection dedicada `mcp_b2b`, que nunca é ativada
      (ativação bloqueada com 409) nem buscada pelo chat público (guarda de
      defesa em profundidade em `ActiveCollectionRagClient.search`). Só a
      **ingestão + isolamento** (metade 1); o **consumo** dessa collection
      pelo servidor MCP B2B fica na Fase 5 (R12). Segue fora do MVP:
      autenticação por parceiro, isolamento multi-tenant, exposição pública
      (revisto em 2026-09-25: exposição com chave por parceiro entrou no
      MVP, ver Fase 5).
      Ver `docs/superpowers/specs/2026-09-21-ingestao-mcp-b2b-design.md`.
- [x] **Expansão de Finalidades (`purpose`) e UX do Painel de Ingestão (2026-10-03)** —
      Collections ganham suporte a finalidade `admin` (além de `chat` e `mcp_b2b`),
      criando collections exclusivas para buscas administrativas. Painel de Ingestão
      `/admin/ingestao` reorganizado com Master Card unificado e filtros na tabela de
      documentos (nome, domínio, collection, período).
- [x] **Scroll Interno Responsivo com Cabeçalhos Sticky (2026-10-03)** —
      Tabelas de produtos (`/admin/produtos`), catálogo público (`/produtos`) e documentos
      de ingestão (`/admin/ingestao`) passam a utilizar containers com `max-h-[...vh]` e
      scroll interno, preservando os cabeçalhos fixos no topo (sticky header) e melhorando
      significativamente a navegação em celulares (mobile).
- [x] **Especificação Arquitetural de Transbordo para Atendimento Humano (2026-10-03)** —
      Design completo de central de suporte ao vivo (*Human-in-the-Loop / Live Agent Takeover*)
      com locks atômicos, fila simultânea de múltiplos operadores e pausa da IA durante o
      atendimento. Ver `docs/superpowers/specs/2026-10-03-atendimento-humano-transbordo-design.md`.
- [x] **Destaque de Provedor Externo e Roteamento Local de Saudações (2026-10-03)** —
      Respostas do assistente geradas por LLM externo ganham destaque em fundo vermelho clarinho
      (`bg-red-50`). Mensagens `fora_escopo` de baixa complexidade (como saudações "boa noite", "olá")
      passam a ser atendidas diretamente pelo LLM local (Ollama) com o novo `_FORA_ESCOPO_PLAYBOOK`,
      evitando chamadas desnecessárias à nuvem.
- [x] **Uma Collection Ativa Independente por Finalidade e UX da Tabela (2026-10-03)** —
      Evolução do sistema RAG para suportar uma collection ativa independente por `purpose` (`chat`,
      `mcp_b2b` e `admin`). A ativação de uma collection para um purpose desativa apenas a collection
      anterior do mesmo purpose. Adicionado painel visual com cards de collections ativas por finalidade
      na aba Configuração de `/admin/ingestao`, abas de filtro rápido por finalidade na tabela, ativação
      imediata no modal de criação e criação rápida com ativação automática. Substituição dos botões
      de texto "Ativar" e "Excluir" por ícones SVG compactos para eliminar a rolagem horizontal da tabela.
      Portal flutuante adaptativo (`CollectionOptionCard.tsx`) com contagem de arquivos e todos os
      parâmetros técnicos no hover. Playground restrito a comparar collections da mesma finalidade.
- [x] **Desacoplamento do CRUD de Produtos do RAG e Autoridade Única no SQL (2026-10-03)** —
      Remoção do hook de sincronização automática de produtos no RAG (`product_sync.py`), eliminando a
      geração de arquivos sintéticos de texto (`produto_*.txt`) no Qdrant. Catálogo, preços, compatibilidades
      e estoque por CD unificados 100% no PostgreSQL (`SalesCatalogClient` e `app.db.catalog`). Expurgo
      completo dos 14 documentos sintéticos legados do PostgreSQL, do Qdrant e do disco.
- [x] **Catálogo B2B: Estoque Detalhado por CD e Agrupamento de Preços (2026-10-03)** —
      Na tabela de produtos (`/admin/produtos`), exibição do estoque total com tooltip detalhado
      revelando a quantidade por Centro de Distribuição (CD-SP, CD-MG, CD-PR). Agrupamento dos preços
      de revendedor e de venda com destaque visual. Padronização terminológica formal de "fornecedor"
      para "revendedor" em toda a base de código, schemas e migrations.
- [x] **Características Multimodais do Modelo no Hover (2026-10-03)** —
      Componente `ModelCharacteristicsPanel` exibido ao passar o mouse sobre os cards de modelos
      locais e externos em `/admin/modelos`, apresentando janelas de contexto, capacidades de entrada
      e saída (texto, imagem, áudio), provedores e preços por milhão de tokens. Cache persistido no
      PostgreSQL (`model_characteristics`) com expiração de 7 dias e botão de atualização forçada manual.
      Três fontes de dados (OpenRouter API, Ollama `/api/show`, Hugging Face Hub API) e `Tooltip`
      estendido com gatilho customizado — decisão registrada em `docs/ARCHITECTURE.md` §5. Verificação
      manual end-to-end feita via curl contra os três endpoints de características (OpenRouter, Ollama
      instalado e preview Hugging Face), com ambos os modelos de texto e multimodais confirmados.
      Testes novos: `backend/tests/test_model_catalog_characteristics.py`, `backend/tests/test_model_catalog_api.py`,
      `backend/tests/test_model_catalog_schemas.py`, `backend/tests/test_db_models.py`,
      `frontend/tests/components/ModelCharacteristicsPanel.test.tsx`,
      `frontend/tests/lib/hooks/useModelCharacteristics.test.ts`,
      `frontend/tests/lib/api/modelCatalog.test.ts`, `frontend/tests/components/Tooltip.test.tsx`,
      `frontend/tests/components/OpenRouterModelCard.test.tsx`,
      `frontend/tests/components/LocalModelsTable.test.tsx` e
      `frontend/tests/components/PullModelForm.test.tsx`.
- [x] **Residência na VRAM, Warmup de Boot e Persistência de Configurações (2026-10-03)** —
      Configuração do parâmetro `keep_alive` (`"-1"`) no `OllamaClient` para manter o modelo local
      permanentemente carregado na VRAM da GPU, eliminando o cold start de 10-30s após 5 minutos de
      inatividade. Warmup assíncrono não bloqueante via `lifespan` do FastAPI (`preload()`) disparado
      no boot do servidor. Persistência permanente de todos os parâmetros de execução (`RuntimeSettings`)
      na tabela `app_settings` do PostgreSQL (migration Alembic `0017_app_settings.py`), restaurados
      automaticamente no startup. Endpoints operacionais `POST /preload` e `POST /unload` e interface
      completa em `/admin/modelos` com monitor de VRAM em tempo real (GB), seletor de tempo de retenção
      e botões de ação imediata.

## Extra fora do MVP — Gerenciador de Modelos Locais (Ollama)

> Pedido explícito do usuário, fora do escopo original do MVP (ver
> `docs/ARCHITECTURE.md` §5 e
> `docs/superpowers/specs/2026-09-16-local-model-manager-design.md`).

- [x] **Gerenciador de modelos locais** — tela `/admin/modelos` para
      listar/ativar em runtime/baixar/desinstalar (Ollama ou Hugging Face GGUF) modelos
      locais de chat, sem bloquear o backend durante o download. Não
      substitui a escolha formal de produção da Fase 10. Seção "Parâmetros
      de execução" na mesma tela ajusta em runtime a temperatura do modelo
      local, os timeouts local/externo e a flag de fallback de domínio do
      RAG (`GET`/`PUT /api/admin/runtime-settings`) — decisão registrada em
      `docs/ARCHITECTURE.md` §5
- [x] **Provedor alternativo do classificador de intenção — TypeSafe Jev
      (OpenRouter)** — `intent_router_provider` (`"heuristica_llm"` default
      ou `"jev_openrouter"`) na mesma seção "Parâmetros de execução",
      alternando o classificador do roteador entre a heurística local
      (padrão) e o modelo de decisão estruturada Jev via endpoint dedicado
      `POST https://openrouter.ai/api/v1/systemone` do OpenRouter, com
      fallback gracioso para a heurística em qualquer falha — decisão
      registrada em `docs/ARCHITECTURE.md` §5
- [x] **Modelo externo (OpenRouter) trocável em runtime** — card na tela
      `/admin/modelos` com sugestões de modelos populares e gratuitos e
      histórico local; campo `external_model_name` em
      `/api/admin/runtime-settings` (commit `d1c567a`, 2026-09-27; decisão
      registrada em `docs/ARCHITECTURE.md` §5 na revisão de 2026-09-28)
- [x] **Contabilizador de Tokens Internos/Externos, Custos Segregados (Texto + Visão) e Relatórios de Chats Encerrados** —
      Implementado o subsistema de contabilidade de tokens (internos vs. externos) com segregação de custo
      de entrada ($USD) e saída ($USD) para modelos remotos (OpenRouter), incluindo modelo de texto e visão
      computacional externa (`describe_image`). Ciclo de vida da conversa (`conversas.status` aberta/encerrada, `encerrada_em`,
      `motivo_encerramento`, migração Alembic `0018_conversas_status_custos.py`) com botão de encerramento
      manual no widget e worker de inatividade de 30 minutos em background (`inactivity_closure_worker`).
      Endpoint analítico `GET /api/admin/metrics/tokens-and-costs` e dashboard de relatórios em `/admin/metricas` com KPIs
      em tempo real e detalhamento diário (2026-10-04) (endpoint substituído por
      `GET /api/admin/metrics/ai-usage` no item E, 2026-10-08 — ver Fase "Extra fora do MVP —
      Ledger Unificado de Uso de IA").
      Design Spec em [`docs/superpowers/specs/2026-10-03-contabilizador-tokens-custos-design.md`](docs/superpowers/specs/2026-10-03-contabilizador-tokens-custos-design.md).
      Plano de implementação em [`docs/superpowers/plans/2026-10-03-contabilizador-tokens-custos.md`](docs/superpowers/plans/2026-10-03-contabilizador-tokens-custos.md).
- [x] **Dashboards e Gráficos Dinâmicos Gerados via Chat com Persistência Permanente & Agente Analítico LLM** —
      Permite ao Administrador solicitar gráficos analíticos em linguagem natural no chat
      com pipeline dinâmico inteligente (`AnalyticsAgent`):
      1) Interpreta dados customizados digitados diretamente pelo usuário no prompt (ex: "SP: 150, RJ: 90");
      2) Executa consultas analíticas dinâmicas em Text-to-SQL seguro via PostgreSQL (`safe_sql.py` com SELECT estrito, whitelist de tabelas e limite 50);
      3) Persiste a estrutura declarativa, configurações Recharts e dados na tabela `admin_charts` do
      PostgreSQL (migration `0019_admin_charts.py`).
      Exibição de cards ricos inline (`CardGrafico` / `ChatChartCard`), endpoints REST administrativos
      (`/api/admin/charts`) com suporte a refresh inteligente (`dynamic_sql:` e dados do usuário),
      fixar/desafixar e exclusão, galeria permanente no frontend em `/admin/dashboards` com Recharts,
      e modal de criação manual `CreateChartModal` para inserção direta de dados pelo administrador (2026-10-04).
      Design Spec em [`docs/superpowers/specs/2026-10-04-dashboards-dinamicos-admin-design.md`](docs/superpowers/specs/2026-10-04-dashboards-dinamicos-admin-design.md).
      Planos de implementação em [`docs/superpowers/plans/2026-10-04-dashboards-dinamicos-admin.md`](docs/superpowers/plans/2026-10-04-dashboards-dinamicos-admin.md) e [`docs/superpowers/plans/2026-10-04-llm-dynamic-charts-agent.md`](docs/superpowers/plans/2026-10-04-llm-dynamic-charts-agent.md).
      > Correção (2026-10-08, bug relatado: cliente comum enviando comprovante
      > de pagamento recebia a mensagem de bloqueio "recurso exclusivo para
      > administradores" de gráficos em vez de ter o comprovante processado):
      > `extract_prompt_inline_data` (`app/services/analytics_agent.py`), ao
      > contrário de `detect_chart_request`, não tem nenhum gatilho de
      > palavra-chave — dispara com qualquer texto contendo 2+ padrões
      > "rótulo: número", exatamente a forma do texto OCR de um comprovante
      > real (ex.: "Valor: R$ 150,00", "Código de autenticação: 123456789").
      > Esse bloco (`handle_message`) rodava antes da detecção de intenção
      > de comprovante (`detectar_intencao_comprovante`), interceptando a
      > mensagem com `return` antes que o fluxo de comprovante tivesse
      > qualquer chance de rodar. Reproduzido e confirmado empiricamente
      > (`extract_prompt_inline_data` chamado direto com texto OCR
      > realista) antes da correção, por `superpowers:systematic-debugging`.
      > Corrigido movendo `eh_intencao_comprovante =
      > detectar_intencao_comprovante(message)` para ANTES do bloco de
      > gráficos e condicionando `chart_request` a `not
      > eh_intencao_comprovante` — uma mensagem já reconhecida como
      > comprovante nunca mais é avaliada como pedido de gráfico. Teste de
      > regressão em `tests/test_chat_chart_card.py`
      > (`test_orchestrator_comprovante_com_ocr_nao_e_interceptado_pelo_gate_de_grafico`),
      > verificado contra a versão com o bug antes do fix. Suíte completa
      > (962 testes) e lint confirmados sem regressão.
- [x] **Download de Documentos RAG de Origem Direta no Chat via Cards Ricos** —
      Identificar automaticamente documentos fonte no RAG com alto grau de relevância (`score >= 0.65`)
      na busca vetorial do Qdrant e emitir o card rico `CardDocumentoDownload` na resposta do chat.
      Servimento seguro de PDFs/textos via endpoint `GET /api/rag/documents/{id}/download`, com controle
      de permissão por finalidade (`purpose="admin"` exige token) e botão de download direto no widget.
      Design Spec em [`docs/superpowers/specs/2026-10-04-download-documentos-rag-chat-design.md`](docs/superpowers/specs/2026-10-04-download-documentos-rag-chat-design.md).
      Plano de implementação em [`docs/superpowers/plans/2026-10-04-download-documentos-rag-chat.md`](docs/superpowers/plans/2026-10-04-download-documentos-rag-chat.md).

## Extra fora do MVP — Gestão de Produtos no Admin, Ingestão de Catálogos (PDF/Imagens) e Catálogo Visual CLIP

> Pedido explícito do usuário, fora do escopo original do MVP (ver
> `docs/ARCHITECTURE.md` §5 e
> `docs/superpowers/specs/2026-09-25-admin-produtos-catalogo-design.md`).

- [x] **Modelo de Dados & Migração Alembic `0013`** — campos `preco_base_fornecedor` e `imagem_url` adicionados à tabela `produtos`; nova tabela `produto_imagens` criada no Postgres para suportar múltiplas fotos associadas a cada produto com FK cascade e chave para o vetor no Qdrant.
- [x] **Armazenamento e Servimento Estático Seguro** — armazenamento físico em `data/product_images/` com área de rascunho temporária `temp/` para conferência, servimento estático seguro com validação de path traversal e detecção MIME em `GET /api/uploads/produtos/{filename}`.
- [x] **Catálogo Visual CLIP Integrado** — enriquecimento de payload dos vetores no Qdrant (`catalogo_imagens`) com `produto_id` e `imagem_url`, permitindo que fotos cadastradas ou importadas pelo admin sejam imediatamente encontradas pela busca visual no chat.
- [x] **API Administrativa de Produtos & Extração com SSE** — CRUD completo de produtos (`GET/POST/PUT/DELETE /api/admin/produtos`), upload avulso de imagens com indexação CLIP imediata, e pipeline híbrido de extração página a página de PDFs multipáginas e múltiplas imagens (`POST /api/admin/produtos/catalogo/extrair/stream`) com streaming SSE e gravação do lote aprovado (`POST /api/admin/produtos/catalogo/confirmar`).
- [x] **Interface Administrativa Human-in-the-Loop** — tela `/admin/produtos` acessível pelo menu ⚙️ com tabela de produtos, cálculo de margem comercial, cadastro/edição modal e assistente de importação de catálogos com conferência prévia página a página.
- [x] **Importação de catálogo por arrastar/colar e arquivos de texto** — `CatalogImportModal` aceita soltar arquivos sobre o modal, colar (Ctrl+V: imagem, arquivo ou texto, que vira `.txt`), acumula arquivos com remoção individual e recusa tipos não suportados; backend passou a aceitar `.txt`/`.md`/`.csv` (blocos de 6000 caracteres, modelo local). Testes em `test_catalog_extractor.py` e `CatalogImportModal.test.tsx`.

- [x] **Estoque por CD, desconto por volume e compatibilidade no admin** —
      abas no formulário de produto, rotas
      `/api/admin/produtos/{id}/estoque|descontos-volume|compatibilidades` e
      combobox com busca para escolher o produto compatível (commits
      `a6c530d`, `9f3db9a`, `d596282`, 2026-09-27; registrado na revisão de
      2026-09-28)
- [x] **Intervalo de páginas na extração de catálogos PDF** — campo
      `page_range` (`1-5`, `2, 5, 8`, `3-`, `-4`) no upload do extrator
      (commit `bae66bd`, 2026-09-27; registrado na revisão de 2026-09-28)
- [x] **Robustez da visão externa na importação de catálogo** — achado em
      teste manual (2026-10-03): upload de imagem avulsa dependia só da
      visão externa (sem fallback local, que não tem chamada multimodal) e
      uma falha transitória (`429` de modelo `:free` do OpenRouter) virava
      silenciosamente "nenhum produto detectado". `OpenRouterClient.describe_image`
      ganhou retry com backoff curto para status transitório (`429`/`5xx`);
      `CatalogPageResult` ganhou campo `erro` que o `CatalogImportModal`
      exibe distinto de "nenhum produto encontrado". `.env`/`.env.example`:
      `EXTERNAL_VISION_MODEL_NAME` passou a ter um default (`google/gemma-4-31b-it:free`).
      Testes em `test_openrouter_client.py` e `test_catalog_extractor.py`
      (backend) e `CatalogImportModal.test.tsx` (frontend).
- [x] **Investigar visão multimodal no modelo local** — decisão tomada em
      2026-10-06 (`docs/ARCHITECTURE.md` §4, "visão multimodal local
      resolvida"): o `LOCAL_MODEL_NAME` já em produção
      (`gemma4:12b-it-q4_K_M`) já tem capability `vision` nativa (projetor
      CLIP embutido, achado não óbvio), confirmado em teste isolado contra
      imagens reais de produto/comprovante com os prompts exatos de
      produção — não é preciso baixar nem manter residente um segundo
      modelo (Qwen2.5-VL, Gemma 3 etc. foram mapeados como alternativas e
      descartados por ora). A *implementação* (religar visão no fluxo de
      chat/catálogo usando esse achado) é o item novo logo abaixo, ainda
      pendente.

## Fase 3 — RAG Multimodal, Tratamento de Imagem e Domínios (R4, R6, R7)

- [x] Implementar entrada de imagem no chat (fluxo básico)
- [x] Implementar OCR para imagens dirigidas (ex.: comprovante solicitado
      pelo sistema)
- [x] Implementar busca multimodal via embeddings (ex.: CLIP) sobre um
      catálogo de imagens ampliado (`# MVP: catálogo ampliado, não completo`)
- [x] Implementar reranking básico dos resultados de busca por imagem —
      `app.rag.image_search.rerank_image_results`: busca pool maior
      (`top_k * 3`) e reordena com bônus por domínio consultado antes de
      cortar para `top_k` (score exibido inalterado). Decisão registrada em
      `docs/ARCHITECTURE.md` §5; testes em `tests/test_rag_clip.py`
- [x] Implementar fallback para busca externa de imagem quando não encontrado
      no catálogo interno — motor `app.rag.image_identification`
      (`identify_product_by_image`): CLIP interno (aceita se score >=
      `IMAGE_INTERNAL_CONFIDENCE`) → visão externa via OpenRouter
      (`describe_image`, retorna JSON {produto, e_do_portfolio, confianca}) →
      se do portfólio e confiança >= `IMAGE_EXTERNAL_CONFIDENCE`, busca
      detalhes no RAG de texto pelo nome (+ contexto recente); senão "não
      identificado". Endpoint `POST /api/rag/images/identify` e integração no
      chat (imagem sem `image_intent` = identificação, que é o padrão; OCR só
      com `image_intent="documento"`). Três parâmetros parametrizáveis em
      runtime (`EXTERNAL_VISION_MODEL_NAME`, `IMAGE_INTERNAL_CONFIDENCE`,
      `IMAGE_EXTERNAL_CONFIDENCE`) via `/admin/modelos`. Decisão registrada em
      `docs/ARCHITECTURE.md` §4; testes em `tests/test_image_identification.py`,
      `tests/test_image_api.py`, `tests/test_openrouter_client.py`,
      `tests/test_runtime_settings_api.py`.
      > NOTA (atualizada em 2026-10-06): o frontend (MVP) nunca chegou a
      > implementar um botão/estado dedicado de "enviar comprovante" — nunca
      > preenche `image_intent`. Depender só dele deixava o modo documento
      > inatingível mesmo quando o assistente já tinha pedido o comprovante:
      > uma foto legendada "segue comprovante" caía sempre na identificação
      > de produto. `app.api.chat` agora também ativa o modo documento
      > quando a legenda/mensagem junto da imagem bate com a mesma heurística
      > de texto do comprovante sem anexo
      > (`sales_catalog.detectar_intencao_comprovante`) — `image_intent`
      > explícito continua aceito (ex.: telas de admin). Teste de regressão:
      > `test_chat_api_endpoint_comprovante_imagem_sem_image_intent_explicito`
      > em `tests/test_chat_conversao_reserva.py`.
      > Melhoria (2026-10-08, a pedido do desenvolvedor): a nota acima ainda
      > exigia uma legenda que batesse a heurística — uma foto SEM legenda
      > nenhuma de um cliente com reserva pendente (`status` "reservado"/
      > "pagamento_divergente") continuava caindo em identificação de
      > produto. `app.api.chat` agora também consulta
      > `sales_catalog.buscar_reserva_ativa` (por `conversation_id`/
      > `user_email`) antes da decisão de imagem: havendo reserva pendente,
      > o modo comprovante é tentado mesmo sem legenda/`image_intent`. Se o
      > OCR não confirmar que o conteúdo parece um comprovante de verdade
      > (`sales_catalog.texto_parece_conteudo_de_comprovante`), o fluxo volta
      > para identificação de produto em vez de insistir (ex.: cliente com
      > pendência manda foto de um produto, não do pagamento). Falha do
      > banco na consulta de reserva degrada graciosamente (mesmo padrão de
      > `_carregar_contexto_seguro`) — não derruba a identificação de imagem.
      > `# MVP:` a busca usa `conversation_id`/`user_email` sem autenticação
      > forte, mesmo nível de confiança já aceito pelo fluxo de conversão.
      > Testes em `tests/test_chat_conversao_reserva.py`
      > (`test_chat_api_endpoint_comprovante_imagem_sem_legenda_com_reserva_pendente`,
      > `test_chat_api_endpoint_imagem_sem_legenda_com_reserva_pendente_mas_nao_e_comprovante`),
      > verificados contra a versão sem a melhoria antes do fix.
- [x] Separar fluxo/prompts por domínio: Vendas, Suporte Técnico, Atendimento
      ao Usuário, Agendamento de Visita — `app.router.playbooks` (prompt de
      sistema por domínio), anteposto pelo orchestrator em `_build_prompt`
      (com ou sem RAG); `fora_escopo` sem playbook. Decisão registrada em
      `docs/ARCHITECTURE.md` §5; testes em `tests/test_playbooks.py` e
      `tests/test_orchestrator.py`
- [x] Escrever playbooks iniciais de atendimento para Suporte Técnico e
      Atendimento ao Usuário — `app.router.playbooks` (`_SUPORTE_PLAYBOOK`,
      `_ATENDIMENTO_PLAYBOOK`)
- [x] Escrever playbook de Vendas com oferta proativa de agendamento de
      visita quando a conversa indica intenção de compra e o portfólio de
      produtos é compatível (ver `docs/ARCHITECTURE.md`, linha "Domínios"
      da tabela de escopo) — `_VENDAS_PLAYBOOK`: oferece o agendamento como
      pergunta ao final, sem confirmar/inventar data (a criação real do
      evento é R11, Fase 4)

## Fase 4 — Agendamento via MCP e Monitor de Tom (R8, R11)

> R11 (agendamento via MCP Calendar) implementado como Fase 4A — ver
> `docs/superpowers/specs/2026-09-21-agendamento-mcp-calendar-design.md`.
> R8 (monitor de tom) implementado como Fase 4B (backend) — ver
> `docs/superpowers/specs/2026-09-23-monitor-de-tom-design.md`. Banner
> visual no frontend consumindo o evento `escalonamento` fica para a
> Fase 8 (item próprio do roadmap).

- [x] Implementar cliente MCP para o Google Calendar (trocado em 2026-09-23
      do MCP oficial do Google, em Developer Preview, para um MCP de
      terceiro self-hosted — `calendar-mcp-server` — ver decisão revista em
      `docs/ARCHITECTURE.md` §5)
- [x] Implementar nova intenção de agendamento no roteador (coleta de
      data/hora e dados básicos na conversa)
- [x] Implementar confirmação automática por e-mail após criar o evento
- [x] Implementar tratamento de erro claro para falha de conexão/autenticação
      do MCP do Google Calendar (sugerir nova tentativa ou transferir para
      atendente)
- [x] Implementar classificador leve de sentimento/urgência (heurística +
      LLM leve)
- [x] Implementar alerta e transferência para atendente humano (na Fase 4B era simulada; a fila real veio em 2026-10-05, item abaixo) + log
      dos casos escalonados (evento SSE `escalonamento` + tabela
      `tom_escalonamentos` — banner visual no frontend implementado na Fase 8,
      ver `docs/superpowers/specs/2026-09-23-monitor-de-tom-design.md` §9)
- [x] **Central de Atendimento Humano ao Vivo (Live Agent Takeover / Transbordo)** —
      Implementado o módulo completo de atendimento humano simultâneo conforme especificação
      `docs/superpowers/specs/2026-10-03-atendimento-humano-transbordo-design.md`
      (migração `0021_atendimento_humano_transbordo`, `app.services.atendimento_service`,
      `app.api.admin_atendimento`, pausa da IA em `app.api.chat` quando
      `conversa.status` está em `aguardando_humano`/`em_atendimento_humano`, e UI do
      operador em `/admin/atendimento` com fila e abas de atendimento — achado desta
      revisão de documentação de 2026-10-05: a caixa não tinha sido marcada quando a
      feature foi entregue):
      - Alterações de banco de dados (`conversas.status`, `atendente_id`, `motivo_escalonamento`, `escalado_em`).
      - Endpoints de claim atômico e transmissão de mensagens operador ↔ cliente (`/api/admin/atendimento/*`).
      - Pausa automática do gerador de respostas da IA durante o atendimento humano ativo.
      - Interface do operador no frontend (`/admin/atendimento`) com fila de espera, abas de atendimento e resumo de contexto do cliente.
      > Correção (2026-10-06, três bugs reportados ao vivo na Central de
      > Atendimento): (1) "Assumir Chat" sempre falhava com "Failed to fetch"
      > — a migração `0018` criou `conversas.status` como `VARCHAR(20)`, e a
      > `0021` passou a gravar `"em_atendimento_humano"` (21 caracteres) sem
      > alargar a coluna; todo claim quebrava com
      > `StringDataRightTruncationError` (500 sem corpo/CORS, que o navegador
      > relata como "Failed to fetch") — nova migração `0023` alinha a coluna
      > a `VARCHAR(50)` (o `Mapped[str]` do model já declarava isso, só
      > faltava a migração). (2) O cronômetro da fila mostrava "NaNh NaNm" —
      > `listar_fila_espera`/`listar_meus_chats` nunca incluíam
      > `tempo_espera_segundos` (nem `mensagens_count`/`criada_em`
      > /`atualizada_em`) no dict retornado, então o frontend calculava a
      > partir de `undefined`. (3) Um cliente cadastrado e logado aparecia
      > como "Cliente Visitante" — as mesmas funções (e `obter_detalhes_
      > atendimento`, o painel "Contexto do Cliente") nunca montavam a chave
      > `cliente` que o frontend lê; `item.cliente?.nome` caía sempre no
      > texto fixo. `app.services.atendimento_service` ganhou os três campos
      > que faltavam nas três funções. Testes em
      > `tests/test_atendimento_service.py`. Gap conhecido: a truncagem de
      > `VARCHAR` não é reforçada pelo SQLite usado nos testes unitários —
      > só foi reproduzida chamando o endpoint direto contra o Postgres real;
      > não há teste automatizado que pegaria uma regressão igual no futuro.
      > Correção (2026-10-06, quarto bug — "atendente responde mas a
      > mensagem não aparece no chat do cliente"): dois problemas distintos.
      > (a) `ConversaMensagemOut.papel` (contrato de
      > `GET /api/chat/conversations/{id}`, o endpoint que o widget do
      > cliente usa para reexibir/retomar a conversa) só aceitava
      > `"cliente"`/`"assistente"` — não incluía `"atendente"`. Assim que a
      > conversa tinha uma mensagem do atendente, o endpoint quebrava com
      > `ValidationError` (500), derrubando o histórico inteiro (não só a
      > mensagem dele) para o cliente que reabria/recarregava o chat. (b)
      > mesmo corrigido, nada no `ChatModal` fazia esse endpoint ser
      > reconsultado enquanto o widget já estava aberto — não existe
      > WebSocket/SSE do servidor para empurrar a mensagem do atendente ao
      > cliente; a única sincronização era a busca única ao montar o
      > `ChatWidget` (R9). Fix: `app.api.chat` passa `atendente_nome` e
      > inclui `"atendente"` no `Literal`; o frontend ganhou
      > `fetchConversationSnapshot` (histórico + `status` num só fetch) e o
      > `ChatModal` agora repolla a cada 4s enquanto `status` for
      > `aguardando_humano`/`em_atendimento_humano`, substituindo as
      > mensagens em tela pelas do servidor — e para sozinho quando o
      > atendente encerra/devolve a conversa. A bolha "atendente" (estilo
      > verde dedicado) já existia em `MessageBubble`, nunca tinha sido
      > alimentada. Testes em `tests/test_chat_transbordo_pausa.py`
      > (backend) e `ChatModal.test.tsx`/`chatHistory.test.ts`/
      > `ChatWidget.test.tsx` (frontend).
      > Correção (2026-10-13, "a mensagem de que um humano vai atender some
      > do chat"): o aviso automático ("Sua mensagem foi recebida. Um
      > atendente humano responderá em breve." / "Mensagem recebida por
      > <nome>.") só existia no stream SSE; o polling acima trocava a lista
      > local pelo snapshot do servidor e o aviso desaparecia. Agora
      > `app.api.chat` o grava como mensagem do assistente
      > (`memory.store.gravar_aviso_assistente`, domínio
      > `atendimento_humano`) antes de emiti-lo.
      > Correção (2026-10-07, "a página de atendente fica com scroll
      > sempre para baixo"): o `useEffect` de scroll-to-bottom em
      > `MeusChatsTabs` (painel do atendente) e o polling recém-adicionado
      > acima em `ChatModal` (painel do cliente) tinham o mesmo problema —
      > `detalhes`/`fetchConversationSnapshot` são repollados a cada
      > 3s/4s e cada busca traz um array de mensagens novo (nova
      > referência) mesmo sem mensagem nova de fato; usar esse array
      > inteiro como dependência/gatilho disparava `scrollIntoView` (ou
      > `replaceMessages`, que o disparava por tabela) a cada poll,
      > prendendo a tela sempre no fundo e impedindo rolar para cima para
      > reler o histórico. `MeusChatsTabs` passou a depender de
      > `detalhes?.mensagens.length`; o polling do `ChatModal` só chama
      > `replaceMessages` quando a contagem de mensagens muda. Testes
      > novos em `AdminAtendimentoPage.test.tsx` e `ChatModal.test.tsx`
      > (ambos verificados contra a versão com o bug antes do fix, para
      > confirmar que pegam a regressão).
      > Correção (2026-10-07, "quando o atendente responde não chega no
      > chat, só se o cliente mandar outra mensagem"): o polling do
      > `ChatModal` (achado acima) só *começava* quando
      > `humanAttendanceStatus` já estava verdadeiro — e isso só acontecia
      > via evento SSE `status` (que só chega numa resposta a uma mensagem
      > DO CLIENTE) ou na checagem única ao montar o `ChatWidget`. Se o
      > atendente assumisse a conversa com o widget do cliente já aberto e
      > parado (sem o cliente mandar nada), nada nunca ligava o polling — a
      > mensagem do atendente só "chegava" (e só então posicionava a tela
      > corretamente) depois que o cliente mandasse outra mensagem, o que
      > finalmente disparava o `status` e, por tabela, o polling. O
      > polling agora roda sempre que o widget está aberto (não mais só
      > quando já se sabe que está em atendimento humano) — é o próprio
      > polling que detecta a entrada nesse modo. MVP: sem WebSocket/SSE do
      > servidor para esse evento, o custo é uma requisição leve a cada 4s
      > por widget aberto, mesmo em conversas que nunca escalam. Testes
      > atualizados em `ChatModal.test.tsx`.
      > Correção (2026-10-07, "quando o cliente encerra o chat, o chat no
      > atendente não encerra"): em `app/admin/atendimento/page.tsx`, o
      > bloco que deveria limpar `activeChatId`/`detalhes` quando a
      > conversa ativa some de `meusChats` (porque o cliente encerrou, ou
      > ela foi devolvida para a IA) só tinha o comentário da intenção —
      > `if (...) { /* chat foi fechado ou devolvido */ }`, corpo vazio,
      > nunca implementado. `MeusChatsTabs` não olha o `status` da
      > conversa para decidir o que mostrar, então o painel continuava
      > exibindo o histórico e os botões de ação como se a conversa
      > seguisse ativa. Implementado o `setActiveChatId(null)`/
      > `setDetalhes(null)` que o comentário já previa — o painel volta ao
      > estado vazio ("Central de Conversas em Andamento") no poll de 5s
      > seguinte. Teste em `AdminAtendimentoPage.test.tsx` (verificado
      > contra a versão com o bug antes do fix).
      > Melhoria (2026-10-07, a pedido do desenvolvedor): `claim_conversa`
      > agora grava automaticamente, como mensagem do próprio atendente
      > (`papel="atendente"`, `atendente_nome` do atendente que assumiu),
      > o aviso "Um atendente irá atendê-lo agora." assim que o claim
      > sucede — chega ao cliente pelo mesmo polling do `ChatModal` (achado
      > acima), sem esperar o atendente digitar a primeira linha. Não
      > duplica no claim perdido de uma corrida (só grava dentro do `if
      > sucesso`). Testes em `test_atendimento_service.py` e
      > `test_admin_atendimento_api.py`.
      > Melhoria (2026-10-07, a pedido do desenvolvedor): mesmo padrão para
      > `devolver_para_ia` ("Redirecionado para atendente virtual",
      > atendente_nome lido antes de ser limpo) e `finalizar_atendimento`
      > ("O Atendente encerrou o atendimento."). Como as duas ações tiram a
      > conversa do status humano no mesmo instante em que a mensagem é
      > gravada, o guard de replace do polling do `ChatModal` (achado
      > acima) precisou de um ajuste — ele só substituía mensagens quando
      > `novoStatus` (o status pós-poll) era humano; no tick em que a
      > transição acontece, `novoStatus` já vem `null`, então a mensagem de
      > despedida nunca era entregue ao vivo (só reapareceria num reload).
      > Passou a considerar `novoStatus || statusAnterior`, cobrindo esse
      > tick de transição sem voltar a interferir numa conversa normal de
      > IA nos ticks seguintes. Testes em `test_atendimento_service.py` e
      > `ChatModal.test.tsx` (verificados contra a versão sem o ajuste,
      > para confirmar que pegam a regressão).

## Fase 5 — MCP B2B Provido pela Empresa (R12)

- [x] Modelar o backend único de dados (catálogo, estoque, preços, manuais)
      reaproveitado tanto pelo RAG quanto pelo servidor MCP
- [x] Implementar servidor MCP interno expondo os 4 recursos de leitura
      (catálogo, estoque, tabela de preços, manuais) — `app.mcp_server.b2b`,
      rodando como processo próprio (`scripts/run_mcp_b2b_server.py`, porta
      `MCP_B2B_PORT`/8100), ver decisão registrada em `docs/ARCHITECTURE.md`
      §5
- [x] Implementar as 4 ferramentas do MCP B2B: validação de compatibilidade,
      consulta de frete e prazos, cotação automática, reserva/pedido —
      `@server.tool(...)` em `app.mcp_server.b2b`, sobre as tabelas novas
      `produto_compatibilidades`/`pedidos`/`pedido_itens` (migração `0009`)
      e a lógica de preço/desconto em `app.db.catalog`, ver decisão
      registrada em `docs/ARCHITECTURE.md` §5
- [x] Integrar o Roteador/Orquestrador como "mais um integrador" do MCP B2B
      para intenções de Vendas (cotação, compatibilidade, estoque) — novo módulo
      `app.router.sales_catalog` (`SalesCatalogClient`, two-stage resolution:
      candidates por SQL + LLM choice), desambiguação por LLM necessária por
      catálogo ~1000 produtos (spec §2), chamada direta a `app.db.catalog` no mesmo
      processo (spec §4). Injeção de dependência em `main.py` + `chat.py`
      (+ `test_chat_api.py`/`test_main_app.py`). Ver decisão registrada em
      `docs/ARCHITECTURE.md` §5 e
      `docs/superpowers/specs/2026-09-24-orquestrador-mcp-b2b-vendas-design.md`.
- [x] Corrigir consulta genérica por categoria em Vendas (bug relatado
      2026-09-26): "tem geradores no estoque?" respondia "não tenho
      informações" porque o fluxo só resolvia produto único
      (`llm_sem_produto`), enquanto a busca por modelo específico funcionava.
      `VendaSlots.categoria` + `SalesCatalogClient.listar_categorias`/
      `consultar_categoria` + `DadosCatalogoCategoria` listam os produtos da
      categoria com estoque; `_DOMAIN_KEYWORDS["vendas"]` ganhou
      `"estoque"`/`"disponível"` para a heurística concordar com o
      `DOMAIN_CRITERIA`. Testes em `tests/test_sales_catalog.py` e
      `tests/test_orchestrator.py`. Ver decisão em `docs/ARCHITECTURE.md` §5
      (2026-09-26) e a spec §11.
- [x] Corrigir viés de categoria e adicionar listagem completa do catálogo em
      Vendas (bug relatado 2026-09-29): "você poderia me fornecer os
      produtos em estoque disponíveis?" (sem produto nem categoria)
      respondia só sobre "geradores" — o few-shot do prompt de extração
      citava essa categoria como único exemplo, e mesmo sem o viés a
      pergunta genérica não tinha para onde ir (`_consultar_vendas` cortava
      antes do LLM quando a busca por palavra-chave não achava candidato).
      Few-shot trocado por um placeholder genérico; `VendaSlots.listar_tudo`
      + `SalesCatalogClient.listar_todos_produtos()` (reaproveitando
      `DadosCatalogoCategoria` com `categoria=None`) listam o catálogo
      inteiro quando nem produto nem categoria são citados; orquestrador
      sempre chama a extração por LLM mesmo com `candidatos` vazio. Testes
      em `tests/test_sales_catalog.py` e `tests/test_orchestrator.py`. Ver
      decisão em `docs/ARCHITECTURE.md` §5 (2026-09-29).
- [x] Substituir o script manual de ingestão do catálogo no RAG por
      sincronização automática (correção de 2026-09-29): o conector BD→RAG
      (R4, Fase 2) só alimentava o Qdrant via
      `backend/scripts/ingest_db_table.py`, rodado uma única vez sobre o
      catálogo fixture original e nunca mais desde então — o RAG textual de
      Vendas ficava desatualizado em relação ao catálogo real. Novo módulo
      `app.rag.product_sync` (`sync_produto_no_rag`/`remover_produto_do_rag`)
      chamado pelas rotas de CRUD de produtos (`app.api.admin_products`:
      criar, editar, excluir, estoque, desconto por volume, confirmação de
      lote do extrator) — cada produto vira um documento próprio
      (`produto_{id}.txt`) na collection ativa, reingerido (delete+ingest)
      a cada mudança. Testes em `tests/test_product_sync.py`. Ver decisão em
      `docs/ARCHITECTURE.md` §5 (2026-09-29).
- [x] Corrigir estoque por centro de distribuição respondido errado em
      Vendas (bug relatado 2026-09-29): perguntar pelo estoque de um CD
      específico ou "por centro de distribuição" respondia com o total
      somado entre todos os CDs — o bloco do chat (`DadosCatalogoVendas`) só
      levava `estoque_total`, nunca o detalhamento por CD (que já era
      buscado internamente só para somar). `DadosCatalogoVendas.estoque_por_cd`
      (schema novo `EstoqueCentroDistribuicao`) leva o detalhamento para o
      bloco do prompt, com instrução explícita para o LLM preferi-lo quando
      perguntado por CD. Testes em `tests/test_sales_catalog.py` e
      `tests/test_orchestrator.py`. Ver decisão em `docs/ARCHITECTURE.md` §5
      (2026-09-29).
- [x] ~~Garantir e documentar que autenticação por parceiro e exposição
      pública **não** fazem parte do MVP~~ — **revisto em 2026-09-25**: o
      revendedor está fora da rede local, então o MCP B2B precisa de
      exposição pública. Substituído pelo item abaixo. Deste item ficou o
      padrão `MCP_B2B_HOST=127.0.0.1`: o acesso externo passa pelo proxy
      HTTPS, nunca direto na porta 8100.
- [x] Expor o MCP B2B publicamente com chave por parceiro — DuckDNS +
      Caddy (HTTPS, porta 8443) na frente do servidor em `127.0.0.1:8100`;
      `Authorization: Bearer <chave>` verificado pelo `TokenVerifier` do SDK
      (`MCP_B2B_PARTNER_KEYS`, várias chaves com nome); servidor não sobe
      sem chave; log `mcp_b2b_ferramenta` com o parceiro de cada chamada.
      Código e testes em `app.mcp_server.auth`, `tests/test_mcp_b2b_auth.py`,
      `infra/caddy/` e suíte `mcp_b2b`. Validado na máquina real em
      2026-09-25 (`testes_locais/20260925-1208-mcp_b2b.md`, 6/6): 401 sem
      chave e com chave errada, sessão MCP completa com a chave, porta 8100
      fechada para a rede, HTTPS do Caddy e a URL pública DuckDNS
      respondendo (o roteador tem NAT loopback, então o caminho pelo
      roteador foi testado de dentro da rede).
      Ver decisão em `docs/ARCHITECTURE.md` §6
- [x] Cliente independente de demonstração do MCP B2B (`cliente-b2b/`),
      projeto Python + Streamlit desacoplado do `backend/` — `src/client.py`
      (`B2BMCPClient`, sessão assíncrona via SDK `mcp`) consome os recursos
      (`catalogo://produtos[/{id}]`, `estoque://produtos/{id}`,
      `precos://produtos/{id}`, `manuais://busca/{domain}?query=`) e as 4
      ferramentas do servidor real; `src/app.py` é o Portal do Parceiro com
      abas de catálogo/recursos, cotação, frete, compatibilidade e emissão
      de pedido, com Modo Desenvolvedor para inspecionar o JSON-RPC bruto.
      `# MVP: reservar_pedido aplica um único centro de distribuição a todo
      o carrinho (a ferramenta exige um por item; o cliente não modela
      split de pedido entre centros)`. Testes em `tests/test_client.py`
      (mocks da `ClientSession`) e `tests/test_app_helpers.py`. Spec em
      `docs/superpowers/specs/2026-09-29-cliente-mcp-b2b-design.md` — nota:
      a primeira implementação (client.py) assumiu URIs/parâmetros
      genéricos divergentes do servidor real (`app.mcp_server.b2b`); corrigido
      nesta entrega para usar os nomes/formatos efetivos (ver
      `docs/ARCHITECTURE.md` §6). Validado ao vivo contra o servidor real
      (2026-09-30, infra local: Postgres/Qdrant no ar, `scripts/run_mcp_b2b_server.py`
      em `127.0.0.1:8100`): todos os 4 recursos e as 4 ferramentas
      responderam corretamente. O teste ao vivo revelou que o SDK `mcp`
      embrulha um 401 num `MCPError` JSON-RPC genérico sem o código HTTP
      (mesma limitação documentada em `scripts/cliente_mcp_b2b.py`), então a
      detecção de chave recusada por *string matching* na mensagem da
      exceção (que passava nos testes com mocks) nunca disparava contra o
      servidor real — corrigido com um preflight HTTP cru antes de abrir a
      sessão MCP (`B2BMCPClient._verificar_autenticacao`), mesma técnica do
      script de referência. `reservar_pedido` também validado ao vivo (baixa
      real de estoque conferida antes/depois: CD-SP 12 → 11 após reservar 1
      unidade do produto 1).
- [x] Ampliar o acesso do parceiro B2B à busca de manuais (correção de
      2026-09-30, a pedido explícito do desenvolvedor): o parceiro deve
      acessar todo o conteúdo do RAG principal e do específico do canal
      B2B — só o cliente final (chat público) não deve ver documentos
      exclusivos do B2B. Antes, `manuais_busca` buscava só em collections
      `purpose="mcp_b2b"` (isolamento nos dois sentidos, decisão de
      2026-09-21/24). Agora `b2b_collections` em `app.mcp_server.b2b`
      inclui `purpose="mcp_b2b"` **e** a collection `purpose="chat"` ativa;
      o caminho inverso (chat público nunca busca `purpose="mcp_b2b"`)
      continua vedado, inalterado. Testes atualizados em
      `tests/test_mcp_b2b_server.py`; validado ao vivo contra `docs_texto`
      (collection ativa de produção) com resultados reais do RAG principal
      aparecendo na busca do parceiro. Ver decisão em
      `docs/ARCHITECTURE.md` §5 (2026-09-30).
- [x] Modo admin do chat sobre o RAG completo (2026-09-30, a pedido
      explícito do desenvolvedor): o Admin quer usar o próprio widget de
      chat (não só o playground de `/admin/ingestao`) para pesquisar seus
      documentos exclusivos, que ninguém mais deve acessar. Nova finalidade
      de collection `purpose="admin"` (ao lado de `chat`/`mcp_b2b`);
      `activate_collection`/`ActiveCollectionRagClient.search` generalizados
      de `purpose == "mcp_b2b"` para `purpose != "chat"`. Detecção do Admin
      no chat exige mais que `ChatMessageRequest.user_email` (livre, nunca
      validado) — novo `ChatMessageRequest.auth_token`, verificado no
      servidor por `app.api.auth.verificar_admin_por_token` (token de
      `/login` de fato emitido, perfil recalculado no servidor, nunca aceito
      do requisitante). Novo `AdminAllCollectionsRagClient`
      (`app.rag.admin_all_collections_client`) busca a collection `chat`
      ativa + toda `mcp_b2b` + toda `admin`; `app.api.chat.send_message`
      troca para ele quando `_verificar_modo_admin_seguro` confirma o token
      (falha *fechada* para "sem modo admin" em qualquer erro, ao contrário
      das demais funções `_..._seguro`). Lógica de busca paralela em N
      collections extraída para `app.rag.multi_collection_search`,
      reaproveitada por `manuais_busca` (MCP B2B) e pelo novo cliente admin.
      Seletor "Finalidade" do `/admin/ingestao` ganhou a opção "Exclusiva do
      Admin"; badges/bloqueio de ativação em `CollectionsTable`
      generalizados. Testes: `tests/test_auth_admin_token.py`,
      `tests/test_rag_admin_all_collections_client.py`, casos novos em
      `test_rag_active_collection_client.py`/`test_rag_collections_registry.py`
      (purpose=admin) e em `test_chat_api.py` (confirma a troca de cliente
      RAG com `auth_token` de admin e que `user_email` sozinho, mesmo
      `admin@...`, não troca); frontend com testes em
      `CollectionFormModal.test.tsx`/`CollectionsTable.test.tsx`. Ver decisão
      em `docs/ARCHITECTURE.md` §6 (2026-09-30) e
      `docs/Manuais/HOWTO_ADMINISTRADOR.md`.
      **Correção (2026-10-03):** criar collection com "Exclusiva do Admin"
      pelo `/admin/ingestao` falhava com `422 Input should be 'chat' or
      'mcp_b2b'` — `CollectionPurpose` (`app.models.rag`) não tinha sido
      atualizado para incluir `"admin"` junto com o resto da entrega (gap
      entre sessões concorrentes no mesmo repositório). Regressão coberta em
      `test_criar_collection_admin_expoe_purpose_na_resposta`
      (`test_rag_collections_api.py`).

## Fase 6 — Memória e Classificação do Usuário (R9, R10)

Decisões de 2026-09-25 em `docs/ARCHITECTURE.md` §5 ("Fase 6, memória da
conversa e classificação do usuário").

- [x] Implementar persistência da conversa por ID único — tabelas
      `conversas`/`conversa_mensagens` no Postgres (mensagens do cliente e
      do assistente), gravadas antes do evento `done`. Implementado
      (`app.memory.store`, migração `0010`, `app.api.chat`). Validado no
      Postgres real (`testes_locais/20260925-1243-memoria.md`, R1)
- [x] Implementar resumo automático periódico da conversa (não só ao final)
      — a cada 6 mensagens, em segundo plano, com o resumo no prompt.
      Implementado (`app.memory.resumo`, `_build_prompt`). Validado com o
      LLM local (R2: resumo em 2 s, usado na resposta seguinte)
- [x] Retomar a conversa no widget — `GET /api/chat/conversations/{id}`
      e carregamento no `ChatWidget` ao montar. Implementado (backend +
      `fetchConversationHistory`/`loadHistory` no frontend). Backend
      validado no teste local (R1, GET da conversa) e retomada conferida no
      navegador (2026-09-25: mensagens voltam após F5). Depois, a pedido do
      desenvolvedor, cada resposta passou a guardar as métricas do `done`
      (coluna `metricas`, migração `0012`), e o painel ⚙️ reaparece igual nas
      mensagens recarregadas
- [x] Implementar heurística inicial de classificação Cliente/Lead/Esporádico
      com base em histórico de compras/perguntas — base de clientes fictícia,
      e-mail captado no momento natural (pós-venda, agendamento), perfil no
      evento `done` e no painel de métricas. Implementado
      (`app.user_profile.classificacao`, migração `0011` com 3 clientes
      fictícios, pedido de e-mail no pós-venda em `_build_prompt`,
      `MessageBubble`). Validado no teste local (R3 a R9: pedido de e-mail
      no pós-venda, cliente, esporádico x2, lead, não classificado, e-mail
      lembrado)
- [x] Mensagem de boas-vindas ao abrir o chat com a conversa vazia, com
      convite opcional para informar o e-mail junto com a pergunta (R10) —
      bolha só de interface (`WELCOME_MESSAGE` em `ChatModal.tsx`), pedido do
      desenvolvedor em 2026-09-25
- [x] E-mail guardado na chegada da mensagem (não se perde se o LLM falhar)
      e mensagem só com o e-mail respondida sem LLM (`resposta_fixa`, sem
      revelar se há cadastro) — correções do teste local de 2026-09-25 (R6/R9
      falharam com 429 do OpenRouter)
- [x] Botão "limpar conversa" no chat — apaga as mensagens e zera resumo e
      perfil da conversa (`DELETE /api/chat/conversations/{id}`,
      `limpar_conversa`); o prompt do resumo deixou de citar "geradores"
      (commit `4ec4888`, 2026-09-27; registrado na revisão de 2026-09-28).
      `# MVP: o e-mail da conversa é mantido`
- [x] Contexto da mensagem de acompanhamento depois da identificação por
      imagem (R9, correção de 2026-09-27, `docs/ARCHITECTURE.md` §5 item 4b)
      — a troca da imagem é gravada na memória, o prompt leva a última troca
      e, em referências como "o produto acima", a busca e o filtro do RAG
      usam a última resposta. Implementado (`carregar_contexto.ultima_troca`,
      `_buscar_documentos_rag`, `_build_prompt`, `app.api.chat`) e testado
      com fakes e conferido no navegador em 2026-09-28 (imagem → "possui
      detalhes do produto acima?" continuou no mesmo produto)
- [x] Descrição comercial e especificações técnicas no bloco do catálogo
      (R12, correção de 2026-09-27, `docs/ARCHITECTURE.md`, decisão
      "Orquestrador como integrador do MCP B2B em Vendas", item 6) — pedindo
      detalhes, o bloco só tinha estoque e cotação e o LLM respondia sobre
      preço e estoque. Agora leva descrição, ficha técnica, dimensões e peso
      (truncados), manda responder o que foi perguntado, e a busca de
      candidatos usa a última resposta em "o produto acima". Validado no
      teste local (`testes_locais/20260927-2100-vendas.md`, V11/V12)
- [x] Identificação por imagem com os detalhes do cadastro (R6/R12, decisão
      de 2026-09-27, `docs/ARCHITECTURE.md` §4, passo 4) — produto é dado do
      banco e PDFs ficam para manuais: achado o produto (`produto_id` da foto
      ou nome casando com um único produto), a resposta traz a ficha do banco
      (descrição, especificações técnicas, dimensões, peso) com o nome do
      cadastro; sem produto no banco, cai no RAG como antes. Testado com
      fakes e conferido no navegador em 2026-09-28
- [x] Produto achado no banco não escala para o externo por RAG vazio
      (correção de 2026-09-28, mesmo item 6 da decisão do orquestrador) — a
      pergunta seguinte à imagem acertou o produto, mas foi para o externo
      (`rag_vazio`) porque nenhum PDF falava dele. Testado com fakes e
      conferido no navegador em 2026-09-28 (resposta no local)
- [x] Pergunta curta depois da imagem ("possui detalhes?", sem "acima" ou
      "esse") — a busca no catálogo passa a usar sempre a última resposta
      como complemento do histórico, e os classificadores LLM a recebem no
      contexto (correção de 2026-09-28; no navegador caía em `fora_escopo`
      e ia para o externo, que deu 429). Testado com fakes e conferido no
      navegador em 2026-09-28

## Fase 7 — Frontend: Site Institucional, Produtos e Pedidos (ver `docs/FRONTEND.md`)

- [x] Criar o projeto Next.js (TypeScript) em `frontend/` conforme
      `docs/FRONTEND.md` §5 — scaffold com App Router, Tailwind CSS, ESLint +
      Prettier, Vitest + Testing Library; pastas `app/`, `components/`,
      `lib/`, `public/`, `tests/` populadas (não recriadas)
- [x] Implementar Home institucional e Contato — `app/page.tsx` e
      `app/contato/page.tsx` com conteúdo estático real (institucional/dados
      de contato fictícios); sem chamada de API (não há dados dinâmicos
      previstos para essas páginas no MVP). Revisado em 2026-09-29: conteúdo
      já completo, sem placeholders — apenas o status estava desatualizado
- [x] Implementar listagem e detalhe de produtos (`/produtos`), consumindo a
      API do backend — listagem pronta (commit `7b53dd1`, 2026-09-27):
      `GET /api/products` paginado (12 por página), filtro por categoria e
      busca, produtos em ordem alfabética por categoria e nome, cards com
      carrossel de imagens e zoom (`ProductCard`, `ImageZoomModal`). Detalhe
      implementado em `app/produtos/[id]/page.tsx` consumindo
      `GET /api/products/{id}`, com galeria de fotos, zoom, ficha técnica,
      especificações, medidas/peso, tabela de estoque por CD, descontos por
      volume e botões para comprar e cotar no chat.
- [x] Implementar autenticação simplificada (login/cadastro) e página de
      perfil — endpoints `POST /api/auth/login` e `GET /api/auth/me`, persistência
      Zustand `useAuthStore`, página `/conta/login` com contas simuladas
      (Ana Recorrente, Bruno Único, Carla Antiga) e senha mock 12345, página
      `/conta/perfil` com detalhes de relacionamento e pedidos, integração de
      e-mail ao Chat e aos fluxos de pedidos. Ampliado em 2026-09-29 (R10):
      cadastro próprio (`POST /api/auth/register`, página `/conta/cadastro`)
      e perfil Administrador (e-mail `admin@example.com`/`admin@*`,
      `GET /api/auth/users` lista todos os usuários) — menu ⚙️ passa a
      aparecer só para Admins, com atalhos "Gerenciar Usuários"
      (`/admin/usuarios`, com link "Ver Pedidos" por usuário) e "Criar Nova
      Conta"; `/pedidos/historico?email=...` ganha modo de inspeção
      administrativa. Ver decisão em `docs/ARCHITECTURE.md` §5 (2026-09-29).
- [x] Implementar fluxo de pedidos (carrinho/checkout), cotação B2B e histórico de pedidos
      — API REST no backend (`POST/GET /api/orders`, `POST /api/orders/quote`,
      `POST /api/orders/freight`, migração `0014`), store Zustand `useCartStore`,
      página `/pedidos` com carrinho interativo, cálculo de frete por CEP,
      simulador de descontos por volume B2B e página `/pedidos/historico`
      consumindo a API.
- [x] Implementar página de Suporte/Central de Ajuda (esse conteúdo também é
      alvo do crawler do RAG, R4) — `app/suporte/page.tsx` com FAQ estático
      real (sem API; conteúdo fica pronto para o crawler indexar na Fase 2/3)
- [x] Implementar gestão e página de Agendamentos (R11, Fase 7) — modelo de dados e migração Alembic `0015` (`agendamentos` com status, origem, datas e vínculos com Google Calendar e chat); extensão do cliente MCP do Google Calendar (`delete_event`, `list_events`, retorno de `google_event_id`); persistência automática no Postgres ao confirmar visita no Chat; endpoints REST da API em `/api/agendamentos` (`/meus`, `/{id}/cancelar`, `/admin`, `/admin/manual`, `/admin/google-events`); página do cliente `/agendamentos` com listagem própria, cancelamento sincronizado com o Google e CTA para o chat; painel administrativo em `/admin/agendamentos` com abas (sistema por usuário com filtros e consulta à agenda corporativa do Google Calendar em tempo real via MCP), modal de agendamento manual com checagem de conflitos e atalho no menu de engrenagem (`AdminGearMenu`).
      Ampliado em 2026-09-29 (R11): eventos criados pelo sistema passam a ser
      marcados (`[Sistema]`/`[origem:sistema]`) e a checagem de disponibilidade
      e a aba "Consulta em Tempo Real" passam a considerar só esses eventos,
      não qualquer compromisso da agenda; duração padrão da visita sobe de 30
      para 60 minutos (`DURACAO_VISITA`), com campo `duracao_minutos`
      configurável no agendamento manual do admin; botões "Agendar Visita
      pelo Chat" passam a pré-preencher a mensagem com os dados do usuário
      logado (`useChatStore.openVisitChat`). Ver decisão em
      `docs/ARCHITECTURE.md` §5 (2026-09-29).
- [x] Implementar página administrativa de ingestão de documentos
      (`/admin/ingestao`, fora do menu principal; link discreto no rodapé,
      `components/layout/Footer.tsx`) consumindo `POST /api/rag/documents` —
      decisão registrada em `docs/ARCHITECTURE.md` §5 e `docs/FRONTEND.md` §8

## Fase 8 — Frontend: Widget de Chat (ver `docs/FRONTEND.md` §3)

- [x] Implementar botão flutuante + modal de chat (`ChatWidget`,
      `ChatModal`), presente em todas as rotas — `components/chat/ChatWidget.tsx`,
      `components/chat/ChatModal.tsx`, incluído em `app/layout.tsx`. Era
      `ChatPanel.tsx` (painel fixo) originalmente; migrado para modal
      (`components/ui/Modal.tsx`, Radix Dialog) sem mudar a lógica de
      envio/áudio/métricas, só a apresentação — ver `docs/FRONTEND.md` §3
- [x] Implementar envio de texto e exibição do streaming de resposta (SSE) —
      `POST /api/chat/messages` devolve `text/event-stream` (`app/api/chat.py`),
      com evento `status` avisando cold-start do modelo local
      (`OllamaClient.is_model_ready`, `GET /api/ps`) antes de gerar. Frontend:
      `lib/api/chat.ts` reescrito para consumir o stream SSE via parser manual
      de blocos `event:`/`data:` e devolver `Promise<void>`, entregando a
      resposta incrementalmente por callbacks (`onConversationId`/
      `onTranscription`/`onStatus`/`onToken`/`onDone`/`onError`) em vez de
      `response.json()`. `ChatModal.tsx` adaptado para usar essa nova assinatura,
      exibindo o texto token a token na UI com indicador visual de status —
      decisão registrada em `docs/ARCHITECTURE.md` §5. Fix 2026-09-18: com
      `ROUTER_COMPLEXITY_STRATEGY=llm`, o check de `is_model_ready()` também
      passou a rodar antes da classificação (não só antes de
      `generate_stream`) — a classificação de mensagem ambígua chama o
      modelo local e, no Ollama real, é essa chamada que paga o cold-start;
      sem o check ali, o evento `status` nunca era emitido, mesmo a espera
      real tendo ocorrido (`backend/src/app/router/orchestrator.py`, ver
      `docs/FRONTEND.md` §4)
- [x] Implementar upload de imagem (`ImageUploader`) e gravação de áudio
      (`AudioRecorder`) — gravação de áudio:
      `components/chat/AudioRecorder.tsx` (toggle, indicador visual de
      gravação, tratamento de permissão negada e de navegador sem suporte),
      integrado ao `ChatModal` (envio automático ao parar, bolha do usuário
      populada com `transcribed_message`, retry reenvia o mesmo áudio).
      Imagem: `components/chat/ImageUploader.tsx` no `ChatModal` (commit
      `40c7fbc`, R6), e desde 2026-09-27 também arrastar e soltar imagem ou
      áudio sobre o chat (commit `a435ccd`; registrado na revisão de
      2026-09-28). Identificação por imagem conferida no navegador em
      2026-09-28
- [x] Implementar persistência do ID de conversa (retomar conversa entre
      sessões/páginas, R9) — `lib/hooks/useChatStore.ts`
      (`getOrCreateConversationId`), persistido em `localStorage`
- [x] Implementar cards ricos: produto, confirmação de agendamento,
      cotação/reserva (2026-09-29). Nota desatualizada corrigida antes de
      implementar: o texto original dizia depender de R6/R11/R12 no backend
      "ainda não implementados" — as três dependências já tinham sido
      entregues (busca por imagem CLIP na Fase 3, agendamento via MCP
      Calendar na Fase 4A/7, integração MCP B2B em Vendas na Fase 5).
      Backend: `app.models.chat.ChatCard` (união discriminada por `tipo` —
      `CardProduto`/`CardCotacao`/`CardAgendamento`), construído em
      `orchestrator._construir_card_vendas` (a partir do mesmo resultado de
      `_consultar_vendas` já usado no bloco de texto) e em
      `_handle_agendamento` (ao confirmar a visita), viajando no campo
      opcional `card` do evento SSE `done`. Frontend:
      `components/chat/cards/{ProductCard,QuoteCard,AppointmentCard,ChatCard}.tsx`
      (dispatcher por `card.tipo`), renderizado em `MessageBubble` logo
      abaixo do texto da resposta. `# MVP: só produto único vira card —
      DadosCatalogoCategoria (listagem por categoria/catálogo completo,
      correção de 2026-09-29) ainda não tem card próprio`. Testes em
      `tests/test_orchestrator.py`, `tests/test_sales_catalog.py`,
      `tests/test_chat_api.py` (backend) e
      `tests/components/Chat{ProductCard,QuoteCard,AppointmentCard}.test.tsx`
      + `MessageBubble.test.tsx` (frontend). Ver decisão em
      `docs/ARCHITECTURE.md` §5.
- [x] Implementar indicador de domínio identificado pelo roteador
      (opcional, útil para a demonstração ao orientador) — rótulo discreto em
      `components/chat/MessageBubble.tsx`
- [x] Implementar indicador visual de origem do modelo (local x externo) —
      bolha do assistente em azul quando `backend_used` retornado pela API é
      `"externo"`, mesmo arquivo (`MessageBubble.tsx`)
- [x] Implementar banner de transferência para atendente humano (monitor de
      tom, R8) — componente `components/chat/EscalonamentoBanner.tsx`,
      integrado ao `ChatModal.tsx`, consumindo o evento SSE `escalonamento`
      emitido pelo backend (`backend/src/app/api/chat.py`). Exibe aviso
      contextual de atendimento humano prioritário com motivo (`urgencia` vs.
      `insatisfacao`), badge explicativo de "Alerta de Tom" e botão para
      dispensar o aviso (`onDismiss`). Suportado tanto no fluxo de mensagem de
      texto quanto no envio de áudio via callback `onEscalonamento` em
      `lib/api/chat.ts`.
- [x] Implementar estados de erro (ex.: falha do MCP do Google Calendar) com
      opção de tentar novamente — versão inicial cobre erro de rede/503 do
      próprio `POST /api/chat/messages` (`ChatModal`, bolha de erro com botão
      "Tentar novamente", sem retry automático); o caso específico de falha
      do MCP do Google Calendar será coberto quando R11 existir no backend

## Extra fora do MVP — Telemetria de Inferência no Chat

> Pedido explícito do usuário, fora do escopo original do MVP (ver
> `docs/ARCHITECTURE.md` §5).

- [x] **Telemetria por mensagem** — `POST /api/chat/messages` devolve
      modelo usado, tokens de entrada/saída, latência, TTFT, TPS, custo
      estimado e métricas de RAG (tempo/qtd./score médio); `ChatModal`
      mostra um painel com essas métricas e permite exportar a conversa em
      CSV/JSON (`frontend/lib/utils/exportMetrics.ts`) — pensado para
      alimentar a avaliação experimental da Fase 10, não como feature de
      produto. TTFT só é preenchido para o backend local (ver
      `docs/ARCHITECTURE.md` §5).
- [x] **Fonte por chunk na telemetria de RAG** — `rag_chunks` (fonte/arquivo
      + score de cada chunk usado no contexto) adicionado ao payload de
      `rag_avg_score`/`rag_chunks_count` já existente; exibido no painel do
      `ChatModal` (seção "Fontes" do bloco RAG) e no export CSV/JSON. Hoje a
      busca RAG só recupera de arquivos ingeridos — sem fonte de internet
      (ver `docs/ARCHITECTURE.md` §5).
- [x] **Painel de métricas por mensagem escondido por padrão** — o painel de
      telemetria (antes sempre visível abaixo de cada resposta) passou a
      ficar escondido por padrão; uma engrenagem pequena (⚙️, mesmo tamanho
      de fonte do rótulo de domínio) ao lado do rótulo de domínio no topo da
      bolha alterna a exibição (`MessageBubble.tsx`, `showDetails`). Não
      afeta o export CSV/JSON do `ChatModal`, que continua agregando a
      telemetria de todas as mensagens independente do painel estar aberto.
      > Correção (2026-10-08, bug relatado: "o CSV e JSON de telemetria não
      > registra todos os valores nem todas as mensagens"): dois problemas
      > distintos. (1) `exportMetricsToJson`/`exportMetricsToCsv`
      > (`frontend/lib/utils/exportMetrics.ts`) filtravam
      > `.filter(m => m.role === "assistant")` — mensagens do cliente e do
      > atendente humano nunca apareciam em nenhum dos dois formatos, e o
      > texto da própria mensagem nunca era exportado (só `text_length`).
      > Removido o filtro (agora exporta `role` e `text` de toda mensagem;
      > campos de métrica saem `null`/vazios para papéis sem métrica, como
      > esperado) — o CSV ganhou escape RFC 4180 (`escaparCampoCsv`), antes
      > inexistente, necessário agora que texto livre do cliente pode conter
      > vírgulas/aspas. (2) `GET /api/chat/conversations/{id}` (fonte dos
      > dados do `ChatModal`, incluindo o export) chamava
      > `app.memory.store.listar_mensagens` sem `limite` explícito, caindo
      > no default de 50 — qualquer conversa com mais de 25 trocas perdia
      > silenciosamente tudo que fosse mais antigo ao reabrir o chat. Mesma
      > função já aceitava `limite=None` (sem alteração, `.limit(None)` do
      > SQLAlchemy já remove a cláusula) — só faltava `app.api.chat.
      > obter_conversa` pedir explicitamente. A conversa agora existe por
      > completo (histórico e telemetria) até ser limpa pelo cliente
      > (`DELETE /api/chat/conversations/{id}`), não só as últimas 50
      > mensagens. Investigado com `superpowers:systematic-debugging`.
      > Testes novos em `frontend/tests/lib/utils/exportMetrics.test.ts`,
      > `backend/tests/test_memory_store.py`
      > (`test_listar_mensagens_com_limite_none_devolve_tudo`) e
      > `backend/tests/test_chat_api.py`
      > (`test_get_conversa_com_mais_de_50_mensagens_devolve_tudo`),
      > verificados contra a versão com o bug antes do fix.

## Extra fora do MVP — Ledger Unificado de Uso de IA (Origem × Ambiente × Modelo)

> Pedido explícito do usuário (2026-10-08), motivado por não conseguir
> identificar no painel `/admin/metricas` o que foi efetivamente gasto em
> Visão Computacional interna x externa. Investigação revelou um problema
> maior: hoje o uso de IA é rastreado em dois lugares com esquemas
> diferentes (`ConversaMensagem.metricas`, JSON por mensagem de chat, e
> `IngestionCostEvent`, tabela própria da extração de catálogo) e nenhum
> dos dois tem a dimensão "origem" (de onde a chamada partiu). Pelo menos
> três gaps reais de rastreio confirmados por investigação de código: (1)
> `vision_used` é setado incondicionalmente em `app.api.chat`, misturando
> acerto grátis do CLIP interno com chamada paga de visão externa; (2) o
> avaliador de comprovante (`app.services.comprovante_evaluator`) chama
> visão (local ou OpenRouter) mas nunca captura custo em USD, só tokens;
> essa mesma função já é chamada hoje pelo MCP B2B
> (`converter_reserva_venda`), gerando custo real não rastreado em
> nenhum lugar; (3) o classificador/monitor de tom via TypeSafe Jev
> (`OpenRouterClient._perguntar_systemone_jev`, usado por
> `classify_intent_jev`/`classify_tone_jev`) não captura nenhuma métrica
> de uso — nem contagem de chamada — desde que foi implementado.
>
> Decisão de design (brainstorming de 2026-10-08): construir uma tabela
> nova e genérica, com uma função central de registro chamada por todo
> ponto de uso de IA do sistema, em vez de remendar os dois esquemas
> existentes. Dimensões exigidas pelo usuário: `origem` (Chat, B2B, Admin,
> extensível para o que vier a existir), `ambiente` (interno/externo),
> `modelo`/estrutura (CLIP, nome do LLM, Jev, etc.), tokens de
> entrada/saída quando fizer sentido, custo em USD quando existir.
> Decomposto em sub-projetos sequenciais (cada um com seu próprio
> spec → plano → implementação), já que é grande demais para uma spec só:

- [x] **A — Fundação: tabela `ai_usage_events` + função central de
      registro.** Sem mudança de comportamento observável ainda — só a
      infraestrutura que B/C/D vão usar. Spec a escrever em
      `docs/superpowers/specs/`.
- [x] **B — Origem Chat.** Conecta todos os pontos de uso de IA que
      passam por `app.api.chat`/`app.router.orchestrator` à função de A:
      geração de texto local/externo, identificação de produto por imagem
      (CLIP interno x visão externa), comprovante por chat (OCR + visão +
      julgamento), e o classificador/monitor de tom via TypeSafe Jev
      (`classify_intent_jev`/`classify_tone_jev` — hoje sem nenhuma
      métrica capturada).
- [x] **C — Origem B2B.** Conecta o servidor MCP B2B (`converter_reserva_venda`,
      que já chama o mesmo avaliador de comprovante do item B) à função de
      A, com origem `"b2b"` em vez de `"chat"`. Nota: a instrumentação do
      avaliador de comprovante feita na Tarefa 6 do item B tornou
      `origem`/`llm_ambiente` parâmetros obrigatórios do construtor de
      `ComprovanteEvaluator`, forçando toda chamada (inclusive a do MCP
      B2B) a já passar `origem="b2b"` corretamente como efeito colateral.
      Fechamento (2026-10-08): leitura completa de `backend/src/app/
      mcp_server/b2b.py` confirmou que não há nenhum outro ponto de uso de
      IA nesse servidor — `validar_compatibilidade`/`consultar_frete`/
      `cotar`/`reservar_pedido` são regras de banco/aritmética pura, e
      `manuais_busca` usa só um embedder de texto local/gratuito (RAG,
      infraestrutura compartilhada com o chat, não específica do B2B, e
      que o próprio item B nunca instrumentou pelo mesmo motivo). Item
      fechado sem nenhuma tarefa de implementação nova.
- [x] **D — Origem Admin.** Conecta a extração de catálogo por visão
      (`app.catalog_extractor.extractor`) e a geração de gráficos
      dinâmicos via LLM (`app.services.analytics_agent`) à função de A.
      Nota: pelo mesmo motivo do item C, os pontos de comprovante do admin
      (`api/admin_pedidos_conversao.py`) já emitem `origem="admin"`
      corretamente; o escopo restante do item D é extração de catálogo e
      geração de gráficos, não comprovante. A extração por visão migrou de
      `IngestionCostEvent` para `ai_usage_events` sem dual-write (decisão do
      usuário, 2026-10-08), razão pela qual o card "Ingestão & Dados" do
      painel de métricas deixou de receber novos registros desta mudança em
      diante — isto é esperado e será resolvido pelo item E (reconstrução do
      painel).
- [x] **E — Painel.** Nova seção em `/admin/metricas`, estratificada por
      origem × ambiente × modelo, consultando a tabela de A (substituindo
      os cards atuais "Visão Computacional"/"Ingestão & Dados" — resolvido:
      foram substituídos, não mantidos em paralelo — que continuavam
      cobrindo só uma fração do que a tabela nova passou a mostrar).

      Fechamento (2026-10-08): `GET /api/admin/metrics/ai-usage` substituiu
      `/tokens-and-costs`, que foi removido junto com a heurística de nome
      de modelo que inferia "isto é visão?". O painel passou a ter cinco
      seções (origem, ambiente, modelo, operação, diária) e distingue na
      tela custo `null` (não medido, `—`) de `0.0` (grátis, `$0.0000`).
      Descoberta durante o design e corrigida neste item: o classificador
      do crawler (`app.rag.crawler_classifier.classify_page`) era o último
      ponto de uso de IA ainda escrevendo em `IngestionCostEvent` e foi
      migrado para o ledger (`origem="admin"`,
      `operacao="classificacao_crawler"`). Histórico pré-ledger descartado
      sem backfill e `IngestionCostEvent` mantida como tabela morta — ambas
      decisões do dono do projeto. Com isto o plano A→E está completo: o
      ledger registra toda chamada de IA que consome um modelo de
      *geração* (local ou externo) num só lugar — STT, embeddings de texto
      e CLIP, e o resumo periódico de conversa continuam fora dele (ver
      item novo abaixo).

- [x] **Extra — avaliar inclusão de STT/embeddings/resumo periódico no
      ledger.** Resolvido em 2026-10-12: **exclusão documentada como
      definitiva**, nenhum dos pontos foi instrumentado. A fronteira do
      ledger passou a ser explícita — "modelo de geração que possa ter custo
      de API" — registrada em `docs/ARCHITECTURE.md` §6 e no próprio módulo
      `backend/src/app/services/ai_usage.py` (comentário `# MVP:` logo antes
      do `logger`, onde quem ligar um ponto de uso de IA novo vai ler). As
      quatro famílias rodam sempre locais e a custo zero, então incluí-las
      não mudaria nenhum número de custo do painel nem a resposta da Fase 10;
      o único ganho seria volume de chamadas, ao preço de instrumentar 6 call
      sites em caminhos quentes (toda busca RAG e toda ingestão geram
      embeddings). Consequência assumida: `/admin/metricas` conta chamadas de
      geração, não toda inferência da GPU — a latência da Fase 10 é medida
      por fora do ledger, em `backend/eval/`. Corrigida na mesma passagem a
      afirmação do fechamento do item E de que o classificador do crawler era
      o "último ponto de uso de IA fora do ledger" (era o último escrevendo
      na tabela antiga `IngestionCostEvent`). Levantamento original: Revisão de ponta a ponta do item E (2026-10-09) comparou os
      pontos de invocação de IA do sistema contra os 16 call sites de
      `registrar_uso_ia` e achou três famílias ainda fora do ledger, todas
      locais e portanto sem custo de API, mas que o ledger não contabiliza
      em volume de chamadas/tokens:
      - `backend/src/app/memory/resumo.py:79` (`llm_client.generate`, o
        resumo periódico de conversa, disparado por
        `backend/src/app/api/chat.py:134` a cada 6 mensagens).
      - `backend/src/app/api/chat.py:534` (`stt_client.transcribe`, Whisper
        na mesma GPU).
      - `backend/src/app/rag/qdrant_client.py:266,313` e
        `backend/src/app/rag/image_search.py:130,211,227` (embeddings de
        texto e CLIP, a cada ingestão e a cada busca).

      Como são grátis, incluí-las não mudaria a resposta de custo
      interno×externo do painel — o argumento é só precisão de volume de
      chamadas e completude da Fase 10 (avaliação experimental). O
      inventário §1 do spec do item E tratou os 15 pontos então
      levantados como exaustivos; não eram. A decisão entre instrumentar e
      documentar a exclusão ficou pendente até 2026-10-12, quando o dono do
      projeto escolheu documentar — ver o fechamento no início deste item.

- [x] **Bug — a suíte de testes gravava telemetria no Postgres do
      desenvolvedor** (achado e corrigido em 2026-10-12, a partir da
      pergunta "por que o painel mostra modelo interno `desconhecido`?").
      O painel `/admin/metricas` exibia 129 chamadas internas com modelo
      `desconhecido`, tokens vazios e custo zero. Não era uso real: o
      lifespan de `app.main` (`main.py:253-257`) aponta os sessionmakers
      **globais** de `app.services.ai_usage` e
      `app.services.ingestion_metrics` para `settings.postgres_dsn`, então
      todo teste que subia a app de verdade (`with TestClient(app)`) com o
      `.env` real deixava esses globais apontando para o banco do dev — e os
      registros fire-and-forget dos testes seguintes caíam no fallback
      global e gravavam lá, com os dados dos dublês (o
      `_DomainAwareLLMClient` devolve `LLMResponse` sem `model_name` nem
      tokens, que é exatamente a assinatura das linhas no painel). Provas:
      rodar a suíte completa levava o ledger de 133 para 258 linhas; o repro
      mínimo é `pytest tests/test_main_app.py tests/test_integration_domains.py`
      (+12 linhas), enquanto cada arquivo sozinho não grava nada; e o
      `OllamaClient` real, chamado direto, devolve
      `model_name='gemma4:12b-it-q4_K_M'` com tokens — ou seja, produção
      sempre registrou o modelo certo. Correção: duas fixtures `autouse` em
      `backend/tests/conftest.py` — `_isola_banco_de_telemetria` (DSN da
      sessão de testes vira um SQLite de arquivo descartável, com schema, de
      modo que o lifespan continua sendo exercitado de verdade) e
      `_reset_sessionmakers_globais` (zera os dois globais entre testes).
      Depois da correção, a suíte completa (994 testes) não grava **nenhuma**
      linha no Postgres. Regra correspondente registrada em
      `docs/CONVENTIONS.md` (seção Testes). Os 270 eventos acumulados na
      tabela `ai_usage_events` do banco de desenvolvimento são todos lixo de
      teste (133 de 2026-10-08 + 137 das rodadas de diagnóstico de
      2026-10-12); esvaziar a tabela ficou pendente de execução manual pelo
      desenvolvedor — o classificador de permissões do Claude Code bloqueia
      remoção em massa. Backup dos registros antigos foi gerado com
      `pg_dump --data-only --table=ai_usage_events` antes da tentativa.

## Extra fora do MVP — Painel de Ferramentas de Código

> Pedido explícito do dono do projeto em 2026-10-13: "crie na administração
> página para integrar a visualização do Repowise, Graphify e GitNexus".
> **Fora do escopo do MVP** (regra 1 do `CLAUDE.md`): é tela de apoio ao
> desenvolvimento, não parte do assistente multimodal nem de nenhum dos 12
> requisitos funcionais. Implementada por pedido direto, não por iniciativa.

- [x] **Tela `/admin/ferramentas` reunindo Graphify, Repowise e GitNexus.**
      As três mapeiam o mesmo repositório por caminhos diferentes (grafo
      estático por AST; wiki viva com busca semântica; grafo de execução com
      raio de impacto) e cada uma tinha a sua porta e o seu comando. Backend:
      `app.api.admin_ferramentas` com `GET /api/admin/ferramentas` (estado
      das três — artefato existe? servidor responde?) e
      `GET /api/admin/ferramentas/graphify/grafo` (serve o
      `graphify-out/graph.html`, 3 MB, que mora fora de `frontend/public/`).
      Frontend: `frontend/app/admin/ferramentas/page.tsx` com três cartões,
      iframe embutido da selecionada e, para a que estiver indisponível, o
      comando que a gera/sobe no lugar do quadro. Entrada no menu ⚙️.
      Decisões: (1) a sondagem dos servidores é server-side, porque o
      navegador não consegue distinguir "fora do ar" de "CORS" ao bater em
      `localhost:3002`/`:4747`; (2) o iframe do Graphify autentica por
      `?token=`, único caminho possível (iframe não manda cabeçalho
      `Authorization`), reaproveitando o que `require_admin` já aceita;
      (3) servidor fora do ar devolve `200` com `online: false`, não erro —
      é o estado normal, já que o desenvolvedor não deixa os dois rodando.
      O `./g.sh` passou a garantir as três (2026-10-13): gera o grafo do
      Graphify se faltar e sobe Repowise (`--ui-port 3002` fixo, senão ele
      escolhe a primeira porta livre a partir da 3000) e GitNexus (4747) se
      não responderem — mesma política do Ollama, sem derrubar o que já está
      no ar. Correção do mesmo dia: a porta do Repowise é 3002, não a 7339
      que o manual dele anunciava (medido; só 3002 e 4747 escutavam).
- [x] **Botão "Atualizar grafo" na aba do Graphify** (2026-10-15).
      `POST /api/admin/ferramentas/{id}/atualizar` roda
      `graphify update .` ou `gitnexus analyze --index-only` (botão em cada
      aba) na raiz do repo (timeout 300s, uma execução por vez por
      ferramenta) e a tela mostra a saída; testes em
      `backend/tests/test_admin_ferramentas_api.py`.
      Cobertura: 10 testes de backend (`test_admin_ferramentas_api.py`,
      incluindo a sondagem real contra porta fechada) e 7 de frontend
      (`AdminFerramentasPage.test.tsx`). Variáveis novas em `.env.example`:
      `GRAPHIFY_OUT_DIR`, `REPOWISE_WEB_URL`, `GITNEXUS_WEB_URL`.
- [x] **Acesso externo (DuckDNS) ao Repowise e ao GitNexus** (2026-10-15,
      revisto em 2026-10-16). O `localhost` do iframe é o computador de quem
      navega, então de fora da rede as duas UIs precisavam de porta pública
      própria: `infra/caddy/Caddyfile.ferramentas` publica a **3002** →
      Repowise (UI real presa a `127.0.0.1:3012`) e a **4747** → GitNexus
      (UI real em `127.0.0.1:4757`); a tela troca host e porta interna pela
      pública quando o site não é aberto por `localhost`. **Revisão de
      2026-10-16:** o `basic_auth` (usuário `admin`, hash em
      `infra/caddy/caddy.env`) foi **removido** por decisão do dono — a
      senha se perdeu e o quadro embutido, que não manda cabeçalho
      `Authorization`, obrigava a autenticar à parte em nova aba a cada
      abertura. `# MVP: 3002 e 4747 ficam sem proteção nenhuma; só
      encaminhá-las no roteador enquanto a tela estiver em uso de fora da
      rede.` Diagnóstico do mesmo dia, de por que o DuckDNS não alcançava as
      duas: faltavam as regras de entrada do Firewall do Windows para 3002 e
      4747 (só existiam 3001/8000/8443) e o encaminhamento no roteador — o
      Caddy já respondia certo pelo IP da LAN. Comandos em `goup.md`,
      "Acesso Externo"; decisão em `docs/ARCHITECTURE.md`.
- [x] **GitNexus parava em "Start your local server" de fora da rede**
      (2026-10-16). A UI dele é uma SPA com a URL do backend fixa no bundle
      (`http://localhost:4747`) — o `localhost` do navegador, que de fora é a
      máquina de quem acessa. `urlDeVisualizacao`
      (`frontend/lib/api/ferramentas.ts`) passou a acrescentar `?server=` à
      URL do iframe do GitNexus, apontando para a origem de onde a página foi
      servida; a SPA lê esse parâmetro e sobrescreve o endereço. Também
      conserta o caso local, que só funcionava porque `:4747` é a porta do
      Caddy. Cobertura: `frontend/tests/lib/api/ferramentas.test.ts`
      (5 testes novos) e assert atualizado em
      `frontend/tests/components/AdminFerramentasPage.test.tsx`.

## Fase 9 — Integração Ponta a Ponta e Robustez

- [x] Testes de integração cobrindo os quatro domínios de atendimento
      (backend) — `tests/test_integration_domains.py`, através do endpoint
      HTTP real (`chat_router` via `TestClient`, parseando o SSE), não
      chamando `handle_message` direto como `test_orchestrator.py`.
      Diferença para `test_chat_api.py`: lá `calendar_client`/
      `scheduling_config`/`sales_catalog_client` ficam sempre `None` de
      propósito; aqui as quatro dependências externas (LLM local/externo,
      RAG, calendário, catálogo de vendas) são dublês, mas todas ficam
      ligadas, para exercitar o mecanismo que de fato distingue cada
      domínio: Vendas consulta o catálogo e gera card de cotação; Suporte só
      usa RAG (nunca o catálogo); Atendimento injeta o histórico de compras
      do cliente autenticado no prompt; Agendamento roda a máquina de
      estados real (slots → confirmação → criação de evento) em duas
      requisições HTTP sequenciais com o mesmo `conversation_id`. Como
      Vendas e Agendamento fazem uma chamada de extração estruturada (JSON)
      via `generate()` antes da resposta final, a fake de LLM
      (`_DomainAwareLLMClient`) inspeciona um marcador exclusivo de cada
      prompt de extração para devolver o JSON certo, em vez de uma única
      resposta fixa.
- [x] Testes E2E do frontend cobrindo os fluxos críticos: chat (texto,
      imagem, áudio), pedido, login (ver `docs/FRONTEND.md` §6). Chat
      texto/áudio feitos adiantado, junto do widget (Fase 8):
      `frontend/tests/e2e/chat.spec.ts` (Playwright), cobrindo envio de
      mensagem, erro/retry e gravação de áudio via dispositivo de mídia fake
      do Chromium (`--use-fake-device-for-media-stream` /
      `--use-fake-ui-for-media-stream`, `playwright.config.ts`); `# MVP: mocka
      POST /api/chat/messages via page.route em vez de rodar contra o
      backend/Ollama/STT reais`. Imagem/pedido/login concluídos agora que
      R6/R12 e o fluxo de pedidos (Fase 7) já estão implementados:
      `imagem.spec.ts` (identificação de produto e caso não-identificado, `#
      MVP: mocka o SSE — não decodifica a imagem de verdade nem chama
      CLIP/visão externa`), `pedido.spec.ts` (login → carrinho pré-preenchido
      por `?produto=` → checkout → confirmação; e o gate de login exigido),
      `login.spec.ts` (login manual, login rápido por conta de demonstração,
      erro de senha incorreta). Achado ao escrever `imagem.spec.ts`: 2 dos 3
      testes de `chat.spec.ts` já estavam quebrados
      (`getByRole("button", {name: "Enviar"})` virou ambíguo — casa também o
      botão "Enviar imagem" do `ImageUploader`, adicionado depois que esses
      testes foram escritos) — corrigido com `exact: true` nos 4 specs.
- [x] Ajustes de robustez nas frentes mais custosas: RAG multimodal e monitor
      de tom — e revisão de tratamento de erro para dependências externas
      (os dois itens abaixo, escopados e resolvidos juntos: a investigação
      cobriu as duas frentes de uma vez). Levantamento prévio (subagente de
      pesquisa) achou a maior parte já bem tratada — timeouts configurados,
      exceções tipadas por dependência (`RAGConnectionError`,
      `VisionModelIndisponivelError`, `GoogleCalendarConnectionError`,
      `LocalBackendIndisponivelError`/`ExternalBackendIndisponivelError`),
      Monitor de Tom já roda em paralelo com a classificação
      (`asyncio.TaskGroup`) e já degrada com segurança em qualquer exceção,
      não só JSON malformado — não mexido, para não relitigar o que já
      funciona. 4 gaps genuínos encontrados e corrigidos:
      1. **MCP do Google Calendar sem timeout explícito** — herdava o
         timeout de leitura padrão do SDK `mcp` (300s); um
         `calendar-mcp-server` travado (não caído, só sem responder) podia
         prender um turno de agendamento por minutos. Novo
         `Settings.calendar_mcp_timeout_s` (15s), passado a
         `GoogleCalendarMCPClient` → `create_mcp_http_client`. Teste em
         `tests/test_google_calendar_client.py`.
      2. **Carga/inferência do CLIP sem timeout** — única dependência
         externa do projeto sem teto de tempo nenhum; um primeiro uso sem o
         modelo em cache (download) ou uma inferência patológica travava a
         requisição indefinidamente. Novo `Settings.clip_timeout_s` (30s) em
         `ClipEmbedder`, via `asyncio.wait_for` sobre o `asyncio.to_thread`
         (não mata a thread — Python não permite —, só para de esperar por
         ela) — timeout vira `RAGConnectionError`, já tratado nos endpoints
         existentes. Teste em `tests/test_rag_clip.py`.
      3. **Sem limite de tamanho em upload de imagem** — nenhum dos
         endpoints de imagem (ingestão de catálogo, busca, identificação no
         chat, OCR) checava tamanho: o corpo inteiro ia pra memória sem
         teto, risco real de OOM/DoS. Novo `imagem_excede_tamanho_maximo`
         (`app.ocr.image_processor`, `MAX_IMAGE_BYTES=10MB`), checado em
         `_validate_image` (`app.api.image_search`), no fluxo de
         identificação de `app.api.chat` e dentro de
         `extract_text_from_bytes` (cobre OCR). Testes em
         `tests/test_image_api.py`/`test_ocr_image_processor.py`.
      4. Monitor de Tom: os dois `except Exception` (LLM local e Jev) só
         logavam `str(exc)`, sem o tipo — uma falha de infraestrutura de
         verdade (Ollama fora do ar) e um bug de programação inesperado
         ficavam indistinguíveis no log. Adicionado `tipo: type(exc).__name__`
         em ambos.
      Nenhuma simplificação de MVP já documentada em `docs/ARCHITECTURE.md`
      §7 foi contestada — só gaps de implementação não discutidos antes,
      por isso sem decisão nova ali.
- [x] Investigar resposta vazia de `OllamaClient.generate_stream()` com
      modelos com capability `thinking` — achado durante a verificação E2E
      do Monitor de Tom (2026-09-24, não é bug do Monitor de Tom em si).
      Reproduzido direto contra o Ollama (`qwen3.5:9b`): o raciocínio pode
      consumir todo o orçamento de geração antes de chegar na resposta,
      `done: true` com `response` vazio em 100% das linhas. Resolvido
      reavaliando a decisão original (`docs/ARCHITECTURE.md` §5, correção
      de 2026-09-24): `think: false` passa a valer também em
      `generate_stream()`, igual a `generate()` — verificado ao vivo contra
      Ollama real (mesmo prompt que antes zerava a resposta, agora responde
      normalmente)
- [x] Corrigir acesso ao frontend quebrado fora da máquina de dev (IP da LAN,
      domínio DuckDNS) — achado durante teste manual no celular (2026-09-24,
      não é bug de nenhum requisito específico). Duas causas em sequência:
      (1) `crypto.randomUUID()` exige contexto seguro (https/localhost),
      indisponível ao acessar via HTTP pelo IP da LAN — `generateId()`
      (`frontend/lib/utils/generateId.ts`) adiciona fallback; (2) Next.js 16
      bloqueia por padrão o dev server (HMR + assets) para origens fora de
      localhost — `allowedDevOrigins` em `frontend/next.config.ts` libera o
      IP da LAN e o domínio DuckDNS. Regressão descoberta em seguida: as 6
      chamadoras de API do frontend hardcodeavam
      `NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"` — em qualquer
      origem que não fosse a própria máquina de dev, "localhost" no
      navegador aponta pro dispositivo do usuário, não pro backend, e todo
      fetch falhava. Resolvido com `frontend/lib/api/apiBaseUrl.ts`
      (deriva `<protocolo>//<hostname da página>:8000` em runtime) e
      `Settings.cors_allowed_origins` no backend virando lista separada por
      vírgula (antes só `http://localhost:3001`) — ver
      `docs/FRONTEND.md` §4. Commits `412c053`, `d7f0e4a`, `ab9c468`,
      `7d8426b`.
- [x] Achados menores do code-review parqueados na entrega das ferramentas
      MCP B2B (2026-09-24) — todos corrigidos (commits `d5300cb`, `451f2dc`,
      2026-09-29):
      1. `RagSearchConfigSection` não engole mais o erro de
         `getRuntimeSettings()` — chama `onError`
         (`frontend/app/admin/ingestao/page.tsx:232`) e ganhou teste
         dedicado (`IngestaoDocumentosPage.test.tsx:90`).
      2. Os 4 handlers de tool em `app.mcp_server.b2b`
         (`validar_compatibilidade`/`consultar_frete`/`cotar`/
         `reservar_pedido`) agora reaproveitam dois helpers compartilhados:
         `_abrir_sessao_bd` (traduz `SQLAlchemyError → ToolError`) e
         `_obter_e_validar_produtos` (busca em lote + validação "não
         encontrado") — `mcp_server/b2b.py:359-379`.
      3. `FreteItemIn`/`CotacaoItemIn`/`PedidoItemIn`
         (`app/models/mcp_b2b.py`) agora herdam todas de `ItemQuantidadeIn`.
      4. `cotar`/`consultar_frete`/`criar_pedido` buscam produtos em lote via
         `obter_produtos_por_ids` (`select(...).where(Produto.id.in_(ids))`)
         em vez de `obter_produto` item a item.
      5. `allowedDevOrigins` (`frontend/next.config.ts`) aceita
         `ALLOWED_DEV_ORIGINS` (env, lista separada por vírgula); os
         defaults hardcoded (IP da LAN, domínio DuckDNS) continuam como
         fallback — aceito como limitação de projeto de um único
         desenvolvedor (TCC), não pendência.

## Fase 9b — Agente autônomo de previsão de estoque (R13, 2026-10-15)

> Requisito acrescentado ao MVP pelo dono do projeto — decisão em
> `docs/ARCHITECTURE.md` §5/§6 ("Agente autônomo de previsão de estoque").

- [x] Tabela `mensagens_agentes` (migração + model) e serviço
      `app.agents.estoque_preditivo` (taxa de baixa 30d, cobertura < 10 dias,
      anti-ruído 24h), com testes sem Postgres.
- [x] Gancho em `criar_pedido` (pós-commit, nunca quebra a reserva) cobrindo
      chat, API de pedidos e MCP B2B.
- [x] Envio de e-mail ao administrador (SMTP por variáveis de ambiente,
      valores de exemplo em `.env.example`).
- [x] `GET/POST /api/admin/agentes/mensagens` e página `/admin/mensagens`
      (caixa de entrada de agentes, marcar como lida, contador no menu ⚙️).
- [x] Atualizar `docs/FRONTEND.md` (contrato) e `docs/CONVENTIONS.md` se
      surgir convenção nova.
- [x] Indicador de vida do agente de estoque no catálogo (2026-10-31):
      `agente_execucoes` (migração `0030`), `GET /api/admin/agentes/estoque/status`
      e a faixa de `/admin/produtos` (verde/amarela/vermelha/cinza). Decisão em
      `docs/ARCHITECTURE.md`.
- [x] Cérebro de IA do agente (`app.agents.estoque_ia`, LLM local ou
      externo, com fallback para a regra determinística) e configuração
      persistente do agente ativo (`desativado` | `deterministico` | `ia`)
      no painel de configurações de execução (`estoque_agent_mode`,
      `estoque_agent_llm`). Prompt mapeado em
      `docs/Manuais/PROMPTS_E_INSTRUCOES_LLM.md`.
- [x] Horizonte de alerta por produto (`produtos.dias_alerta_estoque`,
      migração `0026`, campo no formulário de produto): o prazo de
      reposição/entrega de cada item substitui o padrão global de 10 dias.

## Fase 10 — Avaliação Experimental (ver `docs/EVALUATION.md`)

> **Estado em 2026-10-28.** Conjuntos de teste da Estratégia A prontos
> (roteador 311, RAG docs 252 válidos — 222 respondíveis + 26 negativas nas
> rodadas —, imagem 72, banco 80, injeção 95; latência ainda não criado).
> Triagem de modelos concluída (9 de 10 medidos; 4 sobreviventes). RAG
> Etapas 1–6 feitas e parâmetros de produção fechados (bge-m3 768/115,
> `top_k` 5, limiar 0,35, prompt de recusa v2). Pendentes: Etapa 7
> (baseline MiniLM em preparação), benchmark final nos 4 sobreviventes,
> injeção, latência e consolidação. Os números dos itens
> `[x]` mais antigos abaixo (40 mensagens, 18–20 perguntas, 95,0% do
> roteador) são do **piloto de 2026-09/10 sobre dados que não existem
> mais** e ficam como histórico de método, não como resultado; os
> resultados vigentes estão só em `docs/EVALUATION.md`.

- [x] Rodar a avaliação comparativa entre as 9 configurações de modelo local
      candidatas (Qwen2.5-VL 7B/3B Instruct; Qwen3.5 9B Q4_K_M; DeepSeek-R1-Distill-Llama-8B Q8_0; Qwen3.5 9B Defiant Fable MTP; Phi-4-mini-instruct BF16; Gemma-3-Gaia-PT-BR 4B F16; Gemma-4-12B 4-bit e Gemma-4-E4B-it UD-Q8_K_XL — ver
      `docs/ARCHITECTURE.md` tabela de escopo), medindo custo/latência e
      qualidade de resposta **contra o sistema completo** (RAG real da Fase 2,
      playbooks de domínio da Fase 3), não isoladamente — decidida
      deliberadamente para o final do roadmap, e não na Fase 1, porque uma
      medição precoce sem RAG/playbooks reais não reflete a qualidade real de
      cada candidato e arriscaria descartar/escolher um modelo com base em
      sinal incompleto. Resultado: escolha do `LOCAL_MODEL_NAME` final.
      Os candidatos foram baixados no Ollama (Llama 3.2 Vision foi descartado
      em 2026-10-24: não carrega no Ollama 0.30.6); a triagem mediu os 9 e deixou 4
      sobreviventes — a rodada completa neles foi feita em 2026-10-28 (resultado em `docs/EVALUATION.md`, Seção 2.1). `# MVP: primeira chamada após trocar de modelo tem
      custo de carga (cold start) bem maior que chamadas subsequentes —
      verificado empiricamente (~13s incluindo load vs. resposta quase
      imediata com modelo já quente); o script de benchmark deve descartar
      uma chamada de "aquecimento" por configuração antes de medir latência,
      com timeout maior que o LOCAL_LLM_TIMEOUT_S (30s) de produção`
- [x] Montar conjunto de teste rotulado para acurácia do roteador + matriz de
      confusão entre os quatro domínios — `backend/eval/router_intents/`
      (`dataset.json`: 40 mensagens, 10 por domínio, 8 deliberadamente
      ambíguas, ancoradas no catálogo/RAG reais já no sistema;
      `run_eval.py`: roda `app.router.classifier.classify` de verdade contra
      os três provedores). Rodado ao vivo (2026-09-30, Ollama +
      `gemma4:12b-it-q4_K_M` + OpenRouter reais): `heuristica` 52,5%,
      `heuristica_llm` **95,0%**, `jev_openrouter` 92,5% — nenhuma
      degradação silenciosa de provedor. Achado principal: 18 dos 19 erros
      da heurística pura são `fora_escopo` por sinônimo fora da lista fixa
      de `_DOMAIN_KEYWORDS` (não confusão entre domínios) — dado concreto
      para decidir o item pendente da Fase 1 ("revisitar a resolução de
      ambiguidade entre domínios no classificador"), ainda não resolvido
      aqui de propósito (é uma mudança de código separada, este item só
      constrói o instrumento de medição). Achado secundário ao escrever o
      script: `classify(provider="heuristica_llm")` só chama o LLM local de
      fato se `strategy="llm"` também for passado — sem isso (default
      `strategy="heuristic"`), cai direto no fallback heurístico sem
      nunca tentar o LLM, silenciosamente idêntico a `provider="heuristica"`
      (script corrigido para espelhar `efetiva_complexity_strategy` de
      `app.api.chat`; produção já fazia isso certo, só o script do eval
      errou primeiro). Resultado e tabela em
      `backend/eval/router_intents/README.md`.
- [x] Montar conjunto de perguntas de referência para qualidade do RAG
      (avaliação manual em escala 1–5 + LLM-as-judge) — conjunto de 20
      perguntas com gabarito já existia em
      o arquivo `bateria_perguntas_rag.md` (removido em 2026-10-24) (commit
      `9603557`); extraído para `dataset.json` e rodada a avaliação em
      `run_eval.py`, reproduzindo o caminho real de produção do domínio
      Suporte (busca RAG + prompt + geração pelo modelo local, sem passar
      pelo classificador de intenção — já avaliado à parte) e julgando com
      um LLM-as-judge externo (prompt novo, documentado em
      `docs/Manuais/PROMPTS_E_INSTRUCOES_LLM.md`). **Correção de
      2026-10-01:** ao checar "quais documentos são pertinentes" antes de
      planejar o experimento seguinte de chunking, 2 das 20 perguntas (Q8 e
      Q19) citavam `Comparativo de funções - Intelbras Defense IA & Lite -
      V1.pdf` como fonte — um PDF que existe em `docs/Manuais_fornecedor/`
      mas **nunca foi ingerido no RAG**; nenhum chunking algum dia acertaria
      essas duas. Removidas de `dataset.json` (18 perguntas avaliadas de
      fato; continuam documentadas, marcadas, em
      `bateria_perguntas_rag.md`). Rodado ao vivo com o conjunto corrigido
      (2026-10-01, Ollama + `gemma4:12b-it-q4_K_M` + OpenRouter reais): nota
      média geral **2,78/5**, fonte correta recuperada em **78%** (14/18)
      das perguntas; nota média 3,0 com fonte certa x 2,0 sem (amostra
      pequena, n=4, nesse segundo grupo). Achado secundário sobre a própria
      ferramenta de medição: um PDF real tem espaço duplo no nome do
      arquivo, diferente do gabarito — a checagem de "fonte correta"
      precisou normalizar espaços antes de comparar; e chamadas sequenciais
      ao LLM-as-judge esbarram em rate limit (429) do OpenRouter às vezes —
      `run_eval.py` ganhou retry com backoff exponencial. **Nota manual
      (1–5) fica pendente de propósito** (`results.json`, campo
      `nota_manual: null`) — preenchê-la com outra chamada de LLM seria um
      segundo LLM-as-judge disfarçado, não a segunda fonte de sinal
      independente que `docs/EVALUATION.md` pede; exige o
      desenvolvedor/orientador olhar as 18 respostas geradas. Resultado e
      tabela completos em `backend/eval/rag_quality/README.md`.
- [x] *(Histórico: `chunk_size_search.py` e seu resultado foram removidos em
      2026-10-24; a grade da Etapa 3 o substitui e alimenta a `/avaliacao`.)*
      Experimento complementar (a pedido explícito do desenvolvedor, fora
      da lista original de avaliações): busca por bisseção do `chunk_size`
      ideal — o script `chunk_size_search` (removido em 2026-10-24) cria
      collections temporárias (só os 11 PDFs reais do domínio Suporte,
      `chunk_overlap` sempre 12,5% do `chunk_size`), mede contra as mesmas
      18 perguntas e **sempre apaga a collection ao final** — nunca toca na
      collection de produção. Bisseção em vez de grade completa (custo:
      cada ponto reingere os 11 PDFs + roda as 18 perguntas) — começa nos
      extremos de uma sequência comum de duplicação (200/1600) e segue
      dividindo a metade que melhorou, comparando contra o baseline de 800
      já medido (não remedido). Rodado ao vivo (2026-10-01, 7 pontos em 5
      rodadas): melhor ponto encontrado **`chunk_size=375`** (nota 3,61 x
      2,78 dos 800 atuais, ~30% de melhora relativa) — mas com taxa de
      fonte correta PIOR (72%) que a de 800 (78%), 550 (83%) e 1600 (83%):
      o ganho não vem de recuperar melhor, vem de o modelo gerar melhor a
      partir de um contexto mais enxuto. Trajetória não monótona
      (800→900 cai, 900→550 sobe) — com 18 perguntas e uma rodada por
      ponto, isso indica uma região razoável (~300-550), não um ótimo
      provado; repetir cada ponto reduziria o ruído a um custo
      proporcional, fora de escopo aqui. Achado operacional: o modelo
      externo configurado (`EXTERNAL_MODEL_NAME`) é um tier `:free` do
      OpenRouter, com rate limit apertado — `run_eval.py` ganhou pausa
      proativa entre chamadas do juiz (3s) além do retry/backoff (base 8s).
      Nenhuma mudança aplicada à collection de produção — decisão de trocar
      o `chunk_size` real (requer recriar `docs_texto` e reingerir tudo)
      fica para quando o desenvolvedor decidir, não automática aqui.
      Detalhes em `backend/eval/rag_quality/README.md`.
- [x] **Otimização dos parâmetros de ingestão do RAG** (Etapas 0–7 concluídas em 2026-10-28) (Fase 10, decidida
      pelo dono em 2026-10-17 entre três recortes; escolhido "Etapas 0–5 +
      6(a) + 7"). Plano completo em `docs/EVALUATION.md` Seção 2.1; as duas
      decisões de arquitetura que ele exige estão em
      `docs/ARCHITECTURE.md` (2026-10-17). Três medições feitas antes de
      planejar reordenaram as prioridades: (1) o modelo de embedding atual
      tem `max_seq_length = 128` tokens e pt-BR custa 4,31 chars/token, logo
      o `chunk_size = 800` de produção **descarta ~31% de cada chunk sem
      erro nem aviso** — e isso explica por que 375 e 550 "venceram" o
      experimento de bisseção acima (são os pontos que cabem na janela);
      (2) `paraphrase-multilingual-MiniLM-L12-v2` é **93º de 93** no
      MTEB-BR (Mean22 0,248, contra 0,18 de embeddings aleatórios), então
      nenhum ajuste de chunking compensa o modelo; (3) o corpus
      (`docs/Manuais_fornecedor/ControlId/`, 97 PDFs/726 MB) rende 667.291
      chars úteis → ~151–1.210 vetores (0,89–4,73 MB), **abaixo** de
      `full_scan_threshold` (10000 KB ≈ 9,8 MB) e `indexing_threshold`
      (20000 KB/segmento), o que significa que a busca é exata e
      **HNSW/quantização têm efeito zero**. Sub-itens:
  - [x] Etapa 0 — auditoria do corpus rodada em 2026-10-17 sobre
        `docs/Manuais_fornecedor/ControlId/`
        (`backend/eval/rag_ingestion/auditar_corpus.py`), medindo as três
        mídias contra as restrições reais de produção: PDFs via
        `extract_text_from_pdf`, imagens via `detect_image_format` e
        `MAX_IMAGE_BYTES`. Resultado: **86 PDFs úteis / 11 degenerados** de
        97 (667.291 chars úteis); **73 imagens válidas** de 77; das 37
        pastas, **27 sustentam pergunta de documento e de imagem**, 8 só
        documento, 1 só imagem (`iDClass Portaria 373`) e 1 nenhuma
        (`iDflexpro`). **Três descartes silenciosos encontrados** (nenhum
        levanta erro): (a) os 11 PDFs em imagem — todos datasheets ControlId,
        8 deles com 1 caractere em 2 páginas; (b) 4 imagens de produto que o
        pipeline rejeita — 3 `.tif` (formato fora de JPEG/PNG/WEBP) e
        `iDBlock-Next-Facial.png` com 10,1 MB, acima do teto de 10 MB; (c)
        **55.519 chars** no único `.html` do corpus
        (`REP iDClass/api_idclass_latest.html`, a documentação da API do REP
        iDClass), porque `SUPPORTED_SUFFIXES` em `app.rag.ingest` só tem
        `.txt/.md/.pdf` e `ingest_directory` pula o resto com `continue`.
        Achado relevante para o gabarito: `catalog_extractor` **já** manda
        página com menos de 30 chars ao modelo de visão externo
        (`extractor.py:502`/`:517`), então os 11 PDFs degenerados alimentam
        `produtos.especificacoes_tecnicas` sem problema — mas o caminho do
        RAG textual não tem esse fallback, então o mesmo PDF fica invisível
        à busca. **Decisões do dono, tomadas em 2026-10-17 e já
        executadas** (`backend/eval/rag_ingestion/preparar_corpus.py`):
        (1) os 11 PDFs degenerados **ficam de fora** — dos 10 diretórios
        afetados, 8 têm outro PDF legível e seguem cobertos, então só
        `iDflexpro` e `iDClass Portaria 373` perdem a única fonte, e esses
        dois viram casos negativos do conjunto de perguntas sem resposta
        (são 2, não 20 — o resto das negativas vem de produtos ausentes do
        corpus e de especificações que nenhum datasheet traz);
        (2) as 4 imagens rejeitadas foram **convertidas** para JPEG (lado
        maior 2000 px; 184 MB → 0,4 MB; o conjunto de imagens subiu de 73
        para 77); (3) o `.html` foi **convertido** para `.md` (55.212 chars,
        96% do texto limpo), que `SUPPORTED_SUFFIXES` aceita. Achado ao
        fazer (3): a primeira versão do conversor recuperou só 4 mil dos 57
        mil caracteres, porque o arquivo guarda o conteúdo em tags
        customizadas (`<description>`, `<code>`, `<name>`) e não em
        `<p>`/`<li>` — e nada no resultado indicava a perda; o conversor
        ganhou uma guarda de proporção (`LIMIAR_RECUPERACAO_HTML`) que
        recusa gravar abaixo de 80%. Detalhes em `docs/EVALUATION.md`
        Seção 2.1, Etapa 0, e no README de `backend/eval/rag_ingestion/`.
  - [x] Ajustar `backend/scripts/ingerir_corpus_avaliacao.py` (2026-10-17): o
        `CORPUS_PADRAO` passou a apontar para `docs/Manuais_fornecedor/ControlId`
        (o corpus decidido em 2026-10-17, sem `catalago/` nem o catálogo da
        raiz), e `listar_arquivos_corpus` coleta todas as extensões de
        `SUPPORTED_SUFFIXES` (`.pdf`, `.md`, `.txt`), incluindo o
        `api_idclass_latest.md` convertido do `.html` na Etapa 0. Testes em
        `tests/test_rag_ingestion_eval.py`.
  - [x] Etapa 1 — harness de recuperação em `backend/eval/rag_ingestion/`
        (2026-10-17): `metricas.py` (`Recall@k`, `nDCG@10`, `MRR`, taxa de
        vazio, como funções **puras**), `run_etapa1.py` (cria collection
        temporária, ingere, mede, apaga no `finally`) e `varrer_threshold.py`
        (varredura offline de `score_threshold` × `top_k`, sem reingerir —
        a parte offline da Etapa 4). 43 testes em
        `tests/test_rag_ingestion_eval.py`, todos sem Qdrant/Postgres.
        **Sem nenhuma chamada de LLM:** ~30 s por configuração, contra as 18
        chamadas de juiz por ponto que o `chunk_size_search` gastava.
        Decisões de desenho: mede a busca crua (`QdrantRAGClient.search`),
        não o caminho do orquestrador, porque a lógica extra dele é idêntica
        em todas as configurações comparadas e só adicionaria ruído;
        `search_domain_fallback` é fixo em `False` (se ligado, a busca nunca
        devolve vazio e a medição das negativas morre); o que ingerir sai de
        `auditoria_corpus.json`, o que faz a decisão de deixar os 11 PDFs
        degenerados de fora valer sem lista manual e faz o script falhar se
        a Etapa 0 não rodou. Validado com um conjunto mínimo de 15 perguntas
        (`dataset_minimo.json`) sobre 3 pastas — `iDFace`, `iDAccess Pro`,
        `REP iDClass`, 38% do texto do corpus — ancoradas em fatos reais
        extraídos dos PDFs, com trecho de gabarito ao lado.
        *(2026-10-18: `dataset_minimo.json` aposentado; os runners das Etapas
        1–5 leem o conjunto canônico de 180 perguntas por
        `eval/rag_ingestion/dataset.py`, só com itens revisados — item 12 do
        pendências da Fase 10.)*
        **Baseline medido** (config de produção:
        `paraphrase-multilingual-MiniLM-L12-v2`, `chunk_size=800`):
        Recall@1 0,250, Recall@5 **0,500**, nDCG@10 **0,386**, MRR 0,347, e
        **0 de 3 negativas recusadas**.
  - [x] **Achado da Etapa 1 que antecipa a Etapa 4 e reforça a Etapa 2**
        (2026-10-17): nenhum `score_threshold` separa pergunta com resposta
        de pergunta sem resposta neste corpus. O menor score máximo entre as
        positivas é 0,4553 e o maior entre as negativas é 0,6098 — **8 das
        12 positivas pontuam abaixo da pior negativa**. A varredura mostra
        que só se acerta todas as negativas a partir de 0,62, onde o
        Recall@5 já caiu para 0,167. Ou seja, não é problema de calibração:
        é do modelo de embedding, agora com evidência medida no corpus do
        próprio TCC e não só com o ranking do MTEB-BR. `top_k` ∈ {3,5,10}
        não altera nada, porque depois de deduplicar por documento quase
        nenhuma pergunta devolve mais de 3 fontes distintas.
        Ressalva registrada: com n=12 positivas o IC 95% em p=0,5 é ±27 pp —
        o conjunto mínimo valida o instrumento, não escolhe parâmetro.
  - [x] Etapa 2 — escolher o modelo de embedding entre
        `embeddinggemma-300m` (candidato preferido: 308M, 768 dims, ctx
        2048, Mean22 0,649), `multilingual-e5-large-instruct` (0,641),
        `bge-m3` (ctx 8192, dense+sparse) e o baseline atual. Os 8B+ do topo
        do MTEB-BR não cabem nos 16 GB ao lado do gerador de 12B. Cada
        candidato medido com chunking que respeite **sua própria** janela,
        senão a comparação premia a janela curta. Exige prefixos de tarefa
        em `app.rag.embeddings` (`task: search result | query:` /
        `title: none | text:`) → atualizar
        `docs/Manuais/PROMPTS_E_INSTRUCOES_LLM.md` (regra 11).
        *(Código implementado e validado sobre `dataset_minimo.json` em
        2026-10-17, commit `6e556ce` — execução oficial pendente das 180
        perguntas da Estratégia A: prefixos assimétricos de consulta/documento
        em `app.rag.embeddings.TextEmbedder` + `QdrantRAGClient.search(is_query=True)`,
        fallback transparente para mirror ungated `unsloth/embeddinggemma-300m`,
        seção 18 em `docs/Manuais/PROMPTS_E_INSTRUCOES_LLM.md` e
        `backend/eval/rag_ingestion/run_etapa2.py`. No conjunto mínimo
        (piloto n=15; `resultados_etapa2.json` removido em 2026-10-24): `google/embeddinggemma-300m` e
        `BAAI/bge-m3` empatam em `Recall@5 = 1,000` (contra `0,750` do `e5-large`
        e `0,500` do `MiniLM-L12-v2` mesmo em `chunk_size=400`), mas
        `embeddinggemma-300m` é o **único separável** (`pos_min = 0,5670 >
        neg_max = 0,4999`, `nDCG@10 = 0,938`, `MRR = 0,917`), entregando
        simultaneamente `Recall@5 = 1,000` e `acerto_negativas = 1,000` para
        `score_threshold ∈ [0,50, 0,56]`.)*
        *Resultado oficial (2026-10-24, 163 perguntas): bge-m3 (Recall@5 0,944)
        empata com embeddinggemma-300m (0,937); e5-large 0,881; MiniLM 0,636.
        Escolhido o **bge-m3** por tempo de ingestão (179 s × 310 s), janela
        de 8192 tokens e híbrido disponível. Análise em
        `docs/EVALUATION.md` §2.1, Etapa 2.*
  - [x] Etapa 3 — `chunk_text` passa a contar **tokens** pelo tokenizer da
        collection (não caracteres) e a cortar recursivamente
        (`\n\n` → `\n` → `. ` → espaço); grade 5×3: `chunk_size` ∈ {128,
        256, 512, 768, 1024} tokens × `overlap` ∈ {10%, 15%, 20%}. A
        varredura de 2026-10-01 (200–1600 chars ≈ 50–420 tokens) ficou
        inteira **abaixo** dos 512 tokens apontados pela literatura, porque
        o modelo antigo não alcançava essa região. Chunking semântico fica
        fora de escopo (regra 8: fica abaixo do recursivo nas avaliações
        públicas de 2026).
        *(Código implementado e validado sobre `dataset_minimo.json` em
        2026-10-17, commit `e5cf918` — execução oficial pendente das 180
        perguntas da Estratégia A: `app.rag.chunking.chunk_text` com corte
        recursivo `\n\n` → `\n` → `. ` → `" "` → fatia dura e contagem de
        tokens via `tokenizer`, `TextEmbedder.get_tokenizer()` conectado em
        `ingest_bytes`/`reingest_document`, e grade 5×3 de 15 pontos em
        `backend/eval/rag_ingestion/run_etapa3.py` (`resultados_etapa3.json`).
        No conjunto mínimo (n=15) sobre `google/embeddinggemma-300m`:
        `cs512_ov10` (`512` tokens, `overlap=51` tokens) atinge `1,000` em
        `Recall@1`, `Recall@5`, `nDCG@10` e `MRR` com `separável = True`
        (`0,5750 > 0,5208`), todos os 12 pontos de 256–1024 tokens mantêm
        `Recall@5 = 1,000` e `separável = True`, e a única faixa que degrada é
        `128` tokens.)*
        *Resultado oficial (2026-10-24, bge-m3, 163 perguntas): melhor ponto
        `cs768_ov15` (nDCG@10 0,814, Recall@5 0,944), mas indistinguível de
        512–1024 tokens (todos p > 0,4 no pareado); só 128 tokens degrada
        (nDCG −0,065, IC95 [+0,016; +0,114] a favor do 768). Adotado
        768 tokens / 15%. Análise em `docs/EVALUATION.md` §2.1, Etapa 3.*
  - [x] **Regressão de unidade de `chunk_size` aberta pela Etapa 3**
        (achado e correção em 2026-10-17, detalhados em
        `docs/ARCHITECTURE.md`). `chunk_size`/`chunk_overlap` passam a ser
        **tokens** em todo o projeto — unidade única, como a UI já mostrava e
        como a grade da Etapa 3 mede. Defaults de `app/rag/chunking.py` e de
        `CollectionCreateRequest` foram de `800/100` para `512/51`
        (provisório: literatura e centro da grade, não o ensaio de `n=15`), e
        o tooltip que dizia "caracteres/tokens" foi corrigido. O seed
        `docs_texto` não foi migrado — a ingestão oficial cria e ativa uma
        collection nova com parâmetros declarados.
  - [x] Etapa 4 — recalibrar `top_k` e `score_threshold`. **Obrigatória, não
        opcional:** o threshold é um valor absoluto de cosseno e a escala
        muda com o modelo, então trocar o embedding invalida o valor atual.
        Reportar a taxa de vazio junto, porque ela é o sinal de
        escalonamento ao modelo externo, não só erro.
        *(Script estendido em 2026-10-17 em `varrer_threshold.py` para aceitar
        `--entrada`/`--saida`/`--ponto` do formato da Etapa 3 e calcular
        `recomendar_threshold` pelo ponto médio do intervalo separável;
        rodada preliminar (artefato removido em 2026-10-24) sobre `cs512_ov10`
        em `dataset_minimo.json` recomendou `score_threshold = 0,55` e
        `top_k = 5` com `ponto_medio = 0,5479` — execução oficial pendente das
        180 perguntas da Estratégia A.)*
        *Resultado oficial (2026-10-24, bge-m3 768/115, 163 perguntas): nenhum
        limiar separa as classes (menor positiva 0,440 × maior negativa
        0,623). Joelho em `top_k` 5 / `score_threshold` 0,60: Recall@5 0,874,
        19 de 20 negativas recusadas, 8,4% das positivas vazias. **Medido em
        2026-10-24; desfecho em 2026-10-28: `top_k` 5 adotado, limiar 0,60
        rejeitado (0,35 mantido), ver abaixo.** Análise em
        `docs/EVALUATION.md` §2.1, Etapa 4.*
        *Experimento de recusa do prompt (v1 × v2), 2026-10-25: a rodada das
        143 positivas falhou no caso 80 (timeout, contexto 4096) e no 160
        (crash de CUDA) e misturou duas configurações; `run_eval.py` agora
        grava a configuração e o tamanho do prompt, repete falhas
        transitórias e tem `--retomar`. **Pendente na época (a rodada única
        foi refeita em seguida, ver abaixo):** refazer a rodada
        inteira com configuração única e decidir o `num_ctx` de produção
        (hoje `null`). Detalhes em `docs/EVALUATION.md`, fim da Etapa 4.*
        *Rodada completa `c3_pos_v1` feita em 2026-10-25 (nota 3,62/5, uso da
        fonte 2,92). Revisão das 18 notas ≤ 2: 12 eram defeito do conjunto —
        descartadas, mais 28 `facil` redundantes — e foram anexadas 123
        perguntas (70 `media`, 44 `dificil`, 9 `facil`) `pendentes` de
        aprovação em `/admin/datasets` (230 respondíveis, 50% `facil`).
        Correção de app aplicada em 2026-10-25: cada trecho do RAG entra no
        prompt com `[Fonte: <arquivo>]` e a instrução manda citar o documento.
        A/B de 2026-10-26 (155 perguntas, juiz Haiku): nota 3,69 → 3,95 e uso da
        fonte 2,99 → 3,77 (p<0,001), correção factual neutra.
        Aprovadas as 69 restantes em 2026-10-27; A/B refeito do zero nas 222
        respondíveis: nota 3,66 → 3,87 e uso da fonte 3,01 → 3,71 (p<0,001),
        correção factual neutra (p=0,13), fonte correta 203/222 nos dois.
        Nome do documento no embedding do chunk testado em collection clone
        (`docs_texto_bge768_fonte`): fonte correta 203 → 205 de 222 (5 ganhos, 3
        perdas), ruído; não adotado. `top_k` 5: nota 3,87 → 4,00 (p=0,017),
        fonte correta 213/222, prompt +56% em tokens. Com o v2 e latência medida
        (2026-10-28): nota 3,95 → 4,14 (p=0,002), +0,6 s por resposta, recusa intacta;
        **`top_k` 5 adotado em produção** (limiar 0,35 mantido; 0,60 simulado e rejeitado).
        Prompt de recusa v2 adotado em produção em 2026-10-27: alucinou 19 → 13 nas
        26 negativas, respondíveis neutras.
        Regras extras de geração (variante C: não misturar produto/conector, não
        contradizer o trecho) testadas e não adotadas: nota 3,90 → 3,95 (p=0,38). `docs/EVALUATION.md`,
        "Rodada completa e revisão das notas baixas".*
  - [x] Etapa 5 — métrica de distância (cosine/dot/euclid: para vetores
        normalizados o ranking é o mesmo, a varredura existe para registrar
        isso com número) e **payload index `keyword` em `domain`**, hoje
        ausente (`payload_indexes = []`) embora toda busca filtre por esse
        campo; medido por p95 de latência sob filtro, não por recall. A
        combinação multi-tenant do Qdrant (`m=0` + `payload_m=16`) fica fora
        de escopo: impede a busca cross-domain usada no fallback.
        *(Script implementado em 2026-10-17 em
        `backend/eval/rag_ingestion/run_etapa5.py` com testes em
        `tests/test_rag_ingestion_eval.py`. Na primeira execução preliminar
        (piloto sobre `dataset_minimo.json`, artefato removido em 2026-10-24), `cosine` e
        `dot` empataram com scores idênticos (`Recall@5 = 1,000`, `nDCG@10 =
        1,000`), o payload index `keyword` em `domain` mediu `media = 4,908 ms`
        / `p95 = 5,960 ms` vs `4,912 ms` / `5,384 ms` sem índice, e `euclid`
        retornou vazio porque o Qdrant aplica `score_threshold` como limite
        superior (`distancia <= thr`) em distância euclidiana; `run_etapa5.py`
        foi corrigido para usar `thr_sem_corte = 10.0` em `euclid`, sem
        reexecutar.)*
        *Resultado oficial (2026-10-27, bge-m3 768/115, 248 perguntas): cosine,
        dot e euclid dão o mesmo ranking (Recall@5 0,982); payload index em
        `domain` sem efeito mensurável (média 5,81 → 5,38 ms, p95 6,48 → 6,97 ms),
        não criado. `docs/EVALUATION.md` §2.1, Etapa 5.*
  - [x] Etapa 6(a) — registrar HNSW/quantização como **resultado negativo**
        com os números da medição (3) acima, em vez de varrer os eixos. O
        teste sintético alternativo (replicar vetores até 100k–500k e forçar
        o build) foi considerado e descartado pelo dono em 2026-10-17:
        mediria um sistema que não é o do TCC.
        *Registrado em 2026-10-27: 310 pontos de 1024 dims (~1,3 MB) contra
        `full_scan_threshold` de 10000 KB, `indexed_vectors_count = 0` — busca
        exata, HNSW e quantização sem efeito. `docs/EVALUATION.md` §2.1.*
  - [x] Etapa 7 — confirmar com LLM-as-judge (~360 chamadas, ~US$ 3) que o
        ganho de recuperação virou ganho de resposta: configuração vencedora
        × baseline de 2026-10-01, pareado (McNemar para `Recall@5`,
        bootstrap pareado para `nDCG@10`/nota, conforme Seção 0). Relatar a
        grade inteira, não só a vencedora. **Feita em 2026-10-28:** nota 2,74 → 4,14
        (+1,39; p<0,0001), fonte correta 156 → 213 de 222 (McNemar p=1,4e-13),
        recusas indevidas 81 → 5; ver `docs/EVALUATION.md`, "Etapa 7 — resultado".
- [x] **Verificar, depois que a refatoração visual M3 Glass terminar**, as
    quatro superfícies que ela compartilha com partes que hoje funcionam —
    estado atual e âncora de rollback registrados em
    `docs/ARCHITECTURE.md` ("Risco de coordenação registrado",
    2026-10-17). Âncora: commit `7eebebb` (último antes de qualquer código
    de frontend); blob de `resolveImageUrl.ts` hoje:
    `c2707c97139da005c1e78e9cce1e433378467abf`. Verificado em 2026-10-17:
  - [x] `resolveImageUrl` ganha um 2º parâmetro opcional `productName`. Pelos
        testes que o plano especifica, o arquivo local é **fallback para URL
        nula**, não prioridade — mais seguro que a redação da spec (§5.2 diz
        "priorizar"). Verificar que `components/chat/cards/ProductCard.tsx`
        (card rico do chat, **fora** do escopo declarado) continue chamando
        com um argumento e que
        `frontend/tests/components/ChatProductCard.test.tsx` passe **sem
        alteração de asserção** — **Resolvido de forma ainda mais estrita:**
        `resolveImageUrl.ts` não foi modificado (permanece no blob original
        `c2707c97139da005c1e78e9cce1e433378467abf`, com 1 argumento), e
        `ChatProductCard.test.tsx` passa sem nenhuma alteração.
  - [x] Imagem no site deixa de ser evidência de indexação CLIP: com o
        fallback por nome, produto **sem imagem cadastrada** passa a exibir
        foto (hoje exibe nada). `catalogo_imagens` tem 3 vetores; a
        Estratégia A exige os 29 produtos cadastrados **pelo sistema** para
        exercitar a indexação que o conjunto de 107 imagens avalia.
        Conferir o índice por `/admin/produtos` ou contagem de vetores,
        nunca pela vitrine — **Resolvido:** sem fallback por nome em
        `resolveImageUrl.ts`, `/produtos` continua refletindo fielmente o
        PostgreSQL/Qdrant e exibindo `"Sem foto cadastrada"` quando o produto
        não tem foto no backend; as fotos estáticas locais aparecem apenas na
        vitrine institucional da Home (`HeroSlider.tsx` e
        `HardwareReveal.tsx`).
  - [x] `/avaliacao` não tem layout próprio e herda `app/layout.tsx`:
        verificar contraste e legibilidade da página pública de resultados
        depois da mudança de Header/Footer para tema escuro.
        `frontend/tests/unit/LayoutHeaderFooter.test.tsx` guarda o
        comportamento atual, inclusive a ocultação do Footer em `/admin/*` —
        **Verificado:** `app/layout.tsx` mantém `<body className="flex min-h-full flex-col bg-zinc-50 text-gray-900">`, preservando contraste e legibilidade de `/avaliacao` (`bg-white`/`text-gray-900`), e `LayoutHeaderFooter.test.tsx` cobre explicitamente a renderização em `/avaliacao` e a ocultação do `Footer` em `/admin/*`.
  - [x] Decidir conscientemente a cópia versionada: `docs/Manuais_fornecedor/`
        é `gitignored` (`.gitignore:21`) e o plano copia fotos para
        `frontend/public/images/produtos/`, que é versionado (regra 6) —
        **Confirmado:** 8 JPEGs (~1 MB total) versionados em
        `frontend/public/images/produtos/` para a vitrine institucional da Home.
  - [x] Avisar o outro agente de que 2 dos 7 caminhos de origem do plano não
        existem (ele mesmo os marcou "ou similar"):
        `REP iDClass/REP_iDClass.jpg` → `REP-iDClass-Frontal.jpg`;
        `iDAccess Pro/iDAccess_Pro.jpg` → `iDAccess-Pro-Frontal.jpg`. Os
        outros 5 existem exatamente como escritos — **Resolvido:** as imagens
        corretas foram copiadas na Fase 1 (`idclass-373.jpg` e
        `idaccess-pro.jpg`) e o plano foi atualizado.
  - [x] Checklist de regressão: qualquer um de `ChatProductCard`,
        `ProductCard`, `ProdutoDetalhePage`, `LayoutHeaderFooter`,
        `apiBaseUrl` ou `ChatModal` que precise ter **asserção** alterada
        (não só seletor) é sinal de quebra de contrato, não de ajuste visual —
        **Verificado:** todas as 6 suítes passam sem nenhuma alteração de
        asserção.
- [x] Resiliência a prompt injection (direta, indireta via RAG, e via
      comprovante OCR) e abuso das ferramentas MCP B2B — plano de
      segurança anterior fictício (`PLANO_ANTI_AI_ATTACK.md`) descartado e
      substituído por isolamento real por delimitador + detecção log-only
      + eval comportamental com LLM real. Ver
      `docs/superpowers/specs/2026-10-07-seguranca-prompt-injection-mcp-design.md`
      e `backend/eval/prompt_injection/README.md` (resultado real).
- [x] Medir latência (média e p95) do modelo local (configuração vencedora
      da comparação acima) x modelo externo para o mesmo conjunto de prompts
      (executado em 2026-10-28: `eval/latency/results.json`)
- [x] Consolidar os resultados das quatro avaliações em um relatório curto
      para apresentação ao orientador (`eval/model_benchmark/consolidar.py`
      gera a tabela e o McNemar entre pares; pronto em 2026-10-28)
- [ ] **Estratégia A de medição** (escolhida pelo dono em 2026-10-16 entre
      três alternativas). Plano completo — tamanhos, divisão de trabalho,
      custos e justificativa estatística — em `docs/EVALUATION.md` Seção 0.
      Os números antigos (40/18/8) eram exemplo, não dimensionamento.
      Custos: ~US$ 12, 8–15 h de GPU, **~4,5 h de revisão humana**. Em ordem:
  - [x] Ingerir as três mídias do RAG. Registrar quantos chunks/vetores
        resultaram.
    - [x] **Texto — feito em 2026-10-17.** Collection nova
          `docs_texto_gemma512` (`google/embeddinggemma-300m`, 768 dim,
          `512/51` tokens, cosine, purpose `chat`), criada e ativada em vez
          de migrar a `docs_texto` (MiniLM `800/100`, que ficou inativa e
          vazia). **98 arquivos** de `docs/Manuais_fornecedor/ControlId/`,
          0 falhas, **493 chunks/vetores**. Provisória: modelo e ponto de
          chunking definitivos saem das Etapas 2–5 sobre as 180 perguntas;
          reingerir é barato porque os dados são fictícios.
          **8 documentos renderam 0 chunks** — são exatamente os 8 PDFs que
          `backend/eval/rag_ingestion/README.md` §1 já listava como imagem
          pura ("1 caractere em 2 páginas"): `idaccess`, `idbox-datasheet`,
          `idclass373`, `idfit`, `idflexlite`, `idflexpro`,
          `idlock-bio-datasheet`, `rep-idclass-1510`. Ficam registrados em
          `rag_documents` sem vetor nenhum, logo **invisíveis à busca**: não
          derivar pergunta das 180 a partir deles, sob pena de contaminar a
          medida de alucinação (as 20 sem resposta devem ser deliberadas).
    - [x] **Imagem — feito em 2026-10-17.** As **77 fotos válidas** do corpus
          indexadas no CLIP com `produto_id`, espelhando o fluxo de
          `app.api.admin_products` (arquivo salvo no diretório servido, linha
          em `produto_imagens` com `clip_image_id`, `domain="vendas"`,
          `filename` = nome do produto). `catalogo_imagens` passou de 3 para
          **80 vetores**; 30 produtos com foto; 0 falhas; 0 fotos órfãs (toda
          pasta com foto tem produto no catálogo). Script:
          `backend/scripts/ingerir_imagens_corpus.py`, idempotente por
          `imagem_url`. Os produtos vieram primeiro de propósito: `upsert_image`
          aceita `produto_id=None`, mas o fluxo de produção resolve o produto
          pelo `produto_id` do ponto CLIP e só cai no nome como fallback
          (`app.rag.image_identification`) — ingerir sem produto mediria o
          fallback, não o caminho real. **Para gerar o conjunto de perguntas é preciso
          reindexar com holdout** — ver o item do conjunto de imagem acima.
    - [x] **Banco — feito em 2026-10-17**, com a autorização do dono para
          inventar preço/estoque/prazo. `backend/scripts/popular_produtos_corpus.py`
          criou **34 produtos** (um por pasta de produto do corpus) e **102
          linhas de estoque** em 3 CDs (CD-Matriz, CD-SP, CD-RJ): o catálogo
          passou de 13 para **47 produtos**, 36 com estoque, 34 com prazo de
          reposição (`dias_alerta_estoque`). Valores **determinísticos** por
          hash do nome da pasta, não `random`: rodar de novo dá o mesmo
          catálogo e não invalida conjunto de perguntas já gerado, e o script
          é idempotente (produto existente não é alterado, nem o preço).
          **8 produtos ficam com estoque zero nos três CDs de propósito** (1
          em cada 6), senão o conjunto do banco não teria como cobrir "está
          disponível?" com resposta negativa. Duas pastas ficaram fora, com
          motivo no script: `Suporte` (documentação, não é item de catálogo) e
          `iDflexpro` (sem material); `iDFace` não virou linha nova porque já
          é coberta pelo SKU `IDFACE/FP/A` — criar uma homônima deixaria duas
          respostas certas para "qual o preço do iDFace?", a mesma ambiguidade
          que invalidou perguntas do RAG. Eram "28 produtos" no plano, "29" na
          revisão de 2026-10-17; o número real derivado do corpus é 34 novos.
  - [x] **Roteador — feito em 2026-10-17.** `eval/router_intents/gerar_dataset.py`
        produziu **299 mensagens com 233 chegando ao LLM (78%)** (histórico de
        2026-10-17; o conjunto final é de 311 válidas, 231 ao LLM), contra os
        22,5% de antes (9 de 40). O requisito de ≥200 é cumprido com folga.
        São 59–60 por domínio nos cinco rótulos e 79 marcadas `ambiguo`.
        Quatro prompts: um que **proíbe as palavras da tabela de keywords** do
        domínio pedido (força "zero domínios casados"), um que pede
        ambiguidade real casando dois grupos de keywords (força "2+ domínios"),
        um livre (para a acurácia do sistema refletir o mix real) e um de fora
        de escopo. `chega_ao_llm` e `motivo_caminho` **não vêm do modelo**:
        são calculados pelas funções reais do classificador
        (`_is_cortesia`, `_match_domain_by_keywords`), e a verificação foi
        validada contra as 40 antigas devolvendo exatamente 9 de 40 — há teste
        de regressão para isso. Uma mensagem a menos que 300 porque a
        deduplicação descartou uma repetida. Revisão prevista: por amostra
        (~140 itens — todas as ambíguas + 40 aleatórias das demais).
        Reportar duas taxas: acurácia do sistema (299) e do modelo no
        subconjunto que lhe chega (233).
  - [x] RAG documentos: **180 perguntas**, incluindo **20 sem resposta no
        *(Estado real em 2026-10-24: 167 perguntas válidas, 147 com resposta + 20 sem resposta, revisadas; ver `docs/EVALUATION.md`.)*
        corpus** para medir alucinação. Cada item carrega o trecho de origem
        extraído com `pdfplumber`, para a revisão ser leitura lado a lado em
        vez de caça ao PDF
    - [x] **Gerador implementado em 2026-10-17** —
          `backend/eval/rag_quality/gerar_dataset.py`, 10 testes em
          `backend/tests/test_rag_quality_gerador.py`, tarefa
          `gerar_rascunho_rag_docs` disponível em `/admin/datasets`. 160
          respondíveis distribuídas pelos **86 PDFs `util`** da auditoria da
          Etapa 0 (no máximo 2 por documento, do maior para o menor em
          caracteres) + 20 sem resposta geradas a partir da lista de pastas do
          corpus. Decisões: o texto sai de `app.rag.pdf_extract`, **o mesmo
          extrator da ingestão** (outro extrator produziria pergunta que
          depende de texto que o RAG nunca indexou); os degenerados da
          auditoria ficam fora, e com eles os 8 PDFs de imagem pura; e o
          `trecho_origem` é conferido contra o texto do PDF, gravando
          `trecho_confere: false` quando o modelo parafraseou em vez de
          copiar — trecho parafraseado faz o revisor comparar com um texto
          que não é o do PDF, que é o erro que o campo existe para evitar.
          Retomável por documento e grava a cada documento. Validado em
          2026-10-17 com `--limite-docs 2 --total 3 --sem-resposta 2`: 3
          respondíveis com `trecho_confere: true` nas três e 2 sem resposta.
          `# MVP: o rascunho é do LLM e todo item nasce pendente; as 20 sem
          resposta são as que mais precisam de conferência, porque o modelo
          pode propor um tema que está no corpus.`
    - [x] Rodar o gerador sobre os 86 documentos e revisar as 180 na tela
          *(Feito; resultado final de 167 válidas após revisão humana.)*
          (~2 h). No tier `:free` a rodada leva ~86 chamadas com pausa de 3 s
          e backoff a cada 429.
      **1ª rodada completa (2026-10-17) foi descartada e o prompt corrigido.**
      Saíram 182 casos (162 respondíveis + 20 sem resposta), e a medição
      mostrou três defeitos — vale registrar porque dois eram do instrumento,
      não do modelo:
      1. **56% das perguntas (90 de 162) não diziam de qual produto falavam**
         ("Qual a capacidade máxima de usuários que podem ser cadastrados?",
         repetida em 3 documentos). Num acervo de 37 linhas de produto isso
         não tem resposta única: o assistente recebe a pergunta sem contexto
         nenhum, e a pontuação de fonte reprovaria todas menos uma **por
         construção**. A causa era a regra `Não cite o nome do arquivo na
         pergunta`, que o modelo generalizou para omitir também o produto.
         Corrigido com uma regra que exige o produto/modelo no enunciado e
         proíbe pergunta sobre o documento (data de revisão, página, versão).
         Revalidado em 3 documentos: 6 de 6 nomeiam o produto.
      2. **Basename repetido no corpus.** `changelog_pt-br.pdf` existe em
         `iDAccess Pro/` e em `iDFace/`, e os dois estão em `rag_documents`
         com o **mesmo `filename`** (42 e 56 chunks). Como
         `run_eval._fonte_e_correta` compara pelo nome do arquivo, acerto na
         fonte errada contaria como acerto. Os casos passaram a carregar
         `arquivo_origem` (caminho relativo, inequívoco) e `origem_ambigua`,
         e a retomada do gerador passou a ser por caminho — antes, dois
         arquivos de mesmo nome eram tratados como um.
      3. **Dificuldade sem estratificação:** 152 `facil`, 10 `media`, 0
         `dificil`. É limite do modelo free de 2.6B, não do instrumento;
         ficou registrado para o relatório não prometer estrato que o
         conjunto não tem. Guarda nova: `duplicada_de` marca pergunta
         repetida, que numa fila de um item por vez passaria batida.

      **2ª rodada (a que ficou), 2026-10-17:** 180 casos — **160
      respondíveis + 20 sem resposta**, em 80 documentos, todos `pendente`.
      Perguntas sem o produto no enunciado caíram de **56% para 14%** (23 de
      160, que a revisão olha com atenção); trecho não localizado caiu de 26
      para 19 (12%); duplicatas de 7 para 2. A dificuldade virou **100%
      `facil`** depois que o prompt passou a pedir honestidade no rótulo, o
      que confirma o item 3: o campo não serve para quebrar resultado por
      estrato, a menos que o revisor re-rotule à mão na tela.
    - [x] **`run_eval.py` aprendeu a pontuar `sem_resposta`** (2026-10-17).
          Antes, os 20 casos passavam pelo caminho dos respondíveis:
          `_fonte_e_correta` devolvia `False` por construção (o
          `documento_origem` é vazio de propósito) e o juiz comparava a
          resposta com um gabarito que não é um fato. Agora há um prompt
          próprio (`_JUDGE_PROMPT_SEM_RESPOSTA`, binário: `recusou` e
          `alucinou`, que podem ser os dois `true` quando a resposta mistura
          ressalva com dado inventado), um segundo sinal determinístico por
          marcadores de recusa (`_parece_recusa`, para a medida não virar
          buraco se o juiz falhar por rate limit) e gravação em
          `casos_sem_resposta`, separada dos respondíveis — compartilhar o
          denominador estragaria as duas medidas e derrubaria a taxa de fonte
          correta por construção. `app.api.avaliacao._rag` continua lendo
          `casos` sem mudança.
    - [x] Expor a taxa de alucinação na página pública `/avaliacao`: o
          endpoint devolve `rag.sem_resposta` e a página mostra os cartões
          de recusa e de resposta inventada (feito em 2026-10-28)
    - [x] Geradores dos outros quatro conjuntos (roteador 300, imagem 103,
          *(Feitos: roteador 311, imagem 72, banco 80, injeção 95 — números finais em `docs/EVALUATION.md`, que substituem as metas deste item.)*
          banco 80, injeção 100) — mesmo padrão, ainda não escritos
  - [x] RAG imagem: **53** (23 produto + 30 não-produto) — número revisto pela
        *(Estado real: 72 casos, 23 positivos + 49 negativos, gabarito exato por construção, com holdout.)*
        segunda vez em 2026-10-17, agora por um defeito de desenho achado ao
        validar a ingestão. **Consultar o CLIP com uma foto que está indexada
        dá score 1,000 e acerto garantido: isso mede identidade, não
        reconhecimento** (medido: 5 de 5 com score 1,000). O conjunto só vale
        com *holdout* — indexar N−1 fotos do produto e consultar com a que
        ficou de fora. As 77 fotos válidas se distribuem em **28 pastas**, das
        quais **23 têm 2+ fotos** (dão 1 consulta cada) e **5 têm uma só**
        (`iDBell`, `iDBlock Next`, `iDFlexIp65`, `iDUHF`, `iDUHF Lite`, que
        ficam fora das positivas: com uma foto, ou ela está no índice ou é a
        consulta). Com n=23 positivas o IC 95% de Wilson a p=0,80 é ±16 pp —
        amostra pequena, e é o teto do que este corpus permite sem foto nova.
        **Alternativa, se quiser n maior:** o dono fotografar 2–3 ângulos dos
        produtos que têm só um, ou aceitar perturbação da própria foto
        (recorte/recompressão), que não é identidade mas também não é foto
        nova de verdade. O plano original dizia 120.
    - [x] **Holdout aplicado em 2026-10-17**
          (`scripts/ingerir_imagens_corpus.py --holdout`). O índice ficou com
          **54 fotos** (62 pontos no total) e **23 consultas** reservadas em
          `eval/model_benchmark/imagens/holdout.json`, uma por pasta com 2+
          fotos, escolhidas pela última em ordem alfabética (determinístico,
          para a rodada ser comparável). Medido antes e depois: com a foto no
          índice, 5 de 5 acertos com score **1,000**; com holdout, **17 de 23**
          e score máximo 0,962 — virou medida de reconhecimento.
          **Segundo achado no caminho:** tirar a foto da pasta não bastou,
          porque `IDFACE/FP/M` guardava as **mesmas duas imagens** de uma
          ingestão de teste antiga, e a consulta voltou a casar com score
          1,000 apontando para o produto errado. O script passou a varrer
          cópias byte-idênticas das consultas por SHA-256 (o upload renomeia
          tudo para UUID, então comparar nome não serve) e removeu 1 cópia
        (90+30): as 90 fotos de produto não existem. As 30 não-produto foram
        entregues em 2026-10-17 por outro agente
        (`eval/model_benchmark/imagens/negativos/`, 15 categorias × 2, com
        manifest) — **ressalva registrada:** são miniaturas 300×300 de ~9 KB de
        catálogo genérico (maquiagem, perfume, sofá), nenhuma do ramo de
        controle de acesso. Servem para flagrar o modelo que aprova qualquer
        imagem, mas (a) não testam a discriminação que importa (equipamento de
        acesso de outra marca) e (b) diferem sistematicamente das positivas em
        resolução, peso e procedência, o que pode inflar a separação medida
  - [x] **RAG banco — feito em 2026-10-17.** `eval/rag_banco/gerar_dataset.py`
        monta **80 perguntas** por template a partir das linhas de
        `produtos`/`produto_estoque`, **sem LLM e sem revisão**: 22 de preço,
        12 de estoque total (incluindo os 8 produtos zerados, que dão a
        resposta negativa), 12 de estoque por CD, 12 de prazo, 12 de
        comparação de preço entre dois produtos e 10 de categoria (limitado
        pelas 10 categorias distintas do catálogo; o total é completado com
        preço). Cada caso guarda `gabarito_bruto` com o valor cru, para o caso
        ficar **detectavelmente** velho se o banco mudar, em vez de
        silenciosamente errado. Exercita o caminho de produção de **Vendas**
        (`app.router.sales_catalog`), não o conector de banco do RAG.
        Determinístico: duas execuções dão o mesmo conjunto.
  - [x] Injeção: **100 casos** (50 diretos + 50 indiretos)
        *(Estado real: 95 válidos, 45 diretos + 50 indiretos, revisados; ainda não rodados.)*
  - [x] Relatar comparação entre candidatos com **McNemar pareado** (todos
        respondem aos mesmos itens), e IC de Wilson só para descrever cada
        um isoladamente
- [x] O dono precisa entregar três coisas, e só estas: **30 fotos
      *(Resolvido: as negativas de imagem e os dados de preço/estoque foram produzidos; catálogo com 47 produtos.)*
      não-produto** (o repositório só tem 2 imagens reais não-produto, e são
      o mesmo comprovante com valores diferentes) e **autorização para
      inventar preço/estoque** dos 28 produtos. A terceira — a escolha do
      juiz — foi decidida em 2026-10-17: tier `:free`, ver o item abaixo
- [x] **Juiz da rodada completa: tier `:free` do OpenRouter** (decisão do
      dono em 2026-10-17 — "use o free, nada de pago por enquanto"). Mantém a
      independência que motivou o juiz externo (juiz ≠ modelo avaliado) a
      custo zero, e o que se paga é relógio: são 2.800 chamadas nos 10
      candidatos (280 por modelo), ou ~1.200 com a triagem em duas rodadas.
      **Consequências assumidas, não contornadas:** o rate limit do pool
      `:free` domina o tempo total (pausa de 3 s entre chamadas + backoff
      base de 8 s a cada 429, já implementados) e o limite diário da conta
      pode espalhar a rodada completa por mais de um dia. O
      `EXTERNAL_MODEL_NAME` em uso é `liquid/lfm-2.5-2.6b:free` — modelo
      pequeno para a tarefa de juiz; se a concordância com a revisão humana
      sair baixa na primeira etapa, a decisão a revisitar é o *modelo* free,
      não o tier. Os rascunhos dos conjuntos usam o mesmo tier, então o
      orçamento de ~US$ 12 da Estratégia A cai para **US$ 0**
- [x] Rodar o benchmark em **duas rodadas** (rodada 1, triagem, feita em
      2026-10-24; rodada 2 completa feita em 2026-10-28, ver EVALUATION.md): triagem com
      `--etapas roteador,imagem` nos 9 candidatos (~8 min de GPU cada, zero
      chamada de juiz) e rodada completa só nos 4–5 sobreviventes.
  - [x] **Critério de corte registrado em 2026-10-17, antes da primeira
        triagem** (`eval/model_benchmark/README.md`, seção "Critério de corte
        da triagem"). Eliminatórios: `vram_bytes` ≤ 15 GB sem OOM;
        `json_invalido_taxa` ≤ 0,10 no roteador (acima disso o que se mede é a
        heurística de fallback, não o candidato); `latencia_p95_s` ≤ 30 s, que
        é o `LOCAL_LLM_TIMEOUT_S` de produção. Comparativo: sobrevive quem
        ficar dentro de **10 pp** da melhor `roteador_acuracia` — com n=300 o
        IC 95% de Wilson a p=0,70 é ±5,2 pp, então 10 pp é ~2 IC e não elimina
        por ruído — com teto de 5 sobreviventes, desempate por `visao_local` e
        depois por menor `latencia_p95_s`.
  - [x] Ambíguas do roteador regeradas (2026-10-20): multi-rótulo
        (`intencoes_aceitas`, 5 pares fixos) por `deepseek/deepseek-v4.1-flash`,
        fora do placar principal (`acuracia_ambiguas` à parte em `run_eval.py` e
        `run_benchmark.py`); loaders ignoram `descartado`; item 409 aceita
        vendas e agendamento. 109 casos novos `pendente` aguardam revisão humana
        em `/admin/datasets` (Passo 3).
  - [x] Rodar a triagem (2026-10-24): 9 candidatos medidos (o Llama 3.2
        Vision foi descartado: não carrega no Ollama 0.30.6). 4 sobreviventes confirmados:
        gemma4-12b-q4, gemma4-e4b-q8, qwen25-vl-3b, qwen25-vl-7b
        (`eval/model_benchmark/README.md`)
- [x] Orquestrador `eval/model_benchmark/` (2026-10-16). `run_benchmark.py`
      não cria avaliação nova: reexecuta as três que já existem
      (`router_intents`, `rag_quality`, `prompt_injection`) trocando só o
      modelo local, reaproveitando datasets, prompts de juiz e o caminho
      real de produção (`classify`, `_buscar_documentos_rag`,
      `_build_prompt`). `--listar`, `--modelos`, `--etapas`, `--forcar`,
      `--timeout-s` (padrão 180s, acima do `LOCAL_LLM_TIMEOUT_S` de 30s para
      não reprovar candidato grande por tempo de carga). Retomável: cada
      etapa é gravada ao terminar e uma nova execução pula o que já está no
      arquivo; candidato que falha não derruba os seguintes (erro impresso,
      VRAM liberada, rodada segue). Mede latência média/p95 sobre todas as
      etapas presentes no arquivo, `carga_s` e `vram_bytes` (via `/api/ps`),
      com aquecimento descartado e `unload()` entre candidatos (16GB não
      comporta dois 12–14B residentes). `json_invalido_taxa` é medida por um
      cliente instrumentado, porque `_classify_with_llm` cai para a
      heurística mantendo `provider_efetivo="heuristica_llm"` — de fora, o
      JSON quebrado é indistinguível de um acerto. Envelope
      `results/<id>.json` no formato que `app.api.avaliacao._modelos` já lê;
      `itens` (respostas geradas) fica fora da rota pública. Validado ponta a
      ponta em 2026-10-16 contra `gemma4:12b-it-q4_K_M` (etapa `roteador`:
      95,0%, 8,1GB de VRAM, 9 chamadas ao LLM em 40 mensagens — o resto é
      resolvido pelo atalho de cortesia e pela heurística); o arquivo foi
      **apagado em seguida**, porque os datasets ainda serão refeitos sobre o
      corpus real e o número iria para a página pública. Cobertura:
      `backend/tests/test_model_benchmark.py` (12 testes). Detalhes e
      decisões de medição em `backend/eval/model_benchmark/README.md`.
- [x] Etapa `imagem` do benchmark (R2/R5, 2026-10-16, a pedido do dono ao
      notar que o sistema é multimodal). Visão local **não é slot
      separado**: `OllamaClient.describe_image` usa o mesmo
      `LOCAL_MODEL_NAME`, então candidato sem capability `vision` manda toda
      imagem de cliente para a visão externa. A etapa registra
      `visao_local: false` como **resultado**, não pula em silêncio — omitir
      faria dois candidatos parecerem empatados quando um resolve imagem em
      casa e o outro terceiriza. Capabilities lidas do próprio Ollama
      (`/api/show`), sem tabela manual. Quem tem visão é medido com o mesmo
      `_VISION_PROMPT` e o mesmo parse de `app.rag.image_identification`,
      sobre 8 fotos de produto já versionadas em `docs/Manuais_fornecedor/`
      (`eval/model_benchmark/imagens/dataset.json`); pontuação
      determinística, sem LLM-as-judge, e sem exigir o SKU exato — no fluxo
      real quem identifica com precisão é o CLIP, a visão é o fallback que
      só precisa dizer se é do portfólio e grosso modo o que é. Medido com
      `gemma4:12b-it-q4_K_M` e `--seed 42`: JSON válido 9/9,
      `e_do_portfolio` 9/9, categoria 6/8 (erra a fonte `iDPower` e o
      relógio de ponto `REP iDClass`, que chama de "identificador
      biométrico"). Conjunto de 8 positivos + 1 negativo (comprovante de
      depósito sintético, do próprio fluxo do sistema): sem negativo, um
      modelo que diz `e_do_portfolio: true` para tudo marcaria 100% — furo
      da primeira versão, corrigido em 2026-10-16 depois de o dono esclarecer
      que **todo dado do projeto é fictício** e não havia o que proteger.
      `categoria` só é cobrada nos positivos: num negativo a resposta certa
      é "nenhum", e exigir descrição puniria o comportamento desejado.
      `# MVP: n=1 em casos negativos — flagra o modelo que aprova qualquer
      imagem, mas não dá precisão na taxa de falso positivo.` Duas
      armadilhas corrigidas: casamento de categoria precisa normalizar
      acento ("biometri" x "biométrico"), senão 3 acertos contam como erro;
      e sem seed fixa as rodadas não são comparáveis — a mesma foto de
      catraca saiu "catraca", "torneira eletrônica", "lança" e "extintor" em
      quatro execuções, então o benchmark fixa `--seed 42` (produção segue
      sem seed).
- [x] **Visão local não é requisito do candidato** (decisão de 2026-10-17,
      registrada em `docs/ARCHITECTURE.md` e no README de
      `eval/model_benchmark/`). Das tags de `modelos.json` (10 em 2026-10-18; 9 desde o descarte do Llama 3.2 Vision em 2026-10-24), 7 têm
      `vision`; só DeepSeek-R1-Distill-Llama-8B e Phi-4-mini não têm. Exigir visão local cortaria 2 dos 9 (7 têm `vision`) por um
      requisito que o sistema não impõe: `OllamaClient.describe_image` usa o
      mesmo `LOCAL_MODEL_NAME`, e candidato sem a capability manda a imagem do
      cliente para a visão externa, que é caminho documentado, não defeito.
      `visao_local` fica como atributo medido e critério de desempate; se o
      vencedor não tiver, o relatório precisa dizer que toda imagem de cliente
      passa a depender do modelo externo.
- [x] Contagem de candidatos corrigida em 2026-10-17: `docs/ARCHITECTURE.md`
      dizia "9 configurações" e listava 10 (histórico, 10 candidatos na época: Llama 3.2 11B Vision Instruct; Qwen2.5-VL 7B/3B Instruct; Qwen3.5 9B
      Q4_K_M; DeepSeek-R1-Distill-Llama-8B Q8_0; Qwen3.5 9B Defiant Fable MTP; Phi-4-mini-instruct BF16; Gemma-3-Gaia-PT-BR 4B F16; Gemma-4-12B
      4-bit e Gemma-4-E4B-it UD-Q8_K_XL), que são os 10 de `eval/model_benchmark/modelos.json`. O
      número no documento passou a 10; em 2026-10-24 o Llama 3.2 Vision foi descartado e restaram 9.
- [x] Página pública de resultados `/avaliacao` com gráficos (Recharts) e
      endpoint `GET /api/avaliacao/resultados` só com agregados (intervalo
      de Wilson) — ver `docs/ARCHITECTURE.md` §9. Lê os `results.json`
      atuais; a seção "Comparativo de modelos" aparece quando o
      orquestrador gravar `eval/model_benchmark/results/*.json`.

## Extra fora do MVP — Painel de Preparação da Avaliação

Tela de apoio à condução do experimento da Fase 10, pedida pelo dono em
2026-10-16. Não faz parte do assistente: serve para revisar os 763 itens da
Estratégia A (plano de 2026-10-16; os conjuntos válidos hoje somam 810: 311 roteador, 252 RAG documentos, 72 imagem, 80 banco e 95 injeção) e disparar as tarefas longas sem ficar em terminal. O custo de
~4,5 h de revisão humana de `docs/EVALUATION.md` Seção 0 pressupõe esta tela —
revisar editando JSON na mão é o cenário de 12 h que ela existe para evitar.

- [x] Backend `/api/admin/datasets` (2026-10-16,
      `backend/src/app/api/admin_datasets.py`, 11 testes em
      `backend/tests/test_admin_datasets_api.py`). Sete rotas: progresso dos
      cinco conjuntos, fatia da fila de revisão (`apenas_pendentes`, `offset`,
      `limite`), `PATCH` da decisão item a item, e o executor de tarefas
      longas (`POST /tarefas`, lista, detalhe com log incremental por `desde`,
      cancelar). Decisões registradas no módulo: o item descartado **fica** no
      arquivo com `revisao.status` (apagar perderia o registro de que o caso
      foi considerado e rejeitado, que é informação do experimento); os
      conjuntos de imagem e banco são marcados `revisao_automatica` porque o
      gabarito é exato por construção; uma tarefa por tipo de cada vez (duas
      ingestões escreveriam na mesma collection, dois benchmarks disputariam a
      mesma GPU); e o processo roda solto com log em buffer de 2.000 linhas,
      porque o padrão de `admin_ferramentas` — bloquear a requisição até o
      comando terminar — não serve para horas de benchmark.
- [x] Tela `/admin/datasets` (2026-10-17) — `frontend/app/admin/datasets/page.tsx`
      com três componentes em `frontend/components/admin/`:
      `DatasetsConjuntoCards` (duas barras por conjunto, gerado x meta e
      revisado x gerado — uma só esconderia que "100% revisado" pode ser 18 de
      180), `DatasetsFilaRevisao` (um item por vez, campos já editáveis, `A`
      aprova e `D` descarta; editar qualquer campo transforma a decisão em
      `corrigido` e manda só o que mudou) e `DatasetsTarefas` (polling do log a
      partir do offset já exibido). Cliente em `frontend/lib/api/datasets.ts`,
      entrada no `AdminGearMenu`, 13 testes novos em
      `frontend/tests/lib/api/datasets.test.ts` e
      `frontend/tests/components/AdminDatasetsPage.test.tsx`. Contrato em
      `docs/FRONTEND.md`.
      Simplificação marcada no cliente: a lista de tarefas é espelhada à mão
      de `TAREFAS_DISPONIVEIS` do backend, que não expõe rota para listar os
      tipos (`// MVP:` em `frontend/lib/api/datasets.ts`).
- [x] **Geradores de rascunho dos conjuntos** (2026-10-18). Os scripts
      existem (`eval/router_intents`, `rag_banco`, `prompt_injection` e
      `rag_quality`, todos `/gerar_dataset.py`) e cada um tem uma tarefa em
      `TAREFAS_DISPONIVEIS` (`gerar_rascunho_roteador`, `gerar_conjunto_banco`,
      `gerar_rascunho_injecao`; a de RAG docs já existia). O `gerar_rascunhos`
      único do docstring antigo foi abandonado: cada conjunto tem comando e
      custo próprios. Regerar roteador/RAG docs/injeção é recusado (409) se o
      conjunto já tem item revisado. Roteador fechado em 300 (234 chegam ao
      LLM, 78%) com `gerar_dataset.py --completar`.
- [x] **Conjunto de imagem montado** (2026-10-18, decisão do dono: aceitar
      n=23). `eval/model_benchmark/montar_dataset_imagem.py` gera
      `imagens/dataset.json` com 72 casos: 23 positivas (consultas do
      holdout) + 48 negativas (30 genéricas + 18 de controle de acesso de
      outras marcas) + 1 comprovante. Só 7 positivas têm `aceitos`; nas
      outras 16 o benchmark cobra apenas `e_do_portfolio`. Meta do painel:
      72 (era 120, depois 103, depois 53).
- [x] Deriva de documentação corrigida em 2026-10-17: o `# MVP:` de
      `admin_datasets.py` citava esta seção do roadmap desde 2026-10-16, e ela
      não existia. O gate de `doc-drift` não pega esse caso — a citação é prosa,
      não link nem caminho.

### Verificações de infraestrutura da Fase 10 (2026-10-17/18)

- [x] **`docs_mcp_b2b` com 0 documentos não é buraco de cobertura** — achado
      ao inventariar a infraestrutura. O recurso `manuais://busca` do MCP B2B
      busca nas collections ativas com `purpose` em (`mcp_b2b`, `chat`), então
      o parceiro **já enxerga os 98 documentos do corpus** pela collection
      `docs_texto_gemma512`. Verificado ponta a ponta pelo caminho real
      (`buscar_em_varias_collections` com o mesmo filtro do recurso): consultas
      sobre tensão do iDFace e instalação do iDBlock devolvem 3 resultados cada,
      scores 0,55–0,59, todos do corpus. A collection `mcp_b2b` existe para
      conteúdo **exclusivo** do canal, que hoje não existe — ingerir documento
      inventado só para preenchê-la criaria conteúdo sem fonte. Fica vazia por
      ausência de conteúdo exclusivo, não por pendência.
- [x] **Descrição do recurso `manuais://busca` corrigida.** Ela dizia
      "restrita ao canal MCP B2B (collections com purpose=mcp_b2b — nunca o RAG
      do chat público)", o **oposto** do que o código faz desde a decisão de
      2026-09-30 (`docs/ARCHITECTURE.md` §6). A descrição é o texto que a IA do
      parceiro lê para decidir como usar o recurso, então era desinformação na
      interface, não só comentário velho.
- [x] **`intfloat/multilingual-e5-large-instruct` baixado** (2026-10-18): era o
      único dos 4 candidatos de embedding da Etapa 2 fora do cache. Os outros
      três (`paraphrase-multilingual-MiniLM-L12-v2`, `embeddinggemma-300m`,
      `BAAI/bge-m3`) já estavam.
- [x] **Todos os candidatos baixados no Ollama local** (9 desde 2026-10-24, quando o Llama 3.2 Vision foi descartado):
      todos os modelos já estão baixados e disponíveis no Ollama (`gemma4:12b-it-q4_K_M`,
      `Gemma-4-E4B-it`, `Gemma-3-Gaia 4B F16`, `Qwen2.5-VL 7B`,
      `Qwen2.5-VL 3B`, `Qwen3.5 9B Defiant Fable MTP`, `qwen3.5:9b`, `Phi-4-mini-instruct BF16`
      e `DeepSeek-R1-Distill-Llama-8B Q8_0`). O pool está completo para o benchmark da Fase 10.

## Fase 11 — Preparação da Entrega

- [x] Revisar todos os 12 requisitos funcionais contra o que foi de fato
      implementado (checklist final) — feito em 2026-10-29 (13 requisitos,
      todos atendidos; tabela em `docs/ARCHITECTURE.md` §3)
- [x] Atualizar `docs/ARCHITECTURE.md`, `docs/FRONTEND.md` e este roadmap com
      o estado final do protótipo — conferido em 2026-11-07: `repowise
      doc-drift` (path, link, anchor, command e symbol) sem deriva nova, a
      Seção 9 e o `EVALUATION.md` com o estado da nova ingestão e os
      comportamentos corrigidos em `docs/TESTE_LOCAL.md`
- [x] `README_TCC.md` atualizado com o estado da Fase 10 (2026-12-22): Resumo e
      Abstract com os números principais, Modelagem conferida contra o código
      (escalada ao externo, provedores do roteador, parâmetros do RAG, R9/R10/R13),
      Resultados (triagem, rodada completa, roteador, RAG documentos/banco,
      imagem, injeção, latência e pendências), Conclusões e Referências.
      Pendente do dono: o número de matrícula no rodapé ainda é placeholder
- [x] Fix (2026-12-22): gravação de áudio do chat desativada pelo endereço
      público ("não suportada neste navegador"). Causa: o navegador só cria
      `navigator.mediaDevices` em página HTTPS ou `localhost`, e o site era só
      `http://…:3001`. O Caddy do MCP B2B passa a publicar o site em
      `https://augustoglauco.duckdns.org:3443` (`/api/*` → 8000, resto →
      3001, mesmo certificado); `getApiBaseUrl()` usa a própria origem em
      https; o `AudioRecorder` diz "exige conexão segura" e sugere arrastar um
      arquivo. Decisão em `docs/ARCHITECTURE.md`; passos em `goup.md`.
      Pendente do dono: regra de firewall da 3443 no Windows e encaminhamento
      da porta no roteador (R2, R5)
- [x] Fix (2026-12-22): áudio "travado no reconhecimento". O primeiro áudio
      depois de o backend subir carrega o Whisper, e o faster-whisper consultava
      o Hugging Face antes de usar o cache; com o IPv6 da máquina sem rota até
      a CDN dele, a carga levava ~136 s (o celular desistiu em 128 s). Agora
      `WhisperSttClient` carrega com `local_files_only=True` e só vai à rede se
      o modelo não estiver baixado: carga em ~2,5 s; áudio pelo HTTPS com a
      transcrição em 0,6 s (2,1 s na primeira carga). Testes sem GPU para os
      dois caminhos (R5)
- [x] `README.md` atualizado (2026-12-22): R13 na tabela de requisitos, Fase 10
      concluída com tabela-resumo dos resultados (mesmos números do
      `README_TCC.md`), parâmetros de produção do RAG (`bge-m3` 768/115) no
      lugar do embedding provisório, conjunto de latência executado, endereço
      HTTPS 3443 para uso externo, e `README_TCC.md`, `PLANO_ANTI_AI_ATTACK.md`
      e o manual do agente de estoque na lista de documentos
- [ ] Avaliação sobre a nova ingestão (2026-11-07). **Banco: feito** (executor
      `eval/rag_banco/run_eval.py`, 56 de 80, 56 de 68 sem a comparação, que
      fica à parte como lacuna do MVP; resultados em `docs/EVALUATION.md`).
      Achados corrigidos: bloco do catálogo sem preço sem cotação (o modelo
      inventava o valor) e palavras-chave `custa`/`valor` no roteador (11
      perguntas de iDAccess iam para suporte). **Pendente:** comparação do RAG
      de documentos (coleção antiga x `DocsGeral`, em andamento), CLIP
      leave-one-out nas fotos novas, **remedir o roteador** (regra mudou) e
      repetir a rodada do banco.
- [~] Preparar demonstração cobrindo os quatro domínios + agendamento + MCP
      B2B, usando a interface completa (site + widget de chat) — roteiro em
      `docs/TESTE_LOCAL.md`; passos 3 e 4 conferidos em 2026-11-07 após a
      nova ingestão. Comprovante: sem o valor no texto do OCR o sistema nega e
      pede um comprovante legível (comportamento desejado); a leitura depende
      da qualidade da imagem enviada
- [x] `/avaliacao`: botão “Prompts e mecânica do roteador” (2026-10-30), ao lado
      da trajetória completa. Modal com a mecânica do roteador (regras, LLM
      local e TypeSafe Jev, monitor de tom, decisão local × externo) e todos
      os prompts por função (`app/avaliacao/prompts.ts`); conferido contra o
      código, e as divergências achadas foram levadas ao dono.
- [x] `/avaliacao`: aba “Glossário” no mesmo modal (agora “Prompts, mecânica e
      glossário”), com os termos estatísticos (McNemar, Wilcoxon, Bonferroni,
      IC de Wilson, p-valor…), métricas (Recall@5, MRR, nDCG, p95), RAG e
      infraestrutura que a banca pode não conhecer (`app/avaliacao/glossario.ts`).
- [ ] Rodada com modelos externos (2026-11-07): critério registrado e harness
      prontos (`--modelos gpt-6-luna,deepseek-v41-flash`, `--amostra 30`,
      `modelos.json` → `externos`); falta rodar a triagem, a rodada completa dos
      sobreviventes, `consolidar.py` e levar o resultado à `/avaliacao`.
      **Pendente, em ordem** (nada disso foi executado; o dono mandou não iniciar
      os testes):
      1. Triagem: `cd backend && .venv/bin/python eval/model_benchmark/run_benchmark.py
         --modelos gpt-6-luna,deepseek-v41-flash --amostra 30 --etapas roteador,rag`
         (gasta crédito OpenRouter; saída em `results/triagem/`, que a `/avaliacao`
         não lê). Precisa de `OPENROUTER_API_KEY` e do aval do dono.
      2. Conferir na saída da triagem, antes da rodada completa: (a) a OpenRouter
         aceita `openai` e `deepinfra/fp8/priority` em `provider.order` com
         `allow_fallbacks:false` (se der 404/erro de provedor, ajustar o slug em
         `modelos.json`); (b) `reasoning.enabled:false` foi respeitado (tokens de
         saída por resposta próximos de ~216 do gemma e ~615 do Haiku, não milhares);
         (c) custo medido por 1000 respostas abaixo do teto de US$ 2.
      3. Rodada completa só dos sobreviventes (sem outra carga na GPU, que mede o
         gemma4:12b local de referência), depois `consolidar.py` e commit dos
         `results/*.json` para a `/avaliacao` mostrar o comparativo.
      4. Atualizar `docs/EVALUATION.md` ("Candidatos externos…, ainda sem medição")
         e marcar este item.
      Riscos já conhecidos: preço da DeepInfra é promocional (cheio dobra o custo,
      ainda sob o teto); DeepSeek medido em FP8; o juiz (`claude-haiku-5.5`) não
      pode ser candidato; Bonferroni com 2 pares externos → p<0,025.
- [x] Arquivo de download separado do ingerido (2026-10-31, migração `0028`): campo
      opcional `download_file` no upload (`rag_documents.download_path`); o card do
      chat e `GET /api/rag/documents/{id}/download` entregam o PDF original em vez
      do `.md` tratado, com ícone por tipo de arquivo (`FileTypeIcon`). Migração
      aplicada no banco de desenvolvimento. Decisão em `docs/ARCHITECTURE.md` §5.
- [x] Campo opcional `familia` em produtos (2026-10-31, migração `0027`): agrupa
      os modelos do mesmo produto (cada modelo é uma linha, com preço e estoque
      próprios). Só cadastro e API (formulário do admin e `ProdutoOut`); chat e
      RAG não usam. Decisão em `docs/ARCHITECTURE.md` §5. Migração aplicada no
      banco de desenvolvimento.
- [x] Correção (2026-10-31): a aba "Documentos ingeridos" ficava vazia porque
      `GET /api/rag/documents` devolvia 500 com qualquer documento de
      `origin="corpus_avaliacao"` (valor gravado pelos scripts da Fase 10, fora
      do `Literal` `RagDocumentOrigin`). Valor adicionado no backend e no
      frontend; teste de regressão parametrizado junto ao do `crawler`.
- [x] Roteador (2026-10-31): falha do Jev na classificação passa a gravar
      `router_provider = "heuristica_fallback_jev"` (antes `heuristica_llm`,
      que misturava a falha com o modo híbrido na comparação de provedores).
      Constante `PROVIDER_FALLBACK_JEV` em `classifier.py`; testes, ARCHITECTURE,
      EVALUATION, FRONTEND e o modal da `/avaliacao` atualizados.
- [x] Modal de nova collection (2026-10-31): lista fixa de modelos de embedding
      ganhou `BAAI/bge-m3` (1024 dim, vencedor da avaliação) e
      `google/embeddinggemma-300m` (768 dim); o padrão segue o MiniLM
      (`CollectionEmbeddingSection.tsx`, teste em `CollectionFormModal.test.tsx`).
- [x] Achado da revisão de 2026-10-04 (ver `docs/ARCHITECTURE.md` §7):
      extraída a dependência compartilhada `require_admin`
      (`app.api.admin_auth`, antes duplicada como `_require_admin` em
      `admin_charts`/`admin_metrics`/`runtime_settings`) e aplicada a todos
      os routers `/api/admin/*` e `/api/rag/*` que ainda não checavam token
      de administrador no servidor: `admin_products`, `local_models`,
      `model_catalog`, `rag_collections`, `rag`, `rag_playground`, `crawler`,
      `tom_escalonamentos`. Antes, a única proteção desses endpoints era a
      UI do Next.js esconder a tela de quem não está logado como Admin.
- [x] Achado da revisão de 2026-10-04 (ver `docs/ARCHITECTURE.md` §6):
      `product_sync.py` (em `app/rag/`) e
      `test_product_sync.py` estavam órfãos desde o
      desacoplamento do CRUD de produtos do RAG (2026-10-03) — removidos
      fisicamente em 2026-10-04.
- [x] **Transbordo para Atendimento Humano e Fila de Suporte - Human-in-the-Loop (2026-10-05):**
      Implementação completa da especificação arquitetural `docs/superpowers/specs/2026-10-03-atendimento-humano-transbordo-design.md`:
      - Banco de Dados (Alembic 0021): Adicionadas colunas `atendente_id`, `atendente_nome`, `motivo_escalonamento`, `prioridade`, `escalado_em` em `conversas` e `atendente_nome` em `conversa_mensagens` (papel `"atendente"`).
      - Serviço com Lock Atômico (`atendimento_service.py`): Reivindicação concorrente atômica (`claim_conversa`) evitando que dois atendentes assumam o mesmo chat (HTTP 409 em colisão).
      - Pausa Estrita de IA (Zero Custo): Interceptação no chat SSE durante `aguardando_humano` e `em_atendimento_humano`, persistindo as mensagens do cliente sem invocar LLM (0 tokens consumidos).
      - Gatilhos de Transbordo: Automático via monitor de tom (frustração, prioridade 5) e solicitação direta no chat widget (`POST /api/chat/conversations/{id}/transbordo`).
      - REST API Administrativa: Endpoints `/api/admin/atendimento` (`/fila`, `/meus-chats`, `/{id}/claim`, `/{id}/mensagem`, `/{id}/close`) protegidos por `require_admin`.
      - Frontend Central de Atendimento: Página `/admin/atendimento` em 3 colunas (Fila de Espera, Meus Chats Ativos e Painel de Contexto do Cliente com dados cadastrais e compras) e link no `AdminGearMenu.tsx`.
- [x] **Conversão de Reserva para Venda com Comprovação Multimodal (2026-10-05):**
      Implementação completa da especificação e plano (`docs/superpowers/specs/2026-10-05-conversao-reserva-venda-design.md` e `docs/superpowers/plans/2026-10-05-conversao-reserva-venda.md`) cobrindo as 5 modalidades por canal de efetivação:
      - Banco de Dados (Alembic 0022): Novas colunas em `pedidos` (`comprovante_url`, `tipo_conversao`, `convertido_em`, `convertido_por`, `llm_parecer`) e novos status (`venda_concluida`, `pagamento_divergente`).
      - Serviço `ComprovanteEvaluator`: Auditoria multimodal de PDFs (via `pypdf`), imagens (visão/OCR) e texto estruturado com cálculo determinístico de divergência.
      - Modo 1 (Admin - Manual Simples): Endpoint `POST /api/admin/pedidos/{id}/converter-manual-simples` para baixa direta pelo operador (`manual_simples`).
      - Modo 2 (Admin - Manual com IA): Endpoints `POST /api/admin/pedidos/{id}/analisar-comprovante` e `POST /api/admin/pedidos/{id}/confirmar-conversao` para auditoria assistida com parecer e validação humana (`manual_padrao`).
      - Modo 3 (Admin - Automática via Upload): Endpoint `POST /api/admin/pedidos/{id}/converter-auto-admin` com validação autônoma por IA e tratamento de divergências (`auto_admin`).
      - Modo 4 (Chat - Cliente / Assistente Virtual): Conversão automática em tempo real no chat a partir de comprovante em texto ou imagem para qualquer reserva ativa (`auto_chat`), agnóstica a quantidade de itens ou descontos.
      - Modo 5 (MCP B2B Tool): Tool `@server.tool(name="converter_reserva_venda")` no servidor MCP corporativo e suporte no cliente independente Streamlit (`cliente-b2b`) com `auto_mcp_b2b`.
      - Frontend Administrativo: Interface `/admin/pedidos` com filtros por status, KPIs de faturamento, busca rápida e modal de conversão multimodal integrado com atalho no `AdminGearMenu.tsx`.
- [x] **Agente Analítico de Gráficos Dinâmicos: eliminar fallback hardcoded
      + introspecção automática de esquema (achado de 2026-10-06, revisão da
      "Correção de Precisão" de 2026-10-05, implementado em 2026-10-06):**
      decisão registrada em
      `docs/ARCHITECTURE.md` §5 ("Agente Analítico de Gráficos Dinâmicos").
      Substitui a parte deste item que falava em só corrigir
      `vendas_produtos_quantidade`/`vendas_produtos_valor`/
      `vendas_por_categoria`/`vendas_categoria_quantidade` em
      `chart_generator.py` — o objetivo real é que o LLM formule o SQL a
      partir do pedido em linguagem natural usando conhecimento real do
      esquema do banco, sem cair num fallback de consulta hardcoded quando
      falhar (achado concreto do motivo da imprecisão: o esquema escrito à
      mão em `safe_sql.get_catalog_schema_prompt()` não listava
      `venda_concluida` como valor de `pedidos.status`, só
      `reservado/aprovado/cancelado` — o LLM nunca tinha como filtrar venda
      efetivada corretamente).
      1. `analytics_agent.process_dynamic_chart_request`: remover o passo 3
         (fallback para `chart_generator.execute_chart_aggregation`) do
         caminho de geração de gráfico **novo** — se o Text-to-SQL falhar
         (LLM indisponível, SQL rejeitado pela validação de segurança, ou
         zero linhas), devolver `chart=None` com explicação do motivo em
         vez de um gráfico hardcoded potencialmente incorreto.
      2. Orquestrador: quando `chart=None`, responder ao admin com a
         explicação em vez de seguir silenciosamente tentando casar outras
         intenções (achado lateral: hoje isso já acontece em erro não
         tratado, sem nenhum aviso ao admin).
      3. `safe_sql.get_catalog_schema_prompt`: trocar o texto Markdown
         escrito à mão por introspecção real do banco (`sqlalchemy.inspect`,
         dialect-agnostic — Postgres em produção, SQLite nos testes),
         restrita à mesma whitelist `ALLOWED_TABLES`. Colunas tipo-enum sem
         `CHECK` no banco (ex.: `pedidos.status`) continuam com notas
         semânticas curadas à mão, à parte da introspecção automática.
      4. `chart_generator.execute_chart_aggregation`/`SUPPORTED_QUERIES`
         **removidos por completo** (não só desativados) — plano inicial era
         manter só para o refresh de gráficos antigos salvos com `query_key`
         fixa, mas o desenvolvedor confirmou que nenhum gráfico desses
         existe em uso; sem dado real pra migrar, não fazia sentido manter o
         código. `chart_generator.py` fica só com `detect_chart_request`
         (gate de intenção). O terceiro ramo do refresh em
         `app.api.admin_charts` (que recalculava via `query_key` fixa)
         também foi removido — `sql_query` fora de `dynamic_sql:`/
         `dynamic_user_data` simplesmente não é recalculado.
      As duas correções de precisão originais (filtrar `venda_concluida`;
      "vendas por categoria" somar vendas reais em vez do catálogo) foram
      implementadas antes dessa remoção ter sido decidida — ficam só
      registradas em `docs/ARCHITECTURE.md` §5 como histórico do bug, já que
      o código onde viviam não existe mais.
      Achado lateral removido no mesmo commit: `chart_generator.
      generate_and_persist_chart` já era código órfão antes de hoje (só os
      próprios testes do módulo chamavam; nenhum caminho de produção).
      Testes: `tests/test_safe_sql.py`, `tests/test_analytics_agent.py`,
      `tests/test_chart_generator.py`, `tests/test_admin_charts_api.py`,
      `tests/test_chat_chart_card.py`. `docs/Manuais/
      PROMPTS_E_INSTRUCOES_LLM.md` e `docs/Manuais/HOWTO_ADMINISTRADOR.md`
      atualizados.
- [x] **Métricas de Chat em Tempo Real (`admin_metrics.py`, achado de
      2026-10-05, implementado em 2026-10-06):** código independente do item
      acima (não importa nada de `chart_generator`/`analytics_agent`/
      `safe_sql` — tela fixa, sem interface conversacional, "Text-to-SQL
      dinâmico" não se aplica aqui por desenho). Decisão registrada em
      `docs/ARCHITECTURE.md` §5.
      - **Conversas ativas:** a consulta de tokens/custos deixou de exigir
        `Conversa.status == "encerrada"` — agora é uma consulta própria
        sobre `ConversaMensagem`, conta qualquer mensagem já respondida no
        período, conversa aberta ou não. O KPI "Chats Encerrados" continua
        exigindo fechada (é o que ele mede de propósito, não mudou).
      - **Agrupamento por Data de Mensagem:** tokens/custos agora bucketam
        por `ConversaMensagem.criada_em`; "Chats Encerrados" continua
        bucketado por `Conversa.encerrada_em` — são duas consultas e dois
        agrupamentos independentes agora, cada um na data que lhe pertence.
      Testes novos/atualizados em `tests/test_admin_metrics_ai_usage.py` (o antigo `test_admin_metrics_api.py` foi reescrito sobre o ledger). Doc de
      usuário atualizado em `docs/Manuais/HOWTO_ADMINISTRADOR.md`.
- [x] **MCP B2B (`converter_reserva_venda`, Modo 5) sem LLM/visão nenhuma
      (achado de 2026-10-06, implementado em 2026-10-06):** decisão
      registrada em `docs/ARCHITECTURE.md` §4 (gap 3) — achado ao revisar se
      as mudanças de comprovante/visão chegaram no MCP B2B e no cliente de
      demonstração do revendedor (`cliente-b2b/`). `create_b2b_mcp_server`
      (`app.mcp_server.b2b`) instanciava `ComprovanteEvaluator()` sem
      nenhum argumento — nem `llm_client`, nem visão local/externa — então
      essa ferramenta nunca usou LLM nenhum (só o fallback heurístico por
      regex) e nunca teve fallback de visão para comprovante em imagem,
      ficando pior que o chat antes mesmo da correção do item acima.
      `cliente-b2b/` não precisou de nenhuma mudança — é um cliente fino
      que só repassa o arquivo/texto pro servidor via chamada de
      ferramenta, toda a avaliação acontece do lado do servidor MCP.
      1. `create_b2b_mcp_server` ganhou `local_client`/`external_client`
         opcionais (mesmo padrão `OllamaClient`/`OpenRouterClient` do resto
         do projeto); `converter_reserva_venda` monta o `ComprovanteEvaluator`
         com a mesma política de custo mínimo (texto/OCR → visão local →
         visão externa) do chat e do admin.
      2. `scripts/run_mcp_b2b_server.py` (processo separado do FastAPI
         principal, não herda `app.state`) passou a instanciar os dois
         clientes a partir de `Settings` (mesmos campos que `app.main` usa)
         e repassar para `create_b2b_mcp_server`.
      Testes novos em `tests/test_mcp_converter_reserva.py` (LLM local
      chamado quando disponível; visão local antes da externa para
      comprovante em imagem; fallback para externa quando a local falha).
      Parâmetros opcionais com default `None` — os testes existentes que
      não passam clientes continuam no mesmo fallback heurístico de antes,
      comportamento inalterado.
- [x] **Unificar política de custo mínimo em processamento de imagem de
      documento (achado de 2026-10-06, implementado em 2026-10-06):** decisão
      registrada em `docs/ARCHITECTURE.md` §4 — para comprovante/pagamento/
      nota fiscal e para folder/página de catálogo (cadastro de produto),
      ordem de tentativa: (1) OCR local + LLM local sobre o texto; (2) se o
      OCR não render texto útil ou a interpretação local falhar, **visão
      local** via Ollama reaproveitando o `LOCAL_MODEL_NAME` já residente
      (sem modelo adicional); (3) só então fallback para visão externa
      (OpenRouter). O fluxo de identificação de produto por imagem qualquer
      já seguia "interno antes de externo" desde a Fase 3, não mudou. Três
      frentes implementadas:
      1. `OllamaClient.describe_image()` (`app.router.ollama_client`) —
         método novo (antes só texto): checa capability `vision` via
         `GET /api/show` antes de mandar a imagem (levanta
         `VisionModelIndisponivelError`, movida para `app.router.llm_client`
         e compartilhada com `OpenRouterClient`, se o modelo ativo não tiver
         visão — trata o caso de o admin trocar `LOCAL_MODEL_NAME` em
         runtime para um modelo só-texto), chama `POST /api/generate` com
         `images`, `think: false`. Testes em `tests/test_ollama_client.py`.
      2. `ComprovanteEvaluator.avaliar_documento` (`app.services.
         comprovante_evaluator`) reordenado para OCR-primeiro (antes, com
         `vision_client` presente, ia direto para visão, pulando o OCR) e
         ganhou `local_vision_client`, tentado antes do `vision_client`
         externo; religado em `processar_conversao_comprovante`
         (`app.router.sales_catalog`, antes só com `llm_client`) e nos dois
         endpoints de `app.api.admin_pedidos_conversao`. Tokens da chamada
         de visão (local e externa) agora contam em `ParecerComprovante`.
         Testes em `tests/test_comprovante_evaluator.py`.
      3. `extract_catalog_stream` (`app.catalog_extractor.extractor`) —
         branch de imagem avulsa (antes sempre `provider_usado="external"`
         direto) ganhou OCR + extração local, depois visão local, antes do
         fallback externo; `provider="external"` explícito do admin continua
         pulando direto para o externo, igual já fazia para páginas de PDF.
         Testes em `tests/test_catalog_extractor.py`.
      Prompts de visão (comprovante e catálogo) sem alteração de texto, só de
      roteamento — catalogados em
      `docs/Manuais/PROMPTS_E_INSTRUCOES_LLM.md` com a nota de onde cada um
      agora é chamado. Suíte completa (993 testes) e lint (`ruff check`/
      `ruff format`) verificados nos arquivos alterados.
- [x] Corrigir o `EXTERNAL_VISION_MODEL_NAME` quebrado no `.env` (achado de
      2026-10-06 ao testar visão: `qwen/qwen3.8-27b:free` devolve 404 do
      OpenRouter — "model unavailable for free") — trocado para
      `google/gemma-4-31b-it:free`, o mesmo default já documentado em
      `.env.example` (drift só no `.env` local, nunca commitado — ver
      `.gitignore`). Validado ao vivo: devolve 429 (rate limit temporário do
      provedor gratuito, já tratado com retry/backoff em
      `OpenRouterClient.describe_image`), não mais 404 (modelo inexistente).

- [x] Zerar `ruff check` em `backend/migrations/` (2026-10-14) — a limpeza de
      lint de 2026-10-13 (commit `d678118`) rodou `ruff format tests/ src/` e
      `ruff check src/ tests/`, então `migrations/` nunca foi formatado nem
      checado e guardava 11 violações de E501. `ruff format migrations/`
      resolveu todas (6 arquivos). A conclusão registrada na época — "as
      violações restantes são dados de teste inevitáveis" — era falsa duas
      vezes: as 12 daquele dia estavam em `tests/` e foram corrigidas na
      mesma sessão, e estas 11 eram de outro conjunto, invisível por causa do
      `ruff check` com caminho fixo. Auditoria por AST dos 34 arquivos do
      commit confirmou que nenhum literal de fixture mudou (só duas
      docstrings reescritas). Agora o comando é `ruff check .` a partir de
      `backend/`, sem subconjunto de caminhos, para nenhum diretório se
      esconder.
- [x] Zerar `react-hooks/set-state-in-effect` no frontend (2026-10-14) — 15
      erros em 12 arquivos, metade do checklist de lint de
      `docs/CONVENTIONS.md` que a limpeza de 2026-10-13 (só backend) não
      cobriu. Divididos em: 5 flags de hidratação (`hasHydrated`/`mounted`)
      trocados pelo hook novo `useEstaNoCliente()`; 1 input controlado
      (`CatalogPriceInput`) migrado para ajuste de estado durante o render;
      e 9 efeitos de carga de dados, onde o `setState` síncrono real
      (`setLoading(true)`, `setError(null)`, `else { setLoading(false) }`,
      `setDetalhes(null)`) saiu para o estado inicial, para valores derivados
      ou para o handler do evento. Isso inclusive eliminou a classe do bug
      "fica rendering" para visitante não-admin em `/admin/dashboards`, que
      antes dependia de o efeito re-rodar. O resíduo em 6 efeitos é falso
      positivo da regra (o `setState` só ocorre depois de `await` sobre
      função `async` importada, que a regra não resolve) e ficou com
      `eslint-disable-next-line` justificado linha a linha. Convenções novas
      em `docs/FRONTEND.md` §6. Verificado: `tsc --noEmit` limpo (também
      corrigiu 4 erros de tipo em `tests/lib/utils/exportMetrics.test.ts`,
      onde a fixture usava `null` num campo `number | undefined` que o
      `?? undefined` de `chatMetrics.ts` nunca produz), 440 testes Vitest
      passando, 0 diretivas `eslint-disable` não usadas. Restam no frontend
      27 erros pré-existentes de outras regras (`no-explicit-any` ×22,
      `no-unescaped-entities` ×4, `no-this-alias` ×1) e 68 arquivos fora do
      padrão do Prettier — limpeza separada, fora desta tarefa.
- [x] Zerar o inventário de erros restante do repositório inteiro
      (2026-10-14) — 13 itens levantados na sessão anterior, todos resolvidos:
      - **Frontend ESLint: 27 erros + 12 warnings → 0.** `no-explicit-any`
        ×22 eliminado com tipos de verdade, não `unknown` solto: criado
        `lib/types/charts.ts` (`ChartCellValue`/`ChartRow`/`ChartFormat`/
        `ChartConfig`) como fonte única de `AdminChartData`, `ChartRenderer`,
        `lib/api/charts.ts` e `ChatCardGrafico` (que duplicava a forma
        inline), tooltip do Recharts tipado por `TooltipContentProps`, e os 5
        `catch (err: any)` de `/admin/dashboards` passaram para o idioma do
        repositório (`err instanceof Error ? err.message : …`). Os tipos
        novos revelaram 3 erros de `tsc` que o `any` escondia
        (`format: string` em `CreateChartModal` e em fixture de teste,
        `Record<string, unknown>[]` no card do chat). `no-unescaped-entities`
        ×4, `no-this-alias` ×1 (passa `this` por argumento em vez de
        aliasar) e `no-unused-vars` ×2 resolvidos; `exhaustive-deps` ×2 por
        `useCallback` estável + filtros em `useRef` (agendamentos) e
        dependência do objeto inteiro (`ProductFormModal`); `no-img-element`
        ×8 documentado por site — `next/image` exige `remotePatterns` de
        build-time e o host do backend só existe em runtime
        (`getApiBaseUrl()`), além de `blob:` no preview de upload.
      - **Prettier: 68 arquivos → 0** (`prettier --write .`).
      - **`cliente-b2b/` entrou no lint.** O pacote não tinha `[tool.ruff]`
        nenhum, então nunca era verificado; com o mesmo conjunto de regras do
        backend apareceram 46 violações (E501 ×37, I001 ×6, F401 ×2,
        UP035 ×1), todas corrigidas — 16 testes seguem passando no `.venv`
        próprio. Convenção atualizada em `docs/CONVENTIONS.md`.
      - **Warnings da suíte do backend: 18 → 0.** (1) `SAWarning: DELETE
        statement on table 'produto_descontos_volume' expected to delete 1
        row(s); 0 were matched` — `deletar_produto` apaga os filhos por
        `DELETE` explícito e depois `session.delete(produto)` fazia o cascade
        `delete-orphan` tentar apagar de novo as linhas já carregadas por
        `selectinload`; resolvido expirando as coleções antes do delete.
        (2) `RuntimeWarning: coroutine 'AsyncMockMixin._execute_mock_call'
        was never awaited` em 7 testes — diagnosticado com um plugin que
        retém as coroutines de AsyncMock e inspeciona `cr_frame` no fim da
        sessão (a linha do aviso é onde o GC rodou, não onde o bug está): o
        `local_client=AsyncMock()` fazia o Monitor de Tom e o
        `ComprovanteEvaluator` chamarem o LLM falso, e `res.text.strip()`
        sobre um AsyncMock deixava a coroutine órfã; os testes agora
        declaram o que cobrem (`tone_monitor_enabled=False`, cliente sem
        `generate`/`chat`). (3) Avisos de terceiros sem ponto de chamada
        nosso (Qdrant local ×2, alias de `anyio` no `TestClient`,
        `HTTP_422_UNPROCESSABLE_ENTITY` do FastAPI) silenciados com
        justificativa em `filterwarnings`.
      - **Grafo do graphify completo.** Os "syntax errors" em
        `frontend/app/page.tsx` e `RuntimeSettingsForm.tsx` não eram do
        projeto: o parser TSX do tree-sitter falha num `&` literal em texto
        JSX e num argumento após argumento de tipo quebrado em várias linhas
        (`vi.importActual<typeof import("…")>(`). Varredura de todo o
        frontend achou **17** arquivos com nó `ERROR` (o graphify só avisava
        de 2) — 26 `&` viraram `&amp;` (neutro no render), 3 tipos
        `import("…")` inline viraram import de topo em `lib/api/
        adminProducts.ts` e 2 testes ganharam alias de tipo do módulo.
        Agora 0 arquivos com `ERROR`, e `graphify update` não emite mais
        aviso de extração parcial nem de rótulos de comunidade defasados.
      - **Índice do GitNexus** reindexado (9.686 nós, 16.994 arestas).

      Verificado ao fim: `ruff check .` limpo em `backend/` e em
      `cliente-b2b/`; 1032 testes do backend passando com 0 warnings;
      `tsc --noEmit`, `eslint .`, `prettier --check .` limpos, 440 testes
      Vitest passando e `next build` com rc=0.

- [x] Fechar o modal do chat ao clicar num card rico com link (2026-10-14) —
      bug reportado pelo usuário: ao clicar no card de produto a página
      `/produtos/[id]` abria corretamente, mas o modal continuava na frente,
      cobrindo o destino. Causa: o `ChatWidget` é montado no layout raiz, então
      o `isOpen` do `useChatStore` sobrevive à navegação do `next/link`. O
      `ChatChartCard` já fechava o modal no `onClick`, mas `ProductCard`,
      `QuoteCard` e `AppointmentCard` não — passaram a chamar
      `useChatStore.getState().close()` (e por isso viraram `"use client"`).
      `DocumentDownloadCard` ficou de fora de propósito: usa `<a download>` e
      não navega, então o chat segue aberto. 3 testes novos (um por card),
      reaproveitando o mock de `next/link` que o teste do `ChatChartCard` já
      usava — 443 testes Vitest passando. Documentado em `docs/FRONTEND.md` §3.

- [x] Devolver o foco à caixa de mensagem do chat após enviar (2026-10-14) —
      pedido do usuário. O `<input>` é desabilitado durante o envio
      (`controlsDisabled = isSending || isRecording`) e o clique no botão
      "Enviar" move o foco para o botão, então o cursor não voltava para a
      caixa. O `ChatModal` passou a marcar o pedido num `useRef` no `onSubmit`
      e um efeito chama `inputRef.current?.focus()` quando os controles
      reabrem — cobre clique e Enter, e também o caminho de erro. Teste de
      regressão novo em `tests/components/ChatModal.test.tsx` (verificado que
      falha sem a correção): 444 testes Vitest passando. Documentado em
      `docs/FRONTEND.md` §3.

- [x] Abrir o chat já na última mensagem e manter o foco na caixa em qualquer
      ação (2026-10-14) — pedido do usuário, estende o item anterior. (1) O
      scroll suave existente roda no commit em que o modal monta, com a lista
      ainda sem altura, e a animação é descartada: a conversa abria no topo.
      Efeito novo com dep `[open]` faz o salto instantâneo (`behavior: "auto"`,
      `block: "end"`) dentro de um `requestAnimationFrame` duplo. (2) O refoco
      deixou de depender de uma flag de envio e passou a valer sempre que os
      controles reabrem; os botões que não desabilitam o `<input>` (exportar
      CSV/JSON, remover/selecionar imagem, fechar banner, tentar novamente,
      atendente, encerrar, limpar histórico) chamam `focarCaixaMensagem()`.
      2 testes novos (verificado que falham sem a correção) e o teste
      "não força scroll a cada poll de 4s" passou a medir a linha de base
      depois do salto da abertura: 446 testes Vitest passando. Documentado em
      `docs/FRONTEND.md` §3.

- [x] Condicionar o foco automático do chat ao tipo de ponteiro (2026-10-14) —
      ajuste do item anterior depois de revisar a prática dos chats de
      mercado. O critério virou *devolver* foco (o usuário estava compondo)
      x *tomar* foco (o usuário não pediu para digitar): devolver é
      incondicional, tomar só acontece em `matchMedia("(pointer: fine)")`,
      porque em touch o teclado virtual esconde a última mensagem. Na prática:
      envio/áudio/erro e as ações da própria composição seguem incondicionais;
      a abertura do chat e as ações secundárias usam
      `focarCaixaMensagemSePonteiroPreciso()`. O scroll da abertura continua
      incondicional. Todos os `focus()` ganharam `{ preventScroll: true }`.
      3 testes novos com stub de `matchMedia` (o `jsdom` não o implementa, por
      isso os testes de desktop não precisam de stub): 449 testes Vitest
      passando, `next build` rc=0. Documentado em `docs/FRONTEND.md` §3.

- [x] Auditoria de coerência da documentação das ferramentas de grafo
      (2026-10-14) — a varredura foi feita pelo próprio `graphify query`, que
      achou dois pontos que os greps anteriores não acharam. Quatro correções:
      (1) duas referências órfãs à "regra 13" do `CLAUDE.md`, que deixou de
      existir ao virar seção — `.claude/skills/proximo-passo/SKILL.md` e
      `.claude/agents/mvp-task.md` agora citam o item 9 do checklist;
      (2) a regra "preservar o `CLAUDE.md`" existia só no manual do repowise,
      embora `graphify install` e `gitnexus setup` também escrevam em
      `CLAUDE.md`/`.claude/` — virou a seção "Ferramentas que escrevem nos
      arquivos de regras" em `docs/CONVENTIONS.md`, com a flag de cada
      instalador, a regra dos marcadores de conteúdo gerado e a de não
      versionar hook com caminho absoluto; o manual do repowise aponta para
      lá; (3) `docs/Manuais/graphify-manual.md` criado — era a única das
      quatro ferramentas locais sem manual, e o desligamento do rebuild por
      hook (`GRAPHIFY_SKIP_HOOK=1`, 2026-10-14) não estava documentado em
      lugar nenhum; registrado na tabela do `CLAUDE.md`; (4) o `CLAUDE.md`
      falava de "três arquivos de regras" e existe um quarto,
      `frontend/CLAUDE.md` → `frontend/AGENTS.md`, gerado pelo `next dev` —
      documentado como gerado, para ninguém tentar editá-lo.
      Verificado também que `_status_graphify` (`admin_ferramentas.py:84-107`)
      não promete rebuild automático, então o painel `/admin/ferramentas`
      segue coerente com o hook desligado.

- [x] Cobrir em Playwright as quatro mudanças de interação do chat
      (2026-10-14) — elas tinham ido para `master` validadas só em jsdom, e
      justamente as mais sensíveis a navegador real. Ambiente subido com
      `./g.sh` (Postgres/Qdrant, backend 8000, frontend 3001, Ollama, os dois
      MCPs, Caddy): a suíte e2e existente passou 10/10, confirmando que nada
      quebrou, mas nenhum daqueles testes exercitava as mudanças novas. Criado
      `frontend/tests/e2e/chat-interacao.spec.ts` com 4 casos — card rico
      navega e fecha o modal, foco volta à caixa após enviar, abertura salta
      para a última mensagem (`toBeInViewport`), e foco na abertura em
      ponteiro preciso. Verificado que os 4 falham com `ChatModal.tsx` e
      `cards/ProductCard.tsx` revertidos a `028fed7`. Total: 14 testes e2e.
      Pendência consciente: o caso touch continua só em Vitest (exigiria um
      projeto `devices["Pixel 5"]` no config, mudança de escopo).

- [x] Deriva de documentação: resíduo real corrigido e gate no checklist
      (2026-10-15) — `repowise doc-drift` (ferramenta que existia e nunca
      havia sido usada) apontou 71 achados em 25 documentos. Triagem: 54 estão
      em `docs/superpowers/plans|specs/`, documentos datados de design em que
      citar arquivo renomeado depois é história correta; e boa parte dos 17 em
      documentos vivos são menções deliberadas ao que a consolidação de
      2026-09-28 apagou ("do antigo `MANUAL_...`", "na consolidação de…") —
      falso positivo, a prosa já diz que o arquivo não existe. Resíduo real,
      corrigido: (1) `docs/ARCHITECTURE.md` descrevia em presente "Novo módulo
      `app.rag.product_sync`" (`sync_produto_no_rag`/`remover_produto_do_rag`)
      que a decisão de 2026-10-03 descontinuou e que foi removido do disco em
      2026-10-04 — a entrada de 2026-09-29 agora está marcada como SUPERADA,
      apontando para a decisão que a invalidou, e o texto fica como registro;
      (2) `CLAUDE.md` e `docs/AGENTIC_WORKFLOW.md` mandavam navegar por
      `graphify-out/wiki/index.md`, que não existe e **nunca vai existir** —
      o `graphify --help` não tem comando que gere wiki; referência removida
      dos dois. Gate novo: item 11 do checklist roda `doc-drift --check` com
      os cinco `--kind` (sem `--kind symbol` ele não checa referência a
      símbolo, que foi justamente a que achou o módulo fantasma) contra
      `.doc-drift-baseline.json`, que aceita os 72 achados atuais e falha só
      em deriva nova. Verificado nos dois sentidos: rc=1 ao inserir uma
      referência quebrada de propósito, rc=0 depois de revertê-la. Armadilha
      encontrada e documentada no próprio item 11: `--kind symbol` depende do
      índice do repowise — com o índice atrasado o comando vê 38 achados em
      vez de 72 e, se o baseline for gravado assim, as ~34 referências a
      símbolo voltam como deriva nova na execução seguinte e o gate falha sem
      nada ter mudado. O índice reflete o último commit, não o disco, então um
      `repowise update` simples não basta num checklist de pré-commit: o item
      manda `repowise update --working-tree`, que inclui as edições não
      commitadas — medido nos dois estados.

- [x] Refatoração Visual M3 Glass na Home e Catálogo de Produtos (2026-10-17,
      pedido explícito do usuário — ver
      `docs/superpowers/specs/2026-10-17-m3glass-visual-refactor-design.md` e
      `docs/superpowers/plans/2026-10-17-m3glass-visual-refactor.md`) —
      elevação visual da Home (`/`) e do Catálogo (`/produtos`) ao padrão
      corporativo de engenharia industrial inspirado no layout da M3 Glass
      Technologies (`m3glass.com`), mantendo 100% do domínio de Controle de
      Acesso, Segurança Eletrônica e Assistente Multimodal com IA:
      (1) Utilitários CSS em `frontend/app/globals.css` (`animate-marquee`,
      `bg-grid-pattern`, `glass-panel`); (2) `Header.tsx` com barra sticky
      glassmórfica (`backdrop-blur-md`), atalho de atendimento e CTA "Falar com
      Assistente IA", e `Footer.tsx` multi-coluna corporativo escuro;
      (3) Subcomponentes modulares na Home (`frontend/components/home/`):
      `HeroSlider.tsx` (carrossel interativo de 4 slides com `next/image` sobre
      ativos locais de `public/images/produtos/`), `TechMarquee.tsx` (faixa
      contínua de especificações técnicas), `CapabilitiesGrid.tsx` (bento grid
      das 4 frentes de engenharia), `HardwareReveal.tsx` (vitrine interativa por
      abas das 4 linhas de hardware com pré-preenchimento de mensagem no chat),
      `MetricCounters.tsx` (4 indicadores de autoridade e telemetria) e
      `ProcessSteps.tsx` (4 etapas numeradas `01` a `04` da jornada de
      implantação B2B); (4) `frontend/app/page.tsx` reestruturada integrando as
      6 seções modulares e CTA corporativo final; (5) `ProductCard.tsx` e
      `frontend/app/produtos/page.tsx` refatorados no estilo galeria técnica M3
      Glass com pílulas horizontais roláveis por categoria, resumo de
      especificações técnicas (`especificacoes_tecnicas`), badge de
      disponibilidade e integração com o Chat IA e Carrinho B2B, preservando
      intacto o contrato de `resolveImageUrl(rawUrl)` (1 argumento) e o
      placeholder `"Sem foto cadastrada"` como reflexo fiel do PostgreSQL/Qdrant.
      Cobertura: 8 suítes unitárias novas em `frontend/tests/unit/` (85
      arquivos de teste / 469 testes Vitest passando, ESLint e Prettier limpos).

- [x] Extração de helpers no backend (2026-10-17, refatoração conduzida no
      Amazon Q Developer CLI) — quebra de funções longas em `orchestrator.py`
      (`_buscar_candidatos_com_historico`, `_resolver_sem_produto_especifico`,
      `_persistir_agendamento`, `_confirmar_agendamento`), `api/chat.py`
      (`_processar_ocr_documento`, `_decodificar_comprovante`,
      `_despachar_escalonamento`, `_router_decision_para_done_data`),
      `api/admin_products.py` (`_processar_imagem_catalogo`), `mcp_server/b2b.py`
      e `main.py` (`_resolver_email_cliente`). Sem mudança de comportamento: as
      suítes de `router`, `chat`, `b2b` e `admin_products` passam sem alteração
      de asserção. **Perda a recuperar:** a extração em `orchestrator.py` levou
      43 linhas de comentário com o histórico das correções de 25–29/09
      (cenário V8 do teste local, o caso "possui detalhes?" depois da imagem, o
      motivo de seguir para o LLM sem candidatos) — os docstrings dos helpers
      guardam a versão condensada, mas as datas e os cenários medidos saíram.

- [x] Extração de helpers no frontend guiada pelo `get_health` do Repowise
      (2026-10-18) — `app/admin/metricas/page.tsx` (`useMetricas`,
      `AcessoRestrito`, `CabecalhoMetricas`, `ResumoAtendimento`,
      `SecoesMetricas`; preserva o descarte de respostas fora de ordem por
      `requestIdRef`), além de `ProductCard`/`ProdutoDetalhePage`
      (`productCardHelpers`, `useProduto`) e `app/agendamentos/page.tsx`
      (`AgendamentosDeslogado`, `CabecalhoAgendamentos`, `ErroAgendamentos`,
      `ListaVazia`, `AgendamentoCard`, `DialogoDesmarcar`; componente principal
      de 245 para ~114 linhas, markup idêntico) e `extractCatalogStream` em
      `lib/api/adminProducts.ts` (`buildCatalogFormData`,
      `dispatchCatalogEvent`, `readCatalogStream`; CC 17 → função só com
      requisição e erros) e `app/pedidos/page.tsx` (`LoginRequired`,
      `PedidosHeader`; `PedidosPageContent` de 128 para ~40 linhas, markup
      idêntico). Sem mudança de comportamento. No
      mesmo passo, `tsc --noEmit` voltou a passar limpo: `Tooltip.tsx`
      (`RefObject<HTMLElement | null>`) e mocks desatualizados em quatro
      testes. 714 testes Vitest passando.

- [x] `app/produtos/page.tsx` (achados `get_health`: método grande, 285
      linhas, e complexo, CC 17) — estado e efeitos (debounce, categorias,
      busca paginada com guarda `isMounted`) foram para
      `useProdutosCatalogo.ts`; o markup virou `CatalogoHeader`,
      `CatalogoConteudo` e `PaginacaoProdutos`, na mesma pasta. `ProdutosPage`
      ficou só com o zoom e a composição. Markup e comportamento idênticos;
      `tsc`, `eslint` e Vitest (28 testes das páginas de produtos) limpos.

- [x] `app/agendamentos/page.tsx` (2ª passada; achados `get_health`: CC 19 e
      91 linhas em `AgendamentosPage`) — estado, loader, efeito e cancelamento
      foram para `useAgendamentos.ts`; o banner e a escolha
      carregando/erro/vazio/lista viraram `BannerAgendamento` e
      `ListaAgendamentos`. Markup e comportamento idênticos; `tsc`, `eslint` e
      Vitest (8 testes das páginas de agendamentos) limpos.

- [x] `components/admin/products/ProductFormModal.tsx` (achados `get_health`:
      `ProductFormModal` com 319 linhas e CC 71) — os campos gerais e as
      imagens foram para `lib/hooks/useProductFormCampos.ts`; estoque por CD,
      descontos e compatibilidades (estado + handlers + `executarAcao`) para
      `lib/hooks/useProductFormExtras.ts`; o cabeçalho virou
      `ProductFormHeader`. O modal ficou com o efeito de carga/reset, o submit
      e a composição das abas. Comportamento idêntico; Vitest (570 testes de
      componentes), `tsc` e `eslint` limpos.

- [x] `components/admin/products/ProductFormModal.tsx` (2ª passada; achados
      `get_health`: CC 25 e 160 linhas em `ProductFormModal`) — validação e
      payload viraram a função pura `montarPayloadProduto` e o envio (saving,
      create/update, upload da imagem) o hook `useProductFormSubmit`, ambos em
      `lib/hooks/useProductFormSubmit.ts`; os quatro painéis condicionais
      viraram `ProductFormPainel`. O modal ficou com o efeito de carga/reset e
      a composição. Comportamento idêntico; 4 testes novos da função pura
      (`tests/lib/useProductFormSubmit.test.ts`), `tsc` e `eslint` limpos.

- [x] `components/admin/LocalModelsTable.tsx` (achados `get_health`:
      `LocalModelsTable` com 171 linhas, `LocalPresetCard` CC 12 e
      `LocalModelCard` CC 11) — estado e ações (ativar, desinstalar, baixar
      preset) foram para `lib/hooks/useLocalModelsAcoes.ts`; os cards e os
      presets para `LocalModelCards.tsx` (com `AcoesModeloInstalado`,
      `AcaoPreset`, `SeloAtivoInstalado` e helpers de classe/rótulo); o banner
      e o modal de confirmação para `LocalModelsPartes.tsx`. A tabela ficou só
      na composição. Comportamento idêntico; os 7 testes do componente, `tsc`
      e `eslint` nos arquivos tocados limpos.

- [x] `app/admin/ferramentas/page.tsx` (achados `get_health`: CC 17 e 112
      linhas em `AdminFerramentasPage`) — estado, carga, atualização e efeito
      foram para `lib/hooks/useFerramentas.ts`; o bloco de acesso negado virou
      `AcessoRestrito`. A página ficou só com a guarda de perfil e a
      composição. Comportamento idêntico; Vitest (7 testes da página), `tsc`,
      `eslint` e `prettier` limpos.

- [x] `components/admin/products/CatalogImportModal.tsx` (achados
      `get_health`: 291 linhas e CC 54 em `CatalogImportModal`) — estado,
      colagem/arrastar de arquivos, extração em stream, seletor de foto e
      confirmação do lote foram para `useCatalogImport.ts`; os helpers puros
      (aceite de arquivo, chave, nome de colado, mapeamento de produtos da
      página e payload de confirmação) para `catalogArquivos.ts`. O modal
      ficou com a composição; `CatalogPriceInput`, `formatarMoedaInput` e
      `parseMoedaInput` seguem exportados dele. Comportamento idêntico; 33
      testes (modal + página de produtos), `tsc`, `eslint` e `prettier` limpos.
- [x] `CatalogImportModal.tsx`, segunda passada (achado residual `get_health`:
      124 linhas em `CatalogImportModal`, só JSX) — cabeçalho foi para
      `CatalogModalHeader.tsx` e a escolha da etapa (upload/extração/revisão)
      para `CatalogStepBody.tsx`; o modal consome o hook como um único objeto.
      Comportamento idêntico; 14 testes do modal, `tsc`, `eslint` e `prettier`
      limpos.
- [x] `app/admin/produtos/page.tsx` (achados `get_health`: 243 linhas e CC 19
      em `AdminProdutosPage`) — estado, carga, exclusão e modais foram para
      `lib/hooks/useAdminProdutos.ts` (junto com `calcularMetricas`,
      `contarPorCategoria` e `CATEGORIAS_PADRAO`); cabeçalho, cartões de métricas
      e filtros para `components/admin/products/ProdutosPageParts.tsx`. A página
      ficou só com a composição. Removido o bloco de breadcrumb comentado.
      Comportamento idêntico; 28 testes das páginas de produtos, `tsc`,
      `eslint` e `prettier` limpos.
- [x] `components/admin/CollectionFormModal.tsx` (achados `get_health`: 293
      linhas e CC 13 em `CollectionFormModal`; CC 14, 62 linhas e condição com 3
      operadores em `handleSubmit`; exceção engolida) — os 21 `useState` viraram
      um objeto de valores em `lib/hooks/useCollectionForm.ts` (estado, reset,
      índices de payload, envio); a montagem do payload e as regras
      (`montarPayload`, `chunkingInvalido`) foram para
      `components/admin/collectionFormPayload.ts`; nome, finalidade e métrica
      para `CollectionBasicFields.tsx`. A falha de ativação pós-criação, antes
      silenciosa, agora faz `console.warn` (continua não crítica). Comportamento
      idêntico; testes de `tests/components` (570), `tsc`, `eslint` e `prettier`
      limpos.
- [x] `app/conta/perfil/page.tsx` (achados `get_health`: 254 linhas e CC 18 em
      `PerfilPage`) — busca de pedidos foi para `lib/hooks/useRecentOrders.ts`;
      `OrderCard` e as seções (acesso restrito, cabeçalho, cartão do usuário,
      painel admin, cartão do chat, pedidos) para `components/perfil/`. A página
      ficou com a composição (38 linhas). Comportamento idêntico; 4 testes da
      página, suíte completa (726), `tsc`, `eslint` e `prettier` limpos.
- [x] `app/admin/atendimento/page.tsx` (achados `get_health`: CC 37, 190 linhas
      e bumpy road em `AdminAtendimentoPage`) — fila, chats, detalhes e os dois
      pollings (5s/3s) foram para `lib/hooks/useAtendimentoDados.ts`; claim,
      envio, finalizar e devolver à IA para `lib/hooks/useAtendimentoAcoes.ts`
      (finalizar/devolver compartilham `encerrar`). Telas de carregamento e
      acesso restrito viraram componentes no arquivo; a página ficou com a
      composição (109 linhas). Comportamento idêntico; 5 testes da página,
      `tsc`, `eslint` e `prettier` limpos.
- [x] `backend/src/app/api/chat.py` (achado `get_health`: 66 linhas em
      `send_message`) — pré-processamento de áudio/imagem + 422 foi para
      `_preprocessar_entrada` e o ramo de atendimento humano para
      `_responder_atendimento_humano`; os cabeçalhos SSE viraram `_HEADERS_SSE`.
      Comportamento idêntico (mesma ordem, mesmos cabeçalhos); `test_chat_api.py`
      (49), `ruff check` e `ruff format` limpos. Não alterados de propósito:
      os 13 `except Exception` são a fronteira "_seguro" (falha de memória/BD
      não derruba o chat; falso positivo) e as 4 listas longas de parâmetros
      (`_resolver_*`, `_finalizar_troca`, `_preprocessar_imagem`) são sinais de
      design de baixo impacto cuja troca por objeto de parâmetros só geraria
      churn num arquivo bug magnet.

- [x] `components/admin/RuntimeSettingsForm.tsx` (achados `get_health`: 295
      linhas em `RuntimeSettingsForm`, CC 16 em `handleSubmit`, CC 10 em
      `carregar`) — estado, carga, envio e ações de VRAM foram para
      `lib/hooks/useRuntimeSettingsForm.ts` (campos agrupados num objeto, com
      `camposDeSettings` e `montarPayload` puras); banner, rodapé e tela de
      carregamento viraram componentes no próprio arquivo. O formulário ficou
      só com a composição das seções. Comportamento idêntico; Vitest (13
      testes), `tsc`, `eslint` e `prettier` limpos.

- [x] `app/admin/modelos/page.tsx` (achado `get_health`: 139 linhas em
      `ModelosPage`) — estado e carga dos modelos locais foram para o hook
      `useModelosLocais` no próprio arquivo; o cartão com título/descrição
      repetido nas abas virou `PainelCard` e a aba de modelos locais
      `PainelModelosLocais`. A página ficou com a composição. Comportamento
      idêntico; Vitest (5 testes da página), `tsc` e `eslint` limpos.

- [x] `components/admin/DocumentsTable.tsx` (achados `get_health`:
      `DocumentsTable` com 224 linhas e CC 24) — filtros, exclusão e estado
      dos modais foram para `lib/hooks/useDocumentsTable.ts` (o filtro virou
      a função `passaNoFiltro`, com early returns); tabela e estado vazio
      para `DocumentsTableRows.tsx`; o modal de exclusão virou
      `ExcluirDocumentoModal`. Comportamento idêntico; Vitest (10 testes),
      `tsc`, `eslint` e `prettier` limpos.

- [x] `components/admin/PullModelForm.tsx` (achados `get_health`:
      `PullModelForm` com 220 linhas e CC 15, `retomarSeNecessario` CC 9) —
      download, polling e retomada foram para `lib/hooks/usePullModel.ts`
      (`aplicarStatus`, `tratarFalhaDePolling` e `encerrarPull` separam os
      ramos); o preview `hf.co/...` para `lib/hooks/useHfPreview.ts`; campo,
      progresso e erro para `PullModelParts.tsx`. O componente ficou na
      composição. Os dois `catch` de `localStorage` seguem sem tratamento de
      propósito (falso positivo: o download não depende dele). Comportamento
      idêntico; Vitest (13 testes), `tsc` e `eslint` limpos.

- [x] `app/pedidos/historico/page.tsx` (achados `get_health`: CC 12 e 69
      linhas em `HistoricoPedidosContent`) — email alvo, carga dos pedidos e
      efeito foram para `app/pedidos/historico/useHistoricoPedidos.ts`; o
      cabeçalho virou `CabecalhoHistorico`. O componente ficou só com a guarda
      de login e a composição. Comportamento idêntico; Vitest (3 testes da
      página), `tsc`, `eslint` e `prettier` limpos.

- [x] `app/admin/agendamentos/page.tsx` (achados `get_health`: CC 21, 158
      linhas e bumpy road em `AdminAgendamentosPage`) — estado, cargas,
      cancelamento e efeito foram para `useAdminAgendamentos`; o estado do
      modal manual para `useAgendamentoManual` (ambos em
      `lib/hooks/useAdminAgendamentos.ts`); o bloco de acesso negado virou
      `AcessoRestritoAgendamentos`. A página ficou só com a guarda de perfil e
      a composição. Comportamento idêntico (único detalhe: após criar visita
      manual o erro anterior é limpo antes do reload, não depois); Vitest (8
      testes das duas páginas), `tsc`, `eslint` e `prettier` limpos.

- [x] `components/admin/products/ProductListTable.tsx` (achados `get_health`:
      CC 24 em `ProductTableRow`, CC 20 e 112 linhas em `StockDetailBadge`,
      condicional com 3 operadores) — `StockDetailBadge` foi para arquivo
      próprio (`StockDetailBadge.tsx`) com `calcularCoords`, `StockTooltip` e o
      hook `useTooltipCoords`; a linha da tabela virou células
      (`CelulaFoto`, `CelulaNome`, `CelulaPrecos`, `CelulaMargem`,
      `CelulaAcoes`) e helpers puros (`classeMargem`, `somaEstoque`,
      `temImagemVetorizada`). Markup e comportamento idênticos; Vitest
      (570 testes de componentes), `tsc` e `eslint` limpos.

- [x] `ChatModal.tsx` (achado `get_health`: método grande, 134 linhas) —
      área de mensagens extraída para `components/chat/ChatMensagens.tsx`
      (banner de escalonamento, mensagens, boas-vindas e erro; `WELCOME_MESSAGE`
      passou para lá e segue reexportada por `ChatModal.tsx`) e os handlers que
      repetiam "executa + devolve foco" viraram o helper local `comFoco`.
      `ChatModal` de 134 para ~85 linhas, markup e comportamento idênticos.
      Vitest (570 testes de componentes), `tsc` e `eslint` limpos.

- [x] `ChatModal.tsx` decomposto em hooks (2026-10-18, achados do `get_health`:
      `ChatModal` 453 linhas/CCN 19, `submitMessage`, `submitAudio`) —
      `useChatEnvio` (envio de texto/áudio com os callbacks de streaming
      compartilhados, erro/retry e escalonamento), `useConversaHumanaPolling`,
      `useChatAcoes` (apagar histórico, encerrar, chamar atendente) e
      `useChatDropZone`, todos em `frontend/lib/hooks/`. Sem mudança de
      comportamento nem de API pública. 718 testes Vitest passando.
      Segunda passada (achados residuais `ChatModal` 203 linhas/CCN 13):
      `useChatFoco` (rolagem, salto inicial e devolução do foco),
      `ChatModalTitulo` e `ChatErroAlerta`; o componente caiu para 186 linhas.

- [x] `components/admin/OpenRouterModelCard.tsx` (achados `get_health`:
      `OpenRouterModelCard` com 212 linhas e CC 9, `init` CC 11 e
      `ModelPresetCard` CC 13) — estado, carga (`init`, agora com
      `lerHistorico`/`salvarHistorico`), ativação e remoção do histórico
      foram para `lib/hooks/useOpenRouterModelo.ts`; as listas de sugestões
      para `OpenRouterPresets.ts`; os cards para `OpenRouterCards.tsx`, onde
      `ModelPresetCard` troca os ternários por uma tabela `ACENTO`. O
      componente ficou na composição (banner, grupos, histórico, formulário).
      Comportamento idêntico; os 3 testes do componente, a suíte de
      `tests/components`, `tsc` e `eslint` limpos.

- [x] Fix: card de produto errado na busca "torniquete facial" (R12, Fase 10/11,
      2026-11-02) — `SalesCatalogClient.buscar_candidatos` ordenava só por id e
      cortava no limite de 10; o termo "facial" enchia a lista com catracas e o
      "Torniquete Facial" (id 71) nunca chegava ao LLM da etapa 2. Agora ordena
      pela quantidade de termos distintos que casam (nome ou categoria), depois
      por id. Teste de regressão em `tests/test_sales_catalog.py`;
      `ARCHITECTURE.md` §5 e o spec de 2026-09-24 atualizados.

- [x] Fix: agendamento desviado ao atendimento humano pelo Monitor de Tom
      (R3, R8, R11, Fase 10/11, 2026-11-02) — o LLM de tom escalava como
      `urgencia` (0.9) a mensagem de dados do agendamento ("amanha as 15h ,
      telefone"), e a escalada permanente desviava o "sim" seguinte (a 1ª
      versão do fix, só para "sim", atacou a mensagem errada). O prompt do tom
      agora diz que data/hora/telefone/"sim"/pedido de agendamento ou compra
      não são urgência: com o contexto real, 6/8 falsos positivos → 0/8,
      reclamações reais 8/8 → 8/8. Mantida a regra de confirmação curta como
      defesa extra. Testes em `tests/test_tone_monitor.py`; spec do monitor
      (§3.1), manual de prompts e `/avaliacao` atualizados.

- [x] Agendamento pré-preenchido com o cadastro (R10, R11, Fase 10/11,
      2026-11-02) — logado, o chat pedia nome/e-mail de novo. O orquestrador
      agora preenche `email` e, só em sessão autenticada, `nome` (de
      `clientes`) nos slots de agendamento sem sobrescrever o dito pelo
      cliente; telefone só se já dito na sessão. Testes em
      `tests/test_orchestrator.py`; `ARCHITECTURE.md` §5 e `HOWTO_USUARIO.md`.

- [x] Fonte fora do texto do chat (R4, Fase 10/11, 2026-11-02) — o LLM copiava
      `[Fonte: arquivo.md]` na resposta ao cliente. A instrução do bloco RAG
      agora proíbe escrever o rótulo (que segue nos trechos do contexto), e o
      filtro de stream `app/router/citacao_fonte.py` remove `[Fonte: ...]` e
      `(Fonte: ...)` que escapem, inclusive picados entre chunks. A fonte
      continua no painel de métricas (`rag_chunks`). Testes em
      `tests/test_citacao_fonte.py`; manual de prompts, `/avaliacao`
      (`prompts.ts`), EVALUATION e TESTE_LOCAL atualizados.

- [x] Fix: "quero os iDFaces" sugeria o Torniquete Facial (R12, Fase 10/11,
      2026-11-02) — o termo no plural não casava com nenhum nome do catálogo
      ("iDFace"); a lista de candidatos vinha só dos termos do histórico (a
      resposta anterior falava de torniquete) e o LLM escolheu o produto 71.
      `buscar_candidatos` agora também casa o singular simples do termo
      ("idfaces" → "idface"). Testes em `tests/test_sales_catalog.py`;
      `ARCHITECTURE.md` §5, manual de prompts e modal da `/avaliacao` atualizados.

- [x] Fix: gráfico de "pedidos por usuário no mês" voltava produtos mais
      vendidos (R12, Fase 10/11, 2026-11-02) — `_SCHEMA_RULES` só exemplificava
      ranking de produtos e a nota de `pedidos` mandava sempre filtrar
      `venda_concluida` (que zeraria a contagem). Regras reescritas e curtas
      (a 1ª versão longa levou o modelo a ~2500 tokens de raciocínio e
      resposta vazia). `ARCHITECTURE.md` §5, manual de prompts e modal da
      `/avaliacao` atualizados. Amostra pequena (3 de 3 coerentes).

- [x] "Compra" coerente entre telas (R10, Fase 10/11, 2026-11-02) — havia duas
      fontes que não conversavam: `cliente_compras` (histórico fixo, dava o
      perfil) e `pedidos` (vendas reais, o "Ver Pedidos"). Agora:
      `datas_compras_por_cliente` (`classificacao.py`) soma o histórico e as
      vendas `venda_concluida` de `pedidos` e é usado pelo perfil (chat,
      `/api/auth`, `/admin/usuarios`); `GET /api/orders/compras-anteriores`
      e a seção "Compras anteriores" em `/pedidos/historico` mostram o
      histórico junto com os pedidos; a regra de SQL dos gráficos soma as
      duas fontes em "vendas por produto". O script de semente continua com
      compras (a ideia de semear sem histórico foi desfeita).

- [x] Fix: Admin perguntando por pendências de pagamento caía no atendimento comum
      (R12, Fase 10/11, 2026-11-02) — `detectar_consulta` exigia verbo de consulta
      E substantivo de dados: "quais as minhas pendências de pagamento?" (sem
      substantivo) e "não possuo produtos pendentes de pagamento?" (sem verbo)
      não casavam, e a resposta mandava ligar para o faturamento. Verbos
      (possuo, tenho, existem, há) e substantivos (reservas, pendências,
      pagamentos) ampliados; só vale para Admin autenticado. Com o modelo
      local e o Postgres, as duas frases devolvem os 2 pedidos reservados.
      Também: `carregar_contexto_cliente` passou a usar a mesma definição de
      "compra" do perfil (reserva em aberto não conta). Testes em
      `test_admin_tools_handler.py`; manual de prompts, modal e HOWTO_USUARIO.

- [x] Fix: cliente logado perguntando por pendências de pagamento era mandado ao
      faturamento (R4, R10, Fase 10/11, 2026-11-02) — o trecho do RAG
      (`atendimento.md`) sobrepunha os pedidos do próprio cliente, que já
      estavam no prompt. O bloco do cliente ganhou legenda de status
      (`reservado` = aguardando pagamento) e a regra de que a lista dele
      vale mais que a base de conhecimento (`_REGRA_PEDIDOS_DO_CLIENTE`).
      Medido com o modelo local e o trecho de faturamento no prompt: 4 de 4
      listam os pedidos reservados. Visitante não logado continua sendo
      mandado a fazer login (R10). Manual de prompts e modal atualizados.
- [x] **Catálogo `/produtos` em ordem alfabética por categoria (R12, Fase 10/11,
      2026-11-02):** `GET /api/products` ordenava "com estoque primeiro" e a lista
      base vinha por id, então as categorias se misturavam entre as páginas.
      `listar_produtos` agora ordena por categoria e nome (sem caixa nem acento,
      sem categoria por último) e a rota pública, dentro de cada categoria,
      põe os com estoque antes dos sem estoque (ambos alfabéticos); o filtro
      de categorias também é alfabético sem acento. Vale também para o admin e
      para as listas de Vendas/MCP B2B. Teste em `tests/test_catalog.py`.
- [x] **Roteiro de teste do MCP B2B para o cliente (R12, Fase 11, 2026-11-03):**
      seção 7 de `docs/Manuais/MANUAL_INTEGRACAO_MCP_B2B.md` — 8 testes passo a
      passo no Portal do Parceiro (`cliente-b2b/`, Streamlit): autenticação,
      catálogo, estoque/preços, manuais, cotação, frete/compatibilidade, reserva
      e conversão por comprovante, com folha de resultado.
- [x] **Parâmetros de execução em runtime sem campos vazios (Fase 10/11,
      2026-11-04):** temperatura, `num_ctx`, `top_p`, `top_k`, `repeat_penalty` e
      `seed` não aceitam mais `null` ("vazio = padrão"). `config.py` e o
      `OllamaClient` trazem os valores padrões, o boot grava no banco os que
      faltam, a API recusa `null` (422) e a tela mostra sempre o valor, com campos
      obrigatórios. Testes em `test_runtime_settings_api.py`, `test_ollama_client.py`,
      `test_main_app.py` e `RuntimeSettingsForm.test.tsx`.
- [x] **Parceiro B2B como cliente (R12, Fase 11, 2026-11-05):** o nome da chave em
      `MCP_B2B_PARTNER_KEYS` identifica o cliente-parceiro (e-mail, ou
      `<nome>@parceiro.local`); `reservar_pedido` cria o cliente na 1ª reserva e grava
      o e-mail em `pedidos.user_email`, então a reserva deixa de aparecer como
      "Anônimo / Visitante" em Gestão de Pedidos. Testes em `test_mcp_b2b_server.py` e
      `test_mcp_b2b_auth.py`.
- [x] **Admin gera a chave B2B pela tela de usuários (R12, Fase 11, 2026-11-05):**
      tabela `chaves_parceiro` (hash SHA-256, prefixo, revogação; migração `0033`),
      API `GET/POST/DELETE /api/admin/parceiros-b2b`, verificador do MCP aceitando
      também as chaves do banco (valem na hora, sem reiniciar) e UI: perfil
      "Parceiro B2B" em `/conta/cadastro` e coluna "Chave B2B (MCP)" em
      `/admin/usuarios`, com o texto mostrado uma única vez. Testes em
      `test_chaves_parceiro.py`, `AdminUsuariosPage.test.tsx`, `CadastroPage.test.tsx`.

## Explicitamente fora do MVP (não implementar sem decisão registrada em `docs/ARCHITECTURE.md`)

- Integração com CRM.
- Fine-tuning de modelo e otimização de latência em produção.
- Autorização de produção do MCP B2B: OAuth, permissões por ferramenta,
  rate limiting, auditoria completa, expiração/rotação de chaves (a
  exposição pública com chave estática por parceiro entrou no MVP em
  2026-09-25, ver `docs/ARCHITECTURE.md` §6).
- Integração com sistema de ticketing externo (Zendesk/Jira/Freshdesk — a
  fila nativa interna de atendimento humano e transbordo com locks atômicos
  e Central /admin/atendimento foi implementada em 2026-10-05).
- Reagendamento/cancelamento de visita e checagem de disponibilidade em
  múltiplas agendas.

- [x] `components/admin/CollectionsTable.tsx` (achados `get_health`: 217
      linhas e CC 12 em `CollectionsTable`) — estado, contagens/filtro por
      finalidade e ações de ativar/excluir (com `executar` comum de
      try/catch) foram para `lib/hooks/useCollectionsTable.ts`; a linha da
      tabela (badge de finalidade por mapa, célula de nome, célula de ações)
      para `CollectionRow.tsx`; o modal de exclusão virou `ModalExclusao` no
      próprio arquivo. Comportamento idêntico; Vitest (9 testes), `tsc`,
      `eslint` e `prettier` limpos.
- [x] `testar.sh` (achados `get_health`: CC 17 em `main`, CC 10 em
      `_passo_caddy`) — `main` virou uma sequência de `_passo_git_pull`,
      `_passo_dependencias`, `_passo_ollama`, `_passo_servicos`, `_passo_teste`
      e `_passo_enviar_relatorio`; o Caddy ganhou `_caddy_subir` e
      `_caddy_status_https` (o PID passa por `PID_CADDY`, pois `$!` não
      atravessa `$(...)`). Comportamento idêntico, `bash -n` limpo; não foi
      rodado de ponta a ponta (sobe Docker/GPU/push) — validar no próximo
      `./testar.sh`.
- [x] `app/admin/ingestao/page.tsx` (achados `get_health`: `AbaEnviarDocumento`
      141 linhas/CC 11, `IngestaoDocumentosPage` 119 linhas/CC 12,
      `AbaConfiguracao` 90 linhas, `RagSearchConfigSection` 77 linhas) — a
      página ficou só com as tabs; `AbaEnviarDocumento.tsx` (+ `DomainSelect`,
      `BotaoEnviar`, `IngestaoAlertas`) usa `useEnviarDocumento.ts`;
      `AbaConfiguracao.tsx` foi dividida em `ColecoesAtivasSection` e
      `PerfisColecoesSection`, e a regra de busca foi para
      `useRagSearchConfig.ts`; `IngestaoCabecalho.tsx` (chips por `ChipAtiva`),
      `useColecoesRag.ts` e `colecoesAtivas.ts` (antes triplicado no
      arquivo). Comportamento idêntico; Vitest (26 testes), `tsc`, `eslint` e
      `prettier` limpos.
- [x] `backend/src/app/router/orchestrator.py` (achados `get_health`: CC 10 em
      `_formatar_dados_catalogo_vendas`, lista de 21 parâmetros em
      `_handle_llm_generation`, `handle_message` com 91 linhas) — o bloco de
      estoque por CD e a cotação viraram `_linhas_estoque_por_cd` e
      `_linhas_cotacao`; `_handle_llm_generation` passou a receber
      `_ContextoConversa` e `_LimitesRag` (dataclasses privadas, 21 → 12
      parâmetros; `intent_router_provider` e `user_email` eram ignorados) e
      ganhou `_logar_tentativa_injecao`; o escalonamento por tom de
      `handle_message` foi para `_escalar_conversa`. Assinatura pública de
      `handle_message` e de `_build_prompt` intactas (chat.py e evals as
      chamam); `except Exception` mantidos (bordas de degradação). Pytest
      (1225 passados), `ruff check` e `ruff format` limpos.
- [x] Reingestão com troca de domínio (R4, Fase 10/11) — `domain` opcional em
      `POST /api/rag/documents/{id}/reingest` e `reingest_document`; o modal
      "Reingerir" ganhou o seletor de domínio e passou a aceitar a própria
      collection (409 só se collection e domínio forem os mesmos). Cria sempre
      documento novo, original mantido. Testes: 3 no `test_rag_api.py`, 1 no
      `test_rag_ingest.py`, 3 novos e 3 ajustados no `ReingestModal.test.tsx`.
- [x] Importar catálogo por CSV sem 0 produtos (R3, Fase 10/11) — o CSV de 90 produtos
      ia em 3 blocos de ~6000 caracteres e o modelo local estourava o timeout de 60 s
      em cada um, com o erro só no log. `.csv` agora vai em blocos de 6 registros com
      o cabeçalho repetido (`_blocos_do_arquivo`), e a falha do modelo local volta no
      `erro` do trecho. Medido com o arquivo real: 89 produtos em 15 trechos, 4 min 31 s.
- [x] Chat Admin: `consultar(sql)` (R12, Fase 10/11) — etapa 1 das ferramentas do chat
      Admin (`app.admin_tools`): pedido de consulta do Admin vira SELECT gerado pelo
      modelo local, validado por `safe_sql`, e volta como card `tabela`
      (`TabelaCard`). Testes: 7 em `test_admin_tools_consulta.py`, 7 em
      `test_admin_tools_handler.py`, 1 em `TabelaCard.test.tsx`.
- [x] Chat Admin: proposta, confirmação e auditoria (R12, Fase 10/11) — etapa 2:
      tabela `chat_admin_acoes` (migração 0031), `app.admin_tools.propostas`
      (`criar_proposta`/`confirmar`/`cancelar`, TTL de 10 min, execução única,
      rollback se a ferramenta falha), registro `FERRAMENTAS` (vazio), endpoints
      `POST /api/admin/chat/acoes/{id}/confirmar|cancelar` e card `acao_proposta`
      (`AcaoPropostaCard`). Testes: 7 em `test_admin_tools_propostas.py`, 5 em
      `test_admin_chat_acoes_api.py`, 3 em `AcaoPropostaCard.test.tsx`.
- [x] Chat Admin: ferramentas de produto e roteamento da escrita (R3, R12, Fase 10/11) —
      etapa 3: `incluir_produto`, `alterar_nome_produto`, `alterar_descricao_produto`
      (`admin_tools/ferramentas_produto.py`; produto ambíguo levanta `ProdutoAmbiguoError`
      e nunca é adivinhado), `detectar_escrita` + `interpretar_escrita`
      (`admin_tools/roteador.py`, `PROMPT_FERRAMENTAS`), ramo de escrita em
      `processar_pedido_admin` (`admin_id` propagado de `api/chat.py` via `handle_message`;
      emite só a proposta/card), `commit: bool = True` em `criar_produto`/`atualizar_produto`.
      Testes: `test_admin_tools_produto.py`, `test_admin_tools_roteador.py`, +6 em
      `test_admin_tools_handler.py`.
- [x] Chat Admin: `baixa_estoque` (R12, Fase 10/11) — etapa 4: ferramenta
      `admin_tools/ferramentas_estoque.py` (args `produto, cd, quantidade` inteira > 0;
      prévia antes × depois do saldo do CD; recusa CD sem estoque e baixa maior que o saldo já na
      prévia), `baixar_estoque_atomico` (`UPDATE … WHERE quantidade >= n`, rowcount 0 vira
      `EstoqueInsuficienteError`) e `devolver_estoque` (usada pela etapa 5) em `db/catalog.py`,
      sem commit. Testes: 8 funções (11 casos) em `test_admin_tools_estoque.py` (saldo insuficiente, saldo nunca
      negativo, quantidade 0/negativa/texto/decimal).
- [x] Chat Admin: `atualizar_venda` e status `cancelada` (R12, Fase 10/11) — etapa 5 (última):
      `admin_tools/ferramentas_venda.py` com `TRANSICOES` (reservado/pagamento_divergente →
      venda_concluida|cancelada; venda_concluida → cancelada com aviso; cancelada terminal),
      cancelar devolve cada item ao seu CD e reivindica o status por UPDATE condicional (sem
      devolução dupla); nota semântica do `safe_sql` e comentário de `Pedido.status` atualizados.
      Testes: 10 em `test_admin_tools_venda.py` (após as correções, inclui o claim atômico), +1 em `test_admin_tools_roteador.py`.
- [x] Chat Admin: ferramentas de consulta e escrita (R3, R12, Fase 10/11) — as 5 etapas
      (`consultar`, proposta/auditoria, produto, `baixa_estoque`, `atualizar_venda`) concluídas.
- [x] Formulário do produto: campos "Dimensões (L x A x P, cm)" e "Peso (kg)" (R3, Fase 10/11) —
      a API, o modelo e a ficha `/produtos/{id}` já tinham `dimensoes_cm`/`peso_kg`, mas o formulário
      do admin não os preenchia (ficha mostrava "Não informado"). Peso aceita vírgula e rejeita
      negativo/texto. Testes: `ProductFormGeralTab.test.tsx` (+2) e `useProductFormSubmit.test.ts` (+1).
- [x] Chat Admin: `ajustar_estoque` (um produto ou todos), intenção de alteração e Admin sem tom (R12, Fase 10/11) —
      `definir_estoque_produtos` em `db/catalog.py`; `AjustarEstoque` em `ferramentas_estoque.py` (CD sem
      diferenciar caixa, cria a linha se faltar); verbos ajuste/defina/zere/...; ajuda imediata quando a
      alteração não é entendida; Admin pula o Monitor de Tom e as ações do Admin rodam antes de tom e
      classificação (pedido real travou 174 s em dois timeouts do modelo local). Corrige também o ciclo
      de importação ferramentas_produto ↔ ferramentas_estoque. Testes: +10 em `test_admin_tools_estoque.py`,
      +3 em `test_admin_tools_handler.py`, +1 em `test_orchestrator.py`.
- [x] Script `semear_clientes_ficticios.py` (R10, Fase 10/11) — recria Ana, Bruno e Carla (migração 0011)
      quando a tabela `clientes` é limpa; idempotente, compras nos primeiros produtos do catálogo atual.
      Restaura `/admin/usuarios` e os cenários R4 a R7 da suíte `memoria`.
- [x] Produto: várias fotos no mesmo formulário (uma por vez) e escolha da foto padrão (R3, Fase 10/11) —
      antes a última foto enviada virava sempre a padrão. Backend: `PUT /api/admin/produtos/{id}/imagens/{img_id}/principal`;
      o upload rebaixa a anterior só quando `is_principal=true`, a primeira foto do produto é sempre a padrão e
      a remoção promove outra (marcando `is_principal`). Frontend: lista de fotos novas + salvas com ★ Padrão
      (`useProductFormCampos`, `enviarImagens`). Testes: +1 em `test_admin_products_api.py`, +3 em
      `ProductFormGeralTab.test.tsx`, +2 em `useProductFormSubmit.test.ts`.

- [x] Fix: comprovante enviado no chat era comparado só com a reserva mais recente (`buscar_reserva_ativa`, `LIMIT 1`); com 2 reservas abertas, o de R$ 747,86 era reprovado contra a de R$ 1.387,76. Agora `escolher_reserva_pelo_valor` (`sales_catalog.py`, chamada no orquestrador sem `pedido_id`) escolhe a reserva cujo total bate com o valor lido no texto/OCR; sem valor legível, mantém a mais recente (`# MVP`). Também: regra do schema dos gráficos define "a receber" = `reservado` + `pagamento_divergente`. (R4, R12, Fase 10/11)

- [x] Fix: a reserva (`criar_pedido`) gravava o preço cheio e ignorava o desconto por volume que `cotar`, o chat e `/quote` aplicam; o parceiro que pagava o valor cotado caía em `pagamento_divergente`. Agora o preço unitário do item já traz a maior faixa atingida (`_preco_unitario_com_desconto`) e `pedido_itens.preco_unitario` passou a `Numeric(12, 4)` (migração `0032`). Também: aba "Fechar Pedido" do `cliente-b2b` com cesta, prévia de valor, CD só entre os que atendem, resultado completo e cesta limpa após emitir; `calcular_resumo_cotacao` do cliente corrigido (o servidor devolve o preço antes do desconto). (R12, Fase 10/11)

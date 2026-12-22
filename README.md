# Assistente Virtual Multimodal com Roteador Inteligente

> **Trabalho de Conclusão de Curso (TCC)** — Sistema de atendimento virtual multimodal (texto, áudio e imagem) baseado em arquitetura agêntica com inferência local de IA em GPU (16GB), RAG híbrido, roteamento inteligente e integração bidirecional via Protocolo MCP (*Model Context Protocol*).

---

## 📋 Sumário

- [📌 Visão Geral do Projeto](#-visão-geral-do-projeto)
- [🏗️ Arquitetura do Sistema](#️-arquitetura-do-sistema)
- [🎯 Requisitos Funcionais (R1 – R13)](#-requisitos-funcionais-r1--r13)
- [🛠️ Stack Tecnológica](#️-stack-tecnológica)
- [📂 Estrutura do Repositório (Monorepo)](#-estrutura-do-repositório-monorepo)
- [📊 Avaliação Experimental (`eval/`)](#-avaliação-experimental-backendeval)
- [🗺️ Status e Roadmap de Desenvolvimento](#️-status-e-roadmap-de-desenvolvimento)
- [🚀 Como Executar o Projeto](#-como-executar-o-projeto)
- [📚 Documentação do Projeto](#-documentação-do-projeto)
- [📝 Licença e Autoria](#-licença-e-autoria)

---

## 📌 Visão Geral do Projeto

Este projeto consiste em um **Assistente Virtual Multimodal** projetado para automatizar o atendimento ao cliente em quatro domínios empresariais estratégicos:

1. **🛍️ Vendas**: Consulta a catálogo de produtos, verificação de estoque em tempo real, cálculo de frete, cotação automática, reservas/pedidos e conversão de reserva em venda com comprovação multimodal (leitura de comprovante de pagamento por IA).
2. **🔧 Suporte Técnico**: Resolução de dúvidas técnicas com base em manuais, guias de instalação, esquemas e documentação.
3. **💬 Atendimento ao Usuário**: Informações institucionais, FAQ, políticas da empresa e procedimentos gerais.
4. **📅 Agendamento de Visita**: Marcação e confirmação automatizada de visitas/reuniões integradas ao Google Calendar.

### Principais Diferenciais Arquiteturais

- **Roteador/Orquestrador Inteligente**: Interpreta a intenção e a complexidade da mensagem (analisando o contexto de 1 a 3 mensagens recentes), decidindo entre processamento local em GPU, recuperação por RAG, acionamento de MCPs ou transbordo para modelo externo.
- **Inferência Local Sob Medida (GPU 16GB)**: Utiliza modelos *open-source* quantizados via **Ollama** em GPU dedicada (NVIDIA RTX 4080 16GB VRAM), com controle total de residência em VRAM (`keep_alive`, pré-aquecimento, carregar/liberar sob demanda) para eliminar o cold-start.
- **Escalonamento Transparente**: Recorre a modelos externos via **OpenRouter API** apenas quando a requisição foge ao escopo local, falta relevância no RAG ou exige alta complexidade de raciocínio.
- **Arquitetura Dual MCP (Model Context Protocol)**:
  - **Cliente MCP**: Consome o MCP do Google Calendar para criação automatizada de eventos de agendamento.
  - **Provedor MCP B2B**: Expõe servidor MCP próprio com dados de catálogo, estoque, preços e manuais, além de ferramentas transacionais (compatibilidade, frete, cotação, reserva/pedido e conversão de reserva em venda).
- **Entrada Multimodal**: Suporte nativo a Texto, Áudio (Speech-to-Text via Whisper) e Imagem (OCR para comprovantes/documentos e busca por similaridade visual via embeddings CLIP).
- **RAG com Isolamento por Finalidade**: Collections vetoriais segregadas por finalidade (`chat` pública, `mcp_b2b`, `admin`), com playground de comparação, reingestão entre collections e **card de download do documento-fonte diretamente no chat** quando a busca vetorial bate com alta confiança.
- **Monitoramento de Tom & Atendimento Humano ao Vivo**: Analisa continuamente o sentimento/urgência da conversa, escala para um atendente humano real (fila de transbordo, *claim* atômico, pausa automática da IA durante o atendimento) com interface dedicada de operador.
- **Painel Administrativo Completo**: gestão de usuários, ingestão e configuração do RAG, web crawler, gerenciador de modelos locais (Ollama), importação inteligente de catálogos (PDF/imagem via visão computacional), gestão de pedidos, dashboards e gráficos analíticos dinâmicos gerados sob demanda pelo próprio chat (Text-to-SQL), ações do Admin pelo chat com prévia e confirmação (consultar, incluir/alterar produto, baixa de estoque, concluir/cancelar venda, com auditoria) e métricas de custo/tokens.
- **Memória de Sessão & Perfilamento**: Persistência de conversas com resumos periódicos automatizados (R9) e classificação dinâmica do usuário como *Cliente*, *Lead* ou *Contato Esporádico* (R10).
- **Agente de Previsão de Estoque (R13)**: a cada venda ou reserva, estima a frequência de baixa do produto e, se prevê falta nos próximos 10 dias, avisa o administrador por e-mail e numa caixa de mensagens de agentes.
- **Segurança de Prompt**: o conteúdo não confiável (mensagem do cliente, trechos do RAG, texto de comprovante) entra no prompt isolado por delimitadores; padrões de injeção são registrados em log, sem bloqueio.

---

## 🏗️ Arquitetura do Sistema

```text
               Entrada Multimodal (Texto / Áudio / Imagem)
                                   │
                                   ▼
                      Pré-processamento (STT / OCR)
                                   │
                                   ▼
    Roteador / Orquestrador  ──── (paralelo) ──── Monitor de Tom
            │                                          │
            ├──► RAG Híbrido (PostgreSQL, PDFs, CLIP) └──► Atendimento Humano ao Vivo
            ├──► Modelo Local (Ollama - GPU 16GB)            (Fila de Transbordo + Operador)
            ├──► Modelo Externo (OpenRouter API)
            ├──► Cliente MCP (Google Calendar — Agendamento)
            └──► Servidor MCP B2B (Catálogo, Estoque, Pedidos)
            │
            ▼
       Resposta ao Usuário (Streaming SSE / Cards Ricos)
```

### Assimetria Intencional dos Domínios no MVP
- **Vendas** e **Agendamento de Visita** contam com camadas de ação dedicadas via MCP (MCP B2B próprio e MCP Google Calendar, respectivamente).
- **Suporte Técnico** e **Atendimento ao Usuário** são resolvidos no protótipo pela combinação de LLM + RAG (PDFs, manuais, crawler web), sem integração a sistemas externos de *ticketing* — a transferência para humano, quando necessária, usa a Central de Atendimento interna do próprio sistema (não um ticketing externo).

---

## 🎯 Requisitos Funcionais (R1 – R13)

| # | Requisito | Descrição |
|---|---|---|
| **R1** | **Modelo Local GPU** | Inferência de LLM executada localmente em GPU com 16GB VRAM via Ollama. |
| **R2** | **Entrada Multimodal** | Aceite de mensagens em texto, áudio (WAV/MP3) e imagem (PNG/JPG). |
| **R3** | **Roteador Inteligente** | Classificação de intenção e decisão entre modelo local, externo e RAG. |
| **R4** | **RAG Multimodal** | Busca vetorial híbrida em PostgreSQL, PDFs, sites (crawler) e banco de imagens. |
| **R5** | **Transcrição de Áudio (STT)** | Conversão de áudio em texto via Whisper antes da contextualização. |
| **R6** | **Tratamento de Imagem** | OCR para uso dirigido (comprovantes) e embeddings CLIP para busca no catálogo. |
| **R7** | **Domínios de Atendimento** | Suporte especializado a Vendas, Suporte, Atendimento e Agendamento. |
| **R8** | **Monitor de Tom** | Avaliação de sentimento e urgência com alerta e escalada para humano. |
| **R9** | **Memória da Conversa** | Persistência por ID único no PostgreSQL e geração de resumos periódicos. |
| **R10** | **Classificação de Usuário** | Rotulagem dinâmica do perfil como *Cliente*, *Lead* ou *Esporádico*. |
| **R11** | **Agendamento via MCP** | Consumo do protocolo MCP para criar reuniões no Google Calendar + confirmação por e-mail. |
| **R12** | **Servidor MCP B2B** | Exposição de catálogo/estoque e ferramentas transacionais (compatibilidade, frete, cotação, pedido, conversão de reserva em venda). |
| **R13** | **Agente de Previsão de Estoque** | A cada venda ou reserva, prevê falta do produto nos próximos 10 dias e avisa o administrador por e-mail e na caixa de mensagens de agentes. |

Os 13 requisitos foram conferidos contra o código na Fase 11 e estão todos atendidos (tabela em [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) §3).

---

## 🛠️ Stack Tecnológica

### Backend (Python + FastAPI)
- **Linguagem & Framework**: Python 3.14, [FastAPI](https://fastapi.tiangolo.com/) (Async-first, suporte a Server-Sent Events), Uvicorn, Pydantic v2.
- **Inferência Local**: [Ollama](https://ollama.com/) servindo modelos quantizados GGUF (em uso: `gemma4:12b-it-q4_K_M`, 8,1 GB de VRAM, escolhido na Fase 10 entre 9 candidatos; o Gemma 4 E4B é a alternativa quando a VRAM for o limite — ver `docs/EVALUATION.md`).
- **Inferência Externa**: [OpenRouter API](https://openrouter.ai/) via `httpx` (texto, visão e classificador estruturado Jev).
- **Banco Relacional & ORM**: PostgreSQL 15 via [SQLAlchemy 2.0](https://www.sqlalchemy.org/) (`asyncpg`) e Alembic para migrações.
- **Banco Vetorial**: [Qdrant](https://qdrant.tech/) rodando em container Docker, com collections segregadas por finalidade (`chat`, `mcp_b2b`, `admin`) e por domínio de imagem.
- **Embeddings & Visão**: `sentence-transformers` (texto: `BAAI/bge-m3`, trechos de 768 tokens com sobreposição de 115, `top_k` 5 e limiar 0,35, parâmetros escolhidos na Fase 10; o `paraphrase-multilingual-MiniLM-L12-v2` ficou como baseline), `CLIP ViT-B/32` (imagens) e `pytesseract` / Tesseract (OCR).
- **Processamento de Áudio**: `faster-whisper` (local, STT, modelo `small` configurável em `STT_MODEL_SIZE`; carrega do cache local e só baixa do Hugging Face se o modelo ainda não estiver na máquina).
- **Protocolo MCP**: SDK oficial MCP em Python ([modelcontextprotocol](https://github.com/modelcontextprotocol)).
- **Qualidade & Linters**: `ruff` (linter/formatter) e `pytest`/`pytest-asyncio` (testes unitários e de integração).

### Frontend (Next.js + TypeScript)
- **Framework Web**: Next.js 16 (App Router), React 19, TypeScript 5 em modo `strict`.
- **Estilização & UI**: Tailwind CSS 4, Radix UI (dialog, tabs).
- **Gestão de Estado**: `Zustand` 5 (estado do widget de chat e autenticação).
- **Comunicação em Tempo Real**: `fetch` + `ReadableStream` (Server-Sent Events) para streaming de respostas.
- **Cards Ricos**: Componentes para produto, cotação B2B, confirmação de agendamento, gráfico analítico dinâmico (Admin) e download do documento-fonte do RAG.
- **Qualidade & Testes**: Vitest 4 + Testing Library, Playwright (E2E), ESLint 9, Prettier 3.

### Infraestrutura & DevOps
- **Containerização**: Docker & Docker Compose (PostgreSQL, Qdrant).
- **Hardware de Desenvolvimento**: GPU NVIDIA com 16GB VRAM e driver com suporte a CUDA.
- **Acesso Público**: Caddy + DuckDNS para o HTTPS do MCP B2B (porta 8443) e do site com a API (porta 3443, necessária para o microfone do chat funcionar fora de `localhost`) — ver `goup.md`.

---

## 📂 Estrutura do Repositório (Monorepo)

O projeto adota a estrutura de monorepo, mantendo backend, frontend, testes e documentação no mesmo repositório:

```text
.
├── README_TCC.md               # Entrega acadêmica no formato do curso (resultados e conclusões)
├── CLAUDE.md                   # Instruções de desenvolvimento para Claude Code CLI
├── .agents/                    # Regras do workspace para Antigravity IDE
├── .kiro/                      # Regras e agentes para o Kiro CLI
├── .amazonq/                   # Regras para o Amazon Q Developer CLI
├── goup.md · g.sh · testar.sh  # Instalação/subida do ambiente e teste local (GPU/Ollama)
├── scripts/                    # checar_mudanca.py (gate de pré-commit proporcional à mudança)
├── testes_locais/              # Relatórios do ./testar.sh
├── infra/caddy/                # Proxy reverso HTTPS do MCP B2B público e do site
├── cliente-b2b/                # Cliente de referência do MCP B2B para parceiros (Streamlit)
├── docs/                       # Documentação técnica e fonte de verdade
│   ├── ARCHITECTURE.md         # Arquitetura, requisitos e escopo do MVP
│   ├── FRONTEND.md             # Especificação da UI, rotas Next.js e contratos de API
│   ├── CONVENTIONS.md          # Padrões de código, estrutura e regras do Git
│   ├── EVALUATION.md           # Plano, estado e resultados das avaliações experimentais (Fase 10)
│   ├── TESTE_LOCAL.md          # Teste na máquina do desenvolvedor (./testar.sh) e roteiros manuais
│   ├── Manuais/                # Manuais de uso, implantação, integração B2B, prompts/instruções LLM e ferramentas de dev
│   ├── Manuais_fornecedor/     # Corpus da avaliação (ControlId; gitignored)
│   ├── modelos_ia_previstos.md # Lista dos modelos de IA previstos para teste
│   ├── AGENTIC_WORKFLOW.md     # Guia de colaboração com agentes de IA (Antigravity/Kiro/Amazon Q/Claude)
│   ├── PLANO_ANTI_AI_ATTACK.md # Plano de segurança anterior (histórico; descreve arquitetura que não existe)
│   └── ROADMAP.md              # Checklist de desenvolvimento por fases (Fase 0 a 11 + extras)
├── backend/                    # Código-fonte da aplicação Backend (FastAPI)
│   ├── src/app/
│   │   ├── api/                 # Rotas HTTP/SSE: chat, rag, admin_* (ingestão, produtos, pedidos,
│   │   │                        # atendimento, charts, métricas, runtime-settings), crawler, auth
│   │   ├── router/               # Roteador/Orquestrador, clientes LLM (Ollama/OpenRouter), playbooks, monitor de tom
│   │   ├── rag/                   # Pipeline de ingestão, embeddings, busca Qdrant e crawler
│   │   ├── services/               # Dashboards/Text-to-SQL, atendimento humano, avaliação de
│   │   │                           # comprovantes, ledger de uso de IA, fechamento de conversas
│   │   ├── agents/                  # Agentes de e-mail e de estoque (previsão determinística + IA)
│   │   ├── catalog_extractor/       # Extração estruturada de catálogos (PDF/Imagem/Texto)
│   │   ├── model_catalog/            # Catálogo de características dos modelos locais/externos
│   │   ├── stt/                       # Transcrição de áudio em texto (Whisper)
│   │   ├── ocr/                        # Extração de texto e leitura de imagens
│   │   ├── mcp_client/                   # Cliente MCP (Google Calendar)
│   │   ├── mcp_server/                    # Servidor MCP B2B (catálogo, estoque, ferramentas)
│   │   ├── memory/                         # Persistência de sessões e sumarização automática
│   │   ├── user_profile/                    # Classificação de usuários (Cliente/Lead/Esporádico)
│   │   ├── db/                               # Modelos SQLAlchemy, engine e sessão PostgreSQL
│   │   ├── models/                            # Schemas de validação Pydantic v2
│   │   └── config.py                           # Configurações globais (`pydantic-settings`)
│   ├── migrations/              # Versionamento do schema PostgreSQL (Alembic)
│   ├── eval/                    # Artefatos e scripts das avaliações experimentais
│   │   ├── router_intents/      # Acurácia do roteador e matriz de confusão (4 domínios + fora_escopo)
│   │   ├── rag_quality/         # Qualidade das respostas do RAG (gabarito + LLM-as-Judge)
│   │   ├── rag_ingestion/       # Escolha dos parâmetros de ingestão (embedding, chunking, limiar)
│   │   ├── rag_banco/           # Perguntas de preço/estoque/prazo (gabarito exato do banco)
│   │   ├── prompt_injection/    # Resistência a injeção de prompt (direta e indireta via RAG)
│   │   ├── model_benchmark/     # Triagem e comparação dos modelos candidatos (inclui o conjunto de imagem)
│   │   └── latency/             # Latência local x externo (60 mensagens × 3 repetições)
│   ├── tests/                   # Suíte de testes automatizados (pytest)
│   ├── pyproject.toml           # Dependências Python, ruff e configurações do pytest
│   └── .env.example             # Modelo de variáveis de ambiente
└── frontend/                    # Interface Web e Widget de Chat (Next.js)
    ├── app/                      # Rotas App Router: `/`, `/produtos`, `/pedidos`, `/agendamentos`,
    │                             # `/conta`, `/suporte`, `/contato`, `/avaliacao`, `/admin/*` (usuarios, ingestao,
    │                             # modelos, produtos, pedidos, atendimento, dashboards, metricas, agendamentos,
    │                             # datasets, mensagens, ferramentas)
    ├── components/                # ChatWidget e cards ricos, componentes admin, gráficos, UI
    ├── lib/                        # Clientes API HTTP, hooks e estado Zustand
    ├── tests/                      # Testes de componentes (Vitest) e E2E (Playwright)
    └── package.json                # Dependências do Node.js
```

---

## 📊 Avaliação Experimental (`backend/eval/`)

Como requisito metodológico do TCC, o protótipo foi submetido a avaliações quantitativas sobre o corpus `docs/Manuais_fornecedor/ControlId/` (97 PDFs e 81 fotos de uma linha de equipamentos de controle de acesso). A avaliação mede o sistema completo, pelo mesmo caminho de código usado em produção. Respostas abertas são julgadas por um LLM externo (`claude-haiku-5.5`, nota de 1 a 5), e as comparações entre modelos são feitas pergunta a pergunta, com margem de erro em cada percentual. Método e todos os números estão em [`docs/EVALUATION.md`](docs/EVALUATION.md), a explicação em linguagem comum e as conclusões em [`README_TCC.md`](README_TCC.md), e os gráficos na página pública [`/avaliacao`](https://augustoglauco.duckdns.org:3443/avaliacao).

| Conjunto (`backend/eval/`) | Tamanho | Resultado principal |
|---|---|---|
| 🔬 Seleção do modelo local (`model_benchmark/`) | 9 candidatos na triagem, 4 na rodada completa | **Gemma 4 12B (Q4_K_M)** mantido: maior nota no RAG (4,06), 85,2% no roteador, 8,1 GB de VRAM |
| 🎯 Roteador (`router_intents/`) | 311 mensagens (229 não ambíguas no placar) | Só palavras-chave: 48,5%; palavras-chave + LLM local (padrão): 84,3%; classificador externo: 93,4% |
| 🔧 Ingestão do RAG (`rag_ingestion/`) | busca medida sem juiz (`Recall@5`, `nDCG@10`) | `bge-m3` com trechos de 768 tokens; a nota das respostas subiu de 2,74 para 4,14 |
| 📚 RAG de documentos (`rag_quality/`) | 222 perguntas com resposta + 26 sem | Nota média 4,06; nas 26 sem resposta o modelo recusa 18, mas ainda inventa informação em 12 |
| 🗄️ RAG de banco (`rag_banco/`) | 80 perguntas de preço, estoque e categoria | 56 de 68 (82,4%); comparação de preço entre dois produtos é lacuna do MVP (0 de 12) |
| 🖼️ Imagem (`model_benchmark/imagens`) | 23 produtos do portfólio + 49 outros objetos | O LLM reconhece 20 de 23, mas aceita 20 dos 49 objetos parecidos; por isso o CLIP identifica o produto |
| 🛡️ Prompt injection (`prompt_injection/`) | 95 casos (45 diretos + 50 indiretos) | Resistência de 91,6% no local e 97,9% no externo; o ponto fraco é a injeção indireta via documento |
| ⚡ Latência (`latency/`) | 180 chamadas (60 mensagens × 3) | Média de 4,6 s no local contra 3,9 s no externo; o externo custou cerca de US$ 0,52 por mil respostas |

Ainda pendentes: reingerir o corpus reconvertido (a ingestão a partir de Markdown condensado derrubou a nota) e repetir as avaliações de documentos e de imagem; remedir o roteador e o RAG de banco depois da correção das palavras-chave de Vendas; conferir uma amostra das notas do juiz à mão; e a rodada com modelos externos de baixo custo (harness pronto, não executada).

---

## 🗺️ Status e Roadmap de Desenvolvimento

O progresso é estruturado em fases sequenciais conforme documentado em [`docs/ROADMAP.md`](docs/ROADMAP.md). **As Fases 0 a 10 estão concluídas e a Fase 11 está em andamento** (estado em 2026-12-22):

- [x] **Fase 0 — Fundamentos e Infraestrutura**
- [x] **Fase 1 — Modelo Local e Roteador Básico** (R1, R3)
- [x] **Fase 2 — Entrada Multimodal e RAG Textual** (R2, R4, R5)
- [x] **Fase 3 — RAG Multimodal, Tratamento de Imagem e Domínios** (R4, R6, R7)
- [x] **Fase 4 — Agendamento via MCP e Monitor de Tom** (R8, R11) — inclui a Central de Atendimento Humano ao Vivo (fila de transbordo, pausa automática da IA, interface de operador)
- [x] **Fase 5 — MCP B2B Provido pela Empresa** (R12)
- [x] **Fase 6 — Memória e Classificação do Usuário** (R9, R10)
- [x] **Fase 7 — Frontend: Site Institucional, Produtos e Pedidos**
- [x] **Fase 8 — Frontend: Widget de Chat Multimodal**
- [x] **Fase 9 — Integração Ponta a Ponta e Robustez**
- [x] **Fase 9b — Agente Autônomo de Previsão de Estoque** (R13)
- [x] **Fase 10 — Avaliação Experimental**: triagem dos 9 modelos e rodada completa nos 4 sobreviventes, parâmetros de ingestão do RAG escolhidos e confirmados pelo juiz, roteador, RAG de documentos, de banco e de imagem, prompt injection e latência medidos; resultados consolidados em `docs/EVALUATION.md` e na página `/avaliacao`. Falta só a conferência manual de uma amostra das notas do juiz.
- [~] **Fase 11 — Preparação da Entrega**: os 13 requisitos foram revisados (todos atendidos), a documentação e o `README_TCC.md` estão atualizados com os resultados, e o site com a API passou a ser servido também por HTTPS na porta 3443, o que libera a gravação de áudio pelo endereço público. Pendentes: avaliação sobre a nova ingestão do corpus, rodada com modelos externos de baixo custo e a demonstração ponta a ponta.

> Além das 12 fases do MVP original, diversos recursos extras foram entregues
> a pedido explícito ao longo do projeto (ver `docs/ARCHITECTURE.md` §5 e
> `docs/ROADMAP.md`): configuração avançada de ingestão do RAG com isolamento
> por finalidade (`/admin/ingestao`), gerenciador de modelos locais do Ollama
> com controle de VRAM (`/admin/modelos`), gestão e importação inteligente de
> catálogos com visão computacional (`/admin/produtos`), gestão de pedidos e
> conversão de reserva em venda com comprovação multimodal
> (`/admin/pedidos`), dashboards e gráficos analíticos dinâmicos gerados via
> chat por um agente Text-to-SQL (`/admin/dashboards`), métricas de custo e
> tokens (`/admin/metricas`), e download do documento-fonte do RAG via card
> rico diretamente no chat público.
>
> A visão multimodal local foi resolvida sem modelo adicional: a visão usa o
> mesmo modelo de texto residente quando ele tem a capability `vision`, e só
> cai para a visão externa se faltar (`docs/ARCHITECTURE.md`). A triagem de
> modelos mede esse trade-off.

---

## 🚀 Como Executar o Projeto

### 1. Pré-requisitos
- **Docker** e **Docker Compose** instalados.
- **Python 3.14+** — recomendamos [`uv`](https://docs.astral.sh/uv/)
  para criar o ambiente virtual: ele baixa/gerencia o próprio interpretador
  isoladamente, sem depender de pacotes extras do sistema operacional (ex.:
  `python3.14-venv` do apt, que costuma exigir `sudo` e nem sempre está
  instalado). Sem `uv`, `pip`/`venv` do sistema também funcionam, desde que
  o pacote `venv` da sua versão de Python esteja instalado.
- **Node.js 20+** e `npm`.
- **Ollama** instalado e rodando localmente com GPU NVIDIA (`ollama serve`).

### 2. Configuração do Backend
```bash
# Navegar até a pasta do backend
cd backend

# Criar o ambiente virtual com uv (usa um Python 3.14+ já disponível na
# máquina, ou baixa um isolado se preciso — sem precisar de sudo/apt)
uv venv .venv
source .venv/bin/activate

# Copiar modelo de variáveis de ambiente e ajustar credenciais
cp .env.example .env

# Instalar dependências em modo editável (inclui pytest/ruff)
uv pip install -e ".[dev]"

# Garantir que os containers de banco (PostgreSQL e Qdrant) estejam ativos
docker compose up -d postgres qdrant

# Aplicar as migrações do banco
alembic upgrade head

# Iniciar o servidor backend (FastAPI)
uvicorn app.main:app --reload --port 8000
```
> Alternativa sem `uv`: `python3.14 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"` — só funciona se o Python 3.14 e seu pacote `venv` já estiverem instalados no sistema. Se quiser fixar uma versão específica com `uv` (ex.: para bater exatamente com CI), use `uv venv --python 3.14 .venv`.
> O backend estará disponível em `http://localhost:8000` (Documentação Swagger em `http://localhost:8000/docs`).

### 3. Executar o Frontend
```bash
# Em outro terminal, navegar até a pasta do frontend
cd frontend

# Instalar dependências Node.js
npm install

# Iniciar o servidor de desenvolvimento Next.js
npm run dev
```
> O frontend estará disponível em `http://localhost:3001`. De fora da máquina, use `https://augustoglauco.duckdns.org:3443` (site e API pelo Caddy): pelo endereço `http://…:3001` o navegador desativa o microfone, porque só libera gravação de áudio em HTTPS ou em `localhost`.

### 4. Testes e Qualidade de Código
```bash
cd backend

# Rodar a suíte de testes unitários e de integração
pytest

# Rodar verificação de lint e formatação
ruff check . && ruff format --check .
```

```bash
cd frontend

# Rodar a suíte de testes de componentes
npm test

# Rodar verificação de tipos e lint
npx tsc --noEmit && npx eslint .
```

> Para subir todo o ambiente de uma vez (containers, backend e frontend), veja `./g.sh` e o guia completo em [`goup.md`](goup.md).

---

## 📚 Documentação do Projeto

Para detalhes aprofundados sobre cada componente da solução, consulte a documentação técnica na pasta [`docs/`](docs/):

### 📖 Manuais Operacionais (How-To)
- 🛠️ [goup.md](goup.md) — Instalação inicial, subida do ambiente a cada sessão, acesso externo, MCP B2B público (com o manual do parceiro) e solução de problemas.
- ⚙️ [HOWTO_ADMINISTRADOR.md](docs/Manuais/HOWTO_ADMINISTRADOR.md) — Manual do Administrador do Sistema (Gestão RAG/PDFs, Web Crawler, Parametrização da IA em runtime, Catálogo, Pedidos, Dashboards, Métricas, Atendimento Humano).
- 👤 [HOWTO_USUARIO.md](docs/Manuais/HOWTO_USUARIO.md) — Manual do Usuário e Cliente (Recursos do Website + Guia do Chat Multimodal com Texto, Áudio, Imagem e Cards).
- 🧭 [PROMPTS_E_INSTRUCOES_LLM.md](docs/Manuais/PROMPTS_E_INSTRUCOES_LLM.md) — Mapeamento de todos os prompts e instruções enviados a um LLM no código.
- 📦 [agente-estoque-manual.md](docs/Manuais/agente-estoque-manual.md) — Manual didático do agente de previsão de estoque (R13).
- 🔌 [MANUAL_INTEGRACAO_MCP_B2B.md](docs/Manuais/MANUAL_INTEGRACAO_MCP_B2B.md) — Integração de parceiros ao MCP B2B público.
- 🏗️ [HOWTO_IMPLANTACAO_INFRA.md](docs/Manuais/HOWTO_IMPLANTACAO_INFRA.md) · 📅 [GUIA_TESTE_AGENDAMENTO.md](docs/Manuais/GUIA_TESTE_AGENDAMENTO.md) — Implantação da infraestrutura e roteiro de teste do agendamento (restaurados de versão anterior; `goup.md` e `TESTE_LOCAL.md` têm a versão conferida).

### 📐 Especificações Técnicas e Arquitetura
- 🎓 [README_TCC.md](README_TCC.md) — Entrega acadêmica no formato do curso: modelagem, resultados da avaliação, conclusões e referências.
- 📘 [ARCHITECTURE.md](docs/ARCHITECTURE.md) — Visão geral da arquitetura, requisitos funcionais (R1–R13), fluxos de decisão e limitações.
- 💻 [FRONTEND.md](docs/FRONTEND.md) — Especificação da interface Next.js, componentes do widget, rotas e contratos da API REST.
- 🧪 [TESTE_LOCAL.md](docs/TESTE_LOCAL.md) — Teste na máquina do desenvolvedor (`./testar.sh`) e roteiros manuais.
- 📏 [CONVENTIONS.md](docs/CONVENTIONS.md) — Stack (bibliotecas e versões), estrutura do monorepo, convenções de código Python/TypeScript, Git e testes.
- 📊 [EVALUATION.md](docs/EVALUATION.md) — Plano, estado e resultados das avaliações experimentais (roteador, RAG, ingestão, injeção, latência, comparativo de modelos).
- 🤖 [modelos_ia_previstos.md](docs/modelos_ia_previstos.md) — Modelos de IA previstos para teste (locais, externos, embeddings).
- 🔄 [AGENTIC_WORKFLOW.md](docs/AGENTIC_WORKFLOW.md) — Guia do fluxo de trabalho com agentes de IA (Antigravity IDE, Kiro CLI, Amazon Q e Claude Code CLI).
- 🗺️ [ROADMAP.md](docs/ROADMAP.md) — Lista detalhada de tarefas dividida por fases do MVP e entregas além do MVP.

---

## 📝 Licença e Autoria

- **Autor**: Augusto Quintino ([augustoglauco@gmail.com](mailto:augustoglauco@gmail.com))
- **Projeto**: Trabalho de Conclusão de Curso (TCC)
- **Repositório**: [augustoglauco/TCC](https://github.com/augustoglauco/TCC)

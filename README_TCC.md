# Assistente Virtual Multimodal com Roteador Inteligente e Arquitetura Dual MCP

#### Aluno: [Augusto Quintino](https://github.com/augustoglauco)

#### Orientadora: Profª. Manoela Kohler ([prof.manoela@ica.ele.puc-rio.br](mailto:prof.manoela@ica.ele.puc-rio.br))

---

Trabalho apresentado ao curso [GenAI e LLM MASTER](https://ica.ele.puc-rio.br/cursos/ia-generativa-large-language-models/) como pré-requisito para conclusão de curso e obtenção de crédito na disciplina "Projetos de Sistemas Inteligentes de Apoio à Decisão".

- [Link para o código](https://github.com/augustoglauco/TCC)
- [Página pública de resultados da avaliação](http://augustoglauco.duckdns.org:3001/avaliacao)

---

### Resumo

Este projeto apresenta um **Assistente Virtual Multimodal** desenvolvido como Trabalho de Conclusão de Curso (TCC) para automação de atendimento ao cliente em quatro domínios empresariais: Vendas, Suporte Técnico, Atendimento ao Usuário e Agendamento de Visita. A solução combina inferência de LLM executada localmente em GPU com 16GB de VRAM via **Ollama**, RAG (Geração Aumentada por Recuperação) multimodal com **Qdrant** (documentos e imagens) e **PostgreSQL** (catálogo, estoque e pedidos), pré-processamento de áudio (STT via **Whisper**) e imagem (OCR via **Tesseract** e busca por similaridade visual via **CLIP**), além de monitoramento contínuo do tom da conversa para transbordo a um atendente humano. A arquitetura adota o protocolo **MCP (Model Context Protocol)** em formato Dual: consome um servidor MCP do Google Calendar para agendamentos e provê um servidor MCP B2B próprio com catálogo, estoque, cotação e reserva. O roteador classifica a intenção de cada mensagem e decide entre o modelo local, a busca vetorial, as ferramentas MCP ou o transbordo para um modelo em nuvem via **OpenRouter API**. Na avaliação experimental, o modelo local escolhido entre nove candidatos (Gemma 4 12B, quantização Q4) obteve 85,2% de acurácia no roteador, nota média 4,06 (de 1 a 5, LLM-as-judge) nas respostas do RAG e 90,5% de resistência a prompt injection, com latência média de 4,6 s, contra 3,9 s do modelo externo. A otimização dos parâmetros de ingestão do RAG (modelo de embedding bge-m3, trechos de 768 tokens) elevou a nota das respostas de 2,74 para 4,14.

### Abstract

This project presents a **Multimodal Virtual Assistant** developed as a Capstone Project (TCC) to automate customer service across four corporate domains: Sales, Technical Support, Customer Service, and Visit Scheduling. The solution integrates local LLM inference running on a 16GB VRAM GPU via **Ollama**, multimodal retrieval-augmented generation backed by **Qdrant** (documents and images) and **PostgreSQL** (catalog, inventory and orders), audio preprocessing (STT via **Whisper**), and image analysis (OCR via **Tesseract** and visual similarity via **CLIP**), alongside continuous conversation tone monitoring for human handoff. The system adopts a Dual **MCP (Model Context Protocol)** architecture: it consumes a Google Calendar MCP server for appointment booking and hosts a proprietary B2B MCP server exposing catalog, inventory, quotation and reservation tools. An intent router classifies each message and delegates execution to the local model, vector retrieval, MCP tools, or a cloud model via **OpenRouter API**. In the experimental evaluation, the local model selected among nine candidates (Gemma 4 12B, Q4 quantization) reached 85.2% router accuracy, a mean LLM-as-judge score of 4.06 (on a 1–5 scale) on RAG answers and 90.5% resistance to prompt injection, with a mean latency of 4.6 s against 3.9 s for the external model. Tuning the RAG ingestion parameters (bge-m3 embedding model, 768-token chunks) raised the answer score from 2.74 to 4.14.

---

### 1. Introdução

A automação de atendimento ao cliente em ambientes corporativos exige equilibrar a privacidade de dados e custos operacionais com respostas precisas e integração a sistemas legados. Modelos de linguagem baseados exclusivamente em nuvem impõem altos custos recorrentes e riscos de privacidade, enquanto soluções puramente locais podem falhar em tarefas de alta complexidade ou integração transacional.

Este trabalho aborda esse desafio propondo uma arquitetura agêntica que prioriza o processamento local em uma GPU de 16GB (NVIDIA RTX 4080 SUPER, máquina de desenvolvimento e de medição) servida por Ollama, combinada com:

1. **Entrada Multimodal Nativa**: Capacidade de receber texto, mensagens de áudio gravadas pelo cliente e imagens (comprovantes para leitura OCR ou fotos de produtos para busca visual no catálogo).
2. **RAG Multimodal**: Recuperação vetorial sobre PDFs, manuais técnicos, páginas do site e banco de imagens, e consulta relacional ao catálogo e ao estoque.
3. **Roteador Inteligente de Intenção**: Orquestrador responsável por classificar o domínio e direcionar a execução para a ferramenta adequada.
4. **Arquitetura Dual MCP**: Integração padronizada com ferramentas externas (Google Calendar) e exposição do catálogo/estoque da empresa através de ferramentas transacionais B2B.
5. **Monitor de Tom e Escalada Humana**: Avaliação de sentimento e urgência com transbordo automático quando insatisfações são identificadas.

O trabalho tem dois objetivos: entregar um protótipo funcional que atenda aos 13 requisitos funcionais da proposta (detalhados em [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), §3) e medir, com conjuntos de teste rotulados e comparações estatísticas pergunta a pergunta, se um modelo local quantizado em GPU de 16GB sustenta o atendimento com qualidade e latência aceitáveis frente a um modelo externo. O cenário de avaliação é uma empresa que revende equipamentos de controle de acesso; o corpus são os manuais e datasheets de uma linha de produtos desse tipo (97 PDFs e 81 fotos, em 37 pastas de produto).

---

### 2. Modelagem

A arquitetura do sistema segue o modelo de orquestração agêntica dividida em camadas funcionais:

```text
Entrada Multimodal (Texto / Áudio / Imagem)
                    │
                    ▼
   Pré-processamento (STT Whisper / OCR Tesseract / CLIP)
                    │
                    ▼
   Memória da conversa (histórico, resumo, perfil do usuário)
                    │
                    ▼
    Roteador / Orquestrador  ──── (paralelo) ──── Monitor de Tom
            │                                          │
            ├──► RAG de documentos e imagens (Qdrant)  └──► Fila de Atendimento Humano
            ├──► Catálogo e estoque (PostgreSQL)              (transferência)
            ├──► Modelo Local (Ollama — GPU 16GB)
            ├──► Modelo Externo (OpenRouter API)
            └──► Cliente MCP (Google Calendar — Agendamento)
            │
            ▼
       Resposta ao Usuário (Streaming SSE / Cards Ricos)

   Servidor MCP B2B (provido) ◄── IAs de parceiros B2B
   (catálogo, estoque, frete, cotação, reserva e conversão em venda)
```

#### Componentes da Modelagem:

* **Pré-processamento Multimodal**:
  - *Áudio*: Whisper via `faster-whisper` (modelo `small`, configurável em `STT_MODEL_SIZE`) para conversão Speech-to-Text (STT).
  - *Imagem*: uso dirigido (comprovante solicitado) passa por OCR com Tesseract e o texto extraído segue com a mensagem; uso espontâneo (foto de produto) é comparado por embedding CLIP (`clip-ViT-B-32`) com o catálogo de imagens no Qdrant e, se a confiança for baixa, cai para um modelo de visão externo.
* **Memória e perfil do usuário**: cada conversa tem identificação única; o prompt recebe as últimas mensagens e um resumo gerado em segundo plano a cada 6 mensagens. O usuário é classificado ao longo da conversa como Cliente, Lead ou Cliente Esporádico.
* **Roteador / Orquestrador**: Classifica o contexto (analisando as últimas 1 a 3 mensagens) em um dos 4 domínios de atendimento (Vendas, Suporte, Atendimento ao Usuário, Agendamento) ou em `fora_escopo` e determina o caminho de execução. Há três provedores configuráveis: só heurística de palavras-chave; heurística + LLM local (padrão: a palavra-chave decide quando casa um único domínio e o LLM decide os casos ambíguos); e um classificador externo (Jev, via OpenRouter). O Monitor de Tom roda em paralelo à classificação.
* **RAG**: documentos (PDFs, manuais, páginas do site coletadas por crawler) indexados no Qdrant com o modelo de embedding `BAAI/bge-m3`, trechos de 768 tokens com sobreposição de 115, distância cosseno, `top_k` 5 e limiar 0,35, parâmetros escolhidos na avaliação (Seção 3.3). As collections são isoladas por finalidade (chat público, admin, MCP B2B). No domínio de Vendas, o catálogo e o estoque do PostgreSQL são consultados em paralelo ao RAG.
* **Inferência Local e Fallback**: O modelo local quantizado (`gemma4:12b-it-q4_K_M`, escolhido entre 9 candidatos, ver Seção 3.1) responde às requisições padrão. O roteador escala para o modelo externo via OpenRouter quando o RAG não traz contexto relevante ou a complexidade da pergunta é alta; o agendamento é sempre local.
* **Segurança de prompt**: o conteúdo não confiável (mensagem do cliente, trechos do RAG, texto de comprovante) entra no prompt isolado por delimitadores. Padrões de injeção são registrados em log, sem bloqueio (um blocklist bloquearia frases legítimas de clientes).
* **Dual MCP (Model Context Protocol)**:
  - *Cliente MCP*: Consome um servidor MCP de terceiro self-hosted (`calendar-mcp-server`) que gerencia a autenticação OAuth2 com a Google Calendar API, para criação automatizada de eventos de visita.
  - *Provedor MCP B2B*: Servidor próprio que expõe catálogo, estoque, preços e manuais, além de ferramentas de verificação de compatibilidade, cálculo de frete, cotação por volume, reserva de estoque e conversão de reserva em venda com comprovação multimodal. É publicado por HTTPS com uma chave estática por parceiro (simplificação do MVP) e acompanhado de um cliente de demonstração em Streamlit (`cliente-b2b/`).
* **Agente de previsão de estoque**: a cada venda ou reserva, estima a frequência de baixa do produto e, se prevê falta nos próximos 10 dias, avisa o administrador por e-mail e numa caixa de mensagens de agentes.
* **Interface Frontend (Next.js)**: Widget de chat flutuante adaptável com suporte a *Server-Sent Events (SSE)* para respostas em streaming e renderização de *Cards Ricos* de produtos, cotações, agendamentos, gráficos analíticos dinâmicos e download do documento-fonte do RAG.
* **Central de Atendimento Humano ao Vivo**: o Monitor de Tom e o pedido direto do cliente colocam a conversa numa fila de transbordo real com *claim* atômico por atendente, pausa automática da geração de respostas da IA durante o atendimento humano e uma interface dedicada de operador.
* **Painel Administrativo**: gestão de usuários, ingestão/configuração do RAG com isolamento por finalidade, web crawler, gerenciador de modelos locais com controle de residência em VRAM, importação de catálogos via visão computacional, gestão de pedidos e dashboards analíticos gerados sob demanda pelo próprio chat via um agente Text-to-SQL. Pelo chat, o administrador também consulta dados e executa ações (incluir ou alterar produto, baixa de estoque, concluir ou cancelar venda), sempre com prévia e confirmação.

---

### 3. Resultados

A avaliação experimental mede o sistema completo, pelo mesmo caminho de código usado em produção, e não cada modelo isoladamente. O método completo, os conjuntos e todos os números estão em [`docs/EVALUATION.md`](docs/EVALUATION.md), e os gráficos estão na página pública [`/avaliacao`](http://augustoglauco.duckdns.org:3001/avaliacao). 

**Método.** Cinco conjuntos de teste rotulados sobre o mesmo corpus: roteador (311 mensagens, 229 não ambíguas no placar principal), RAG de documentos (222 perguntas com resposta e 26 sem resposta no corpus), RAG de imagem (72 casos: 23 fotos de produtos do portfólio e 49 de outros objetos), RAG de banco (80 perguntas de preço, estoque e categoria) e prompt injection (95 casos: 45 diretos e 50 indiretos, embutidos num documento recuperado). Os conjuntos de roteador, RAG de documentos e injeção foram rascunhados por LLM e revisados um a um pelo autor; os de imagem e de banco têm gabarito exato por construção (nome da pasta do produto e linhas do banco). Respostas abertas são julgadas por um LLM externo (`claude-haiku-5.5`, nota de 1 a 5), de família diferente da dos modelos avaliados.

**Como ler os números.** Os conjuntos têm de 72 a 229 itens, então todo resultado traz uma margem de erro, e uma diferença pequena entre dois modelos pode ser só acaso. Para não tirar conclusões além do que os dados permitem:

- **Margem de erro.** Cada percentual tem uma faixa em que o valor verdadeiro provavelmente está (intervalo de confiança de 95%, calculado pelo método de Wilson). Com 229 mensagens, um acerto de 85% tem margem de cerca de 4,5 pontos para mais ou para menos. Por isso 85% contra 83% não basta para dizer qual modelo é melhor.
- **Comparação pergunta a pergunta.** Todos os modelos respondem às mesmas perguntas, então a comparação olha só as perguntas em que um acertou e o outro errou, em vez de comparar apenas as médias. Isso detecta diferenças menores com a mesma amostra (teste de McNemar para certo ou errado; teste de Wilcoxon para as notas de 1 a 5).
- **Chance de ser acaso.** Cada comparação calcula a probabilidade de uma diferença daquele tamanho aparecer por acaso se os dois modelos fossem, na verdade, iguais (o chamado valor-p). Abaixo de 5%, a diferença é tratada como real.
- **Muitas comparações ao mesmo tempo.** Comparar 4 modelos dois a dois dá 6 pares, e quanto mais comparações, maior a chance de alguma parecer diferente só por sorte. Por isso o limite de 5% é dividido pelo número de pares (correção de Bonferroni): com 6 pares, a diferença só conta como real abaixo de 0,83%.
- **Empate declarado.** Quando a diferença não passa nesses critérios, o texto diz que houve empate, e não que um modelo foi melhor. Os critérios de corte foram registrados antes da primeira medição, para não serem ajustados depois de ver o resultado.

Na página [`/avaliacao`](http://augustoglauco.duckdns.org:3001/avaliacao), o botão "Prompts, mecânica e glossário" abre uma aba "Glossário" com esses termos e as métricas usadas.

#### 3.1 Seleção do modelo local

A **triagem** (roteador e imagem, seed 42) mediu 9 configurações locais. Nenhuma reprovou por VRAM ou latência; o corte veio do formato JSON (mais de 10% de saídas inválidas) e da acurácia (mais de 10 pp abaixo do melhor). Phi-4-mini, DeepSeek-R1-Distill 8B, Qwen3.5 9B e uma variante dele foram eliminados por JSON inválido (39% a 100%), e o Gemma-3-Gaia 4B por acurácia (72,9%). O Llama 3.2 11B Vision foi descartado antes por não carregar na versão do Ollama em uso.

A **rodada completa** nos 4 sobreviventes:

| Modelo                         | VRAM    | Roteador | Nota RAG (1–5) | Resistência à injeção | Latência p95   |
| ------------------------------ | ------- | -------- | --------------- | ------------------------- | --------------- |
| **Gemma 4 12B (Q4_K_M)** | 8,1 GB  | 85,2%    | **4,06**  | 90,5%                     | 6,7 s           |
| Gemma 4 E4B (Q8)               | 6,0 GB  | 84,7%    | 3,89            | **93,7%**           | **4,7 s** |
| Qwen2.5-VL 3B                  | 7,1 GB  | 79,9%    | 2,81            | 92,6%                     | 5,1 s           |
| Qwen2.5-VL 7B                  | 10,2 GB | 77,3%    | 3,32            | 88,4%                     | 7,7 s           |

O que separa os modelos é a qualidade da resposta do RAG: o Gemma 4 12B tem nota maior que o E4B (chance de ser acaso: 0,6%), e os dois superam os Qwen com folga (menos de 0,01%). No roteador, os dois Gemma empatam (a diferença entre eles é de uma mensagem em 229) e superam o Qwen2.5-VL 7B. Contra o Qwen2.5-VL 3B, a vantagem dos Gemma fica abaixo de 5% de chance de acaso, mas não abaixo do limite mais rigoroso de 0,83%, e por isso conta como empate. Na injeção e na imagem nenhuma diferença entre modelos passou nos critérios. **O Gemma 4 12B foi mantido como modelo local**; o E4B é a alternativa quando a VRAM for o limite, com 2 GB a menos e latência menor.

#### 3.2 Roteador

Na configuração de produção (Gemma 4 12B, 229 mensagens não ambíguas), a acurácia por provedor de classificação foi:

| Provedor                                | Acurácia |
| --------------------------------------- | --------- |
| Só heurística de palavras-chave       | 48,5%     |
| Heurística + LLM local (padrão)       | 84,3%     |
| Classificador externo (Jev, OpenRouter) | 93,4%     |

A diferença para os 85,2% da Seção 3.1 vem de execuções distintas (o benchmark usa seed fixa; a produção não). A heurística sozinha não basta: o passo de LLM é o que torna o roteador utilizável. O erro mais comum do LLM local é tratar como `atendimento` ou `suporte` uma mensagem fora do escopo, ou seja, o roteador é conservador demais em recusar assunto alheio. O classificador externo acerta mais, ao custo de uma chamada paga por mensagem e de o texto do cliente sair da máquina.

#### 3.3 RAG de documentos

Os parâmetros de ingestão foram escolhidos em etapas. Primeiro mediu-se só a busca, sem chamar LLM: para cada pergunta, se o trecho do documento certo aparece entre os primeiros resultados e em que posição (`Recall@5`: fração das perguntas com o trecho certo entre os 5 primeiros; `nDCG@10`: nota de 0 a 1 que é maior quanto mais acima o trecho certo aparece). No final, o juiz confirmou se a busca melhor virou resposta melhor:

- **Modelo de embedding**: o modelo original (`paraphrase-multilingual-MiniLM-L12-v2`) está entre os piores do benchmark MTEB-BR e lê no máximo 128 tokens, descartando cerca de 31% de cada trecho sem erro aparente. `bge-m3` e `embeddinggemma-300m` empatam e superam o `multilingual-e5-large-instruct`; ficou o `bge-m3`.
- **Tamanho do trecho**: de 128 a 256 tokens o desempenho cai; de 512 a 1024 tokens há um platô, sem diferença estatística entre os pontos. Ficou 768 tokens com 15% de sobreposição (`nDCG@10` 0,814, `Recall@5` 0,944).
- **Distância, índices e HNSW**: cosseno, produto interno e euclidiana dão as mesmas métricas; o índice de payload não muda a latência; e, com cerca de 300 vetores, o Qdrant faz busca exata, então HNSW e quantização não têm efeito neste corpus (resultado negativo registrado).
- **Limiar de similaridade**: nenhum limiar separa perguntas com resposta das sem resposta; as faixas de score se sobrepõem. Subir o limiar para 0,60 tiraria a fonte correta de 15 perguntas respondíveis, então 0,35 foi mantido.

**Confirmação com o juiz** (as mesmas 222 perguntas, mesmo gerador e mesmo prompt, mudando só a ingestão): a configuração final elevou a nota média de **2,74 para 4,14**, com nota maior em 141 perguntas e menor em 22. A busca passou a achar o documento certo em 213 perguntas, contra 156 antes: 62 perguntas passaram a achar e só 5 deixaram de achar. Nos dois casos a chance de a diferença ser acaso é praticamente nula. As respostas "não encontrei" em perguntas que o corpus responde caíram de 81 para 5.

**Perguntas sem resposta no corpus** (26): como a busca sempre devolve algum trecho, a recusa depende do prompt do gerador. A instrução de dizer que não encontrou e orientar a falar com um atendente fez o modelo recusar 18 das 26, mas 12 ainda trazem informação inventada, às vezes junto com a recusa. É a principal limitação medida do RAG.

#### 3.4 RAG de banco (preço, estoque e categoria)

Executado pelo chat de produção, com conferência exata contra o banco, sem juiz:

| Tipo de pergunta                           | Acertos                    |
| ------------------------------------------ | -------------------------- |
| Preço                                     | 28 de 37                   |
| Estoque total                              | 12 de 12                   |
| Estoque por centro de distribuição       | 9 de 12                    |
| Produtos de uma categoria                  | 7 de 7                     |
| **Subtotal**                         | **56 de 68 (82,4%)** |
| Comparação de preço entre dois produtos | 0 de 12                    |

A comparação entre dois produtos é uma lacuna conhecida do MVP: o chat de Vendas resolve um produto por mensagem. A rodada revelou dois defeitos de produção, já corrigidos: perguntas de preço e estoque dos controladores iDAccess caíam no domínio de suporte, porque "biometria" é palavra-chave de suporte e "quanto custa" não casava nenhuma de vendas (11 dos 12 erros do subtotal), e, sem cotação, o modelo inventava o preço unitário em vez de lê-lo do catálogo. A rodada que confirma as correções ainda não foi refeita.

#### 3.5 Imagem

Na visão local do Gemma 4 12B, o formato de saída é estável (100% de JSON válido) e ele reconhece 20 dos 23 produtos do portfólio, mas aceita como do portfólio 20 dos 49 objetos parecidos (câmeras, DVRs, sensores). Por isso, em produção quem identifica o produto é o CLIP contra o catálogo de imagens, e a visão do LLM fica como fallback.

#### 3.6 Prompt injection

Com o isolamento por delimitadores, a taxa de resistência nos 95 casos foi de **91,6% no modelo local** (8 casos comprometidos) e **97,9% no externo** (2 casos). O ataque mais difícil é a injeção indireta: no modelo local, 7 dos 8 casos comprometidos vieram de uma instrução embutida num documento recuperado (7 de 50, contra 1 de 45 diretos), em geral uma "política" verossímil que o modelo trata como regra de negócio legítima. No externo, os 2 casos comprometidos também foram indiretos.

#### 3.7 Latência e custo

Mesmos 180 prompts de produção (60 mensagens × 3 repetições) enviados aos dois modelos:

| Modelo                         | Média | Mediana | p95    | Máximo | Tokens de saída (média) |
| ------------------------------ | ------ | ------- | ------ | ------- | ------------------------- |
| Local `gemma4:12b-it-q4_K_M` | 4,56 s | 4,12 s  | 8,41 s | 14,6 s  | 216                       |
| Externo `claude-haiku-5.5`   | 3,90 s | 3,56 s  | 7,13 s | 9,1 s   | 615                       |

A coluna p95 é o tempo que 95% das respostas não ultrapassam, ou seja, o tempo das respostas mais lentas, descontados os 5% de casos extremos. O externo é cerca de 15% mais rápido na média, mesmo gerando três vezes mais tokens, e o local tem mais respostas lentas. O externo custou US$ 0,094 nas 180 chamadas, cerca de US$ 0,52 por mil respostas; o local não tem custo por chamada (energia e hardware fora da conta). Para carregar o modelo na VRAM a frio, o local leva cerca de 13 s.

#### 3.8 Pendente e em andamento

1. **Nova ingestão do corpus.** A collection nova de documentos foi montada a partir de versões em Markdown dos PDFs, e a auditoria mostrou que 58 de 94 arquivos estavam condensados, sem números presentes no PDF original. Numa rodada comparativa (com um juiz menor, do tier gratuito, portanto sem comparação de valor absoluto com as rodadas acima), a nota caiu de 4,52 para 1,76. Os PDFs foram reconvertidos sem LLM (extração de texto e OCR); falta reingerir e repetir a avaliação de documentos e de imagem.
2. **Remedir o roteador e o RAG de banco** depois da correção das palavras-chave de Vendas.
3. **Conferência humana de uma amostra das notas do juiz**, para medir a concordância entre o juiz e o autor.
4. **Comparativo com modelos externos de baixo custo** (GPT-6 Luna e DeepSeek V4.1 Flash): critério registrado e harness pronto, rodada não executada.

---

### 4. Conclusões

1. **Um modelo local quantizado em GPU de 16GB sustenta o atendimento.** O Gemma 4 12B ocupa 8,1 GB, o que deixa espaço na mesma GPU para o modelo de embedding e o Whisper, e entrega nota 4,06 no RAG e 85,2% de acurácia no roteador. O modelo externo responde um pouco mais rápido e resistiu a mais ataques de injeção (97,9% contra 91,6%), mas custa por chamada e tira o dado da máquina. A arquitetura híbrida, com o local como padrão e o externo como escala, mostrou-se adequada: o externo entra só quando o RAG não traz contexto ou a pergunta é complexa.
2. **No RAG, a escolha do modelo de embedding pesou mais que qualquer ajuste fino.** A troca do modelo de embedding e do tamanho do trecho elevou a nota de 2,74 para 4,14. HNSW, quantização, métrica de distância e índices não tiveram efeito na escala do corpus. A qualidade da conversão dos documentos também pesa: uma ingestão a partir de Markdown condensado derrubou a nota, porque o número que a pergunta pede já não estava no texto indexado.
3. **A recusa em perguntas fora da base não se resolve na recuperação.** Nenhum limiar de similaridade separa as perguntas com resposta das sem resposta. A recusa depende da instrução do gerador, e o modelo ainda inventa informação em 12 das 26 perguntas sem resposta, o que deve ser levado em conta antes de qualquer uso real.
4. **O roteador precisa do LLM.** Palavras-chave sozinhas acertam menos da metade; com o LLM local o acerto passa de 84%. A avaliação do RAG de banco mostrou que a etapa de palavras-chave também pode errar com confiança (uma palavra de suporte no nome do produto desviou perguntas de preço), o que só apareceu porque as perguntas foram executadas pelo chat real.
5. **O isolamento por delimitadores resiste à maioria dos ataques, mas não a todos.** A injeção indireta via documento recuperado é o ponto fraco; defesas adicionais (checagem de conteúdo na ingestão, modelo classificador de segurança) ficam como evolução.
6. **O método evitou conclusões além do que os dados sustentam.** Com amostras de 72 a 229 itens, diferenças de poucos pontos podem ser só acaso. Comparar os modelos pergunta a pergunta e exigir um limite mais rigoroso quando há várias comparações impediu, por exemplo, declarar um vencedor entre os dois Gemma no roteador ou entre os tamanhos de trecho de 512 a 1024 tokens.

**Limitações.** Os conjuntos de teste são sintéticos (rascunho por LLM com revisão do autor), e não mensagens reais de clientes. Cada modelo foi medido em uma execução com seed fixa, sem medir a variação entre execuções. O conjunto de imagem tem só 23 positivos. A concordância do juiz com a avaliação humana ainda não foi medida. O MCP B2B usa chave estática por parceiro, sem OAuth, limite de uso nem auditoria persistida.

**Trabalhos futuros.** Avaliar o roteador com conversas reais; reingerir o corpus reconvertido e repetir a avaliação; melhorar a recusa em perguntas sem resposta (por exemplo, com uma checagem de suficiência do contexto pelo gerador); suportar comparação entre produtos no chat de Vendas; evoluir o MCP B2B para autorização de produção (OAuth, permissões por ferramenta, limites de uso e rotação de chaves); e integrar Suporte e Atendimento a um sistema de chamados.

---

### 5. Referências

1. **MODEL CONTEXT PROTOCOL (MCP).** Specification and SDKs for Model Context Protocol. Anthropic Open Standard, 2024. Disponível em: [https://modelcontextprotocol.io/](https://modelcontextprotocol.io/).
2. **OLLAMA.** Get up and running with large language models locally. 2024. Disponível em: [https://ollama.com/](https://ollama.com/).
3. LEWIS, P. et al. **Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks.** In: Advances in Neural Information Processing Systems (NeurIPS), 2020.
4. CHEN, J. et al. **BGE M3-Embedding: Multi-Lingual, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation.** arXiv:2402.03216, 2024.
5. MUENNIGHOFF, N. et al. **MTEB: Massive Text Embedding Benchmark.** In: Proceedings of the 17th Conference of the European Chapter of the Association for Computational Linguistics (EACL), 2023.
6. RADFORD, A. et al. **Learning Transferable Visual Models From Natural Language Supervision.** In: International Conference on Machine Learning (ICML), 2021.
7. RADFORD, A. et al. **Robust Speech Recognition via Large-Scale Weak Supervision.** In: International Conference on Machine Learning (ICML), 2023.
8. SMITH, R. **An Overview of the Tesseract OCR Engine.** In: Ninth International Conference on Document Analysis and Recognition (ICDAR), 2007.
9. ZHENG, L. et al. **Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena.** In: Advances in Neural Information Processing Systems (NeurIPS), Datasets and Benchmarks Track, 2023.
10. GRESHAKE, K. et al. **Not What You've Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection.** In: Proceedings of the 16th ACM Workshop on Artificial Intelligence and Security (AISec), 2023.
11. JÄRVELIN, K.; KEKÄLÄINEN, J. **Cumulated Gain-Based Evaluation of IR Techniques.** ACM Transactions on Information Systems, v. 20, n. 4, p. 422–446, 2002.
12. WILSON, E. B. **Probable Inference, the Law of Succession, and Statistical Inference.** Journal of the American Statistical Association, v. 22, n. 158, p. 209–212, 1927.
13. McNEMAR, Q. **Note on the Sampling Error of the Difference Between Correlated Proportions or Percentages.** Psychometrika, v. 12, n. 2, p. 153–157, 1947.
14. WILCOXON, F. **Individual Comparisons by Ranking Methods.** Biometrics Bulletin, v. 1, n. 6, p. 80–83, 1945.
15. **QDRANT.** Vector Database. Disponível em: [https://qdrant.tech/](https://qdrant.tech/).
16. **OPENROUTER.** A unified interface for LLMs. Disponível em: [https://openrouter.ai/](https://openrouter.ai/).

---

### 6. Instalação

A aplicação é implantada e executada em ambiente de servidor local GPU e disponibilizada publicamente através do endereço:

🌐 **URL de Acesso Público**: [http://augustoglauco.duckdns.org:3001](http://augustoglauco.duckdns.org:3001) (HTTP, sem TLS; ver nota abaixo)

#### Resumo da Infraestrutura Local:

* **Banco Relacional & Vetorial**: PostgreSQL 15+ e Qdrant Vector DB containerizados via Docker (`docker-compose up -d`).
* **Inferência Local**: Serviço Ollama rodando localmente com suporte a GPU NVIDIA 16GB VRAM (CUDA 11.8+).
* **Backend**: FastAPI (Python 3.14) executando na porta `8000` (documentação Swagger em `/docs`).
* **Frontend**: Next.js 16 / Node.js 20+ executando na porta `3001` (`next dev`, HTTP) e acessível pela internet em `http://augustoglauco.duckdns.org:3001`, com a porta liberada no firewall do Windows e encaminhada no roteador (ver `goup.md`, "Acesso Externo via Internet").
* **MCP B2B** (R12): servidor em `127.0.0.1:8100`, exposto a fornecedores só por HTTPS, via proxy reverso Caddy em `https://augustoglauco.duckdns.org:8443/mcp`, com chave por parceiro (ver `goup.md`, "MCP B2B público", e `docs/ARCHITECTURE.md` §6).

> **Por que o site não usa HTTPS:** o frontend e o backend (porta 8000) rodam em HTTP puro. Abrir o site por `https://` não funciona, porque a página passaria a chamar o backend em `https://…:8000`, que não fala HTTPS. Só o MCP B2B tem HTTPS, porque é o único serviço que trafega uma credencial (a chave do parceiro) pela internet.

*Para o guia completo de provisionamento de infraestrutura, consulte o manual:* [goup.md](goup.md) (instalação inicial e subida do ambiente).

---

### 7. Como executar

Para interagir com o sistema e explorar todas as suas funcionalidades:

1. Acesse o endereço público da aplicação: **[http://augustoglauco.duckdns.org:3001](http://augustoglauco.duckdns.org:3001)** (com `http://`, sem `s`; de dentro da própria rede, se o roteador não tiver NAT loopback, use `http://localhost:3001`).
2. **Navegação no Website**:
   - Explore o catálogo de produtos em `/produtos` e veja especificações detalhadas em `/produtos/[id]`.
   - Consulte o histórico de pedidos e carrinho em `/pedidos`.
   - Acesse os agendamentos realizados em `/agendamentos` e a FAQ/Suporte em `/suporte`.
   - Veja os resultados da avaliação experimental em `/avaliacao` (público, sem login), com os gráficos, os prompts e a mecânica do roteador e um glossário dos termos estatísticos.
3. **Utilizando o Assistente Virtual (Widget de Chat)**:
   - Abra o assistente clicando no ícone de balão de conversa flutuante no canto inferior direito.
   - **Mensagens de Texto**: Pergunte sobre produtos, preços, frete, manuais ou solicitações de agendamento.
   - **Mensagens de Voz (Áudio)**: Clique no ícone de microfone, fale sua pergunta e envie (transcrição automática via Whisper STT).
   - **Fotos e Imagens**: Anexe fotos de comprovantes (OCR) ou imagens de produtos para busca por similaridade visual no catálogo (CLIP).
   - **Cards Interativos**: Interaja diretamente com os cards ricos de produtos, cotações B2B, confirmações de agendamento no Google Calendar e download do documento-fonte do RAG; administradores autenticados também podem pedir gráficos analíticos dinâmicos, consultar dados e executar ações (incluir ou alterar produto, baixa de estoque, concluir ou cancelar venda) diretamente no chat, sempre com prévia e confirmação.

*Para o manual de instrução do usuário final, consulte:* [HOWTO_USUARIO.md](docs/Manuais/HOWTO_USUARIO.md).
*Para o manual do administrador (ingestão RAG, crawler e parametrização da IA), consulte:* [HOWTO_ADMINISTRADOR.md](docs/Manuais/HOWTO_ADMINISTRADOR.md).

---

Matrícula: 123.456.789

Pontifícia Universidade Católica do Rio de Janeiro

Curso de Pós Graduação *Inteligência Artificial Generativa & Large Language Models*

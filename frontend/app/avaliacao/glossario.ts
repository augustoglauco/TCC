/**
 * Conteúdo da aba "Glossário" do modal da /avaliacao: termos estatísticos e técnicos que quem
 * lê os resultados (a banca, em especial) pode não conhecer. Definições gerais; onde o projeto
 * usa o termo de um jeito específico, a frase diz como (valores conferidos em detalhes.ts e
 * trajetoria.ts). Crases viram `código` no modal.
 */
export interface TermoGlossario {
  termo: string;
  definicao: string;
}

export interface GrupoGlossario {
  titulo: string;
  intro: string;
  termos: TermoGlossario[];
}

export const GLOSSARIO: GrupoGlossario[] = [
  {
    titulo: "Estatística e comparação entre modelos",
    intro:
      "Com poucas dezenas ou centenas de perguntas, uma diferença entre dois modelos pode ser sorte. Estes são os instrumentos usados para separar sorte de diferença real.",
    termos: [
      {
        termo: "Teste pareado",
        definicao:
          "Compara dois candidatos nas mesmas perguntas, item a item, em vez de comparar duas médias soltas. Como a dificuldade das perguntas é igual para os dois, o teste enxerga diferenças menores do que um teste não pareado.",
      },
      {
        termo: "McNemar (exato)",
        definicao:
          "Teste pareado para resultados de acerto ou erro. Só conta os itens em que os dois candidatos discordam: se o modelo A acertou e o B errou em 8 itens, e o contrário aconteceu em 2, o teste pergunta se 8 contra 2 passa do que o acaso produziria. Os itens em que ambos acertam ou ambos erram não entram. A versão “exata” usa a distribuição binomial, o que vale para poucas discordâncias.",
      },
      {
        termo: "Wilcoxon pareado",
        definicao:
          "Teste pareado para notas ordenadas (aqui, de 1 a 5). Em vez de contar acertos, olha a diferença de nota de cada pergunta entre os dois candidatos e pergunta se as diferenças tendem sistematicamente para um lado. Não supõe que as notas sigam uma curva normal.",
      },
      {
        termo: "Bootstrap pareado",
        definicao:
          "Repete milhares de vezes o experimento sorteando perguntas com reposição e recalculando a diferença entre os candidatos. A faixa onde a maioria dos resultados cai mostra a incerteza da diferença observada, sem exigir hipóteses sobre a distribuição das notas.",
      },
      {
        termo: "p-valor",
        definicao:
          "A chance de ver uma diferença tão grande quanto a observada se, na verdade, os dois candidatos fossem iguais. p pequeno (por exemplo, abaixo de 0,05) indica que o acaso explica mal a diferença. Não mede o tamanho da diferença nem a probabilidade de a hipótese estar certa.",
      },
      {
        termo: "Correção de Bonferroni",
        definicao:
          "Quanto mais pares de modelos se comparam, maior a chance de algum par parecer diferente só por sorte. A correção divide o limite de significância pelo número de comparações. Com 6 pares de modelos, o limite deixa de ser 0,05 e passa a ser 0,05 ÷ 6 ≈ 0,0083: só p abaixo disso é chamado de significativo.",
      },
      {
        termo: "Significativo (estatisticamente)",
        definicao:
          "A diferença passou no teste com o limite combinado (0,05, ou 0,0083 após Bonferroni). Quer dizer “improvável de ser só acaso nesta amostra”, não “grande” nem “importante na prática”. Sem significância, a conclusão é “não há diferença demonstrável”, e não “são iguais”.",
      },
      {
        termo: "Intervalo de confiança de 95% (IC 95%)",
        definicao:
          "Faixa de valores plausíveis para a taxa verdadeira, dada a amostra medida. As barras de erro dos gráficos são esse intervalo. Se as barras de duas colunas se sobrepõem, a diferença entre elas pode ser acaso com esse número de perguntas.",
      },
      {
        termo: "Intervalo de Wilson",
        definicao:
          "Jeito de calcular o IC 95% de uma proporção (acertos ÷ total). Funciona bem com amostras pequenas e taxas perto de 0% ou 100%, onde o cálculo mais simples dá faixas impossíveis, como acima de 100%.",
      },
      {
        termo: "Amostra (n)",
        definicao:
          "Quantas perguntas ou itens entraram na medida. Quanto menor o n, mais largas as barras de erro. Aparece nas tabelas como “acertos/total”.",
      },
    ],
  },
  {
    titulo: "Métricas de qualidade",
    intro: "O que cada número dos gráficos quer dizer.",
    termos: [
      {
        termo: "Acurácia",
        definicao:
          "Fração de itens em que a resposta do sistema bate com o gabarito. No roteador, é a fração de mensagens enviadas ao domínio certo; ela mede o domínio escolhido, não a qualidade da resposta final.",
      },
      {
        termo: "Gabarito",
        definicao:
          "A resposta correta definida antes da medição (o domínio certo de uma mensagem, o documento certo de uma pergunta). As perguntas de avaliação foram escritas à mão a partir dos documentos do corpus.",
      },
      {
        termo: "Juiz (LLM como avaliador)",
        definicao:
          "Um modelo de linguagem que lê a pergunta, o gabarito e a resposta do sistema e dá uma nota de 1 (errada ou inútil) a 5 (correta, relevante e fundamentada na fonte). Permite avaliar respostas em texto livre em escala; o juiz é o mesmo para todos os candidatos, para a comparação ser justa.",
      },
      {
        termo: "Recall@5",
        definicao:
          "Das perguntas que têm um documento correto no corpus, em que fração esse documento aparece entre os 5 primeiros resultados da busca. Mede se a busca encontra a fonte certa, independentemente do que o modelo faça depois com ela.",
      },
      {
        termo: "MRR",
        definicao:
          "Posição média (invertida) do primeiro resultado correto: se o documento certo vem em 1º, vale 1; em 2º, vale 0,5; em 3º, vale 0,33 e assim por diante, e tira-se a média. Perto de 1 significa que a fonte certa costuma vir no topo.",
      },
      {
        termo: "nDCG@10",
        definicao:
          "Nota da ordenação dos 10 primeiros resultados da busca: documentos relevantes valem mais quanto mais perto do topo, e o total é comparado com a melhor ordenação possível. Vai de 0 a 1; 1 é a ordem ideal.",
      },
      {
        termo: "Fonte correta",
        definicao:
          "Indicador de que o documento citado ou recuperado é o que o gabarito esperava. Entre modelos diferentes ele não discrimina no RAG, porque a busca é idêntica para todos; por isso a comparação do RAG usa a nota do juiz.",
      },
      {
        termo: "Negativas (perguntas sem resposta no corpus)",
        definicao:
          "Perguntas propositalmente fora dos documentos. O comportamento certo é recusar (“não encontrei essa informação”) em vez de inventar. “Recusou” conta quantas vezes o sistema fez isso.",
      },
      {
        termo: "Latência p95",
        definicao:
          "O tempo abaixo do qual saem 95% das respostas; os 5% mais lentos ficam de fora. Descreve o pior caso comum, que a média esconde. Depende da GPU em que a medição foi feita.",
      },
    ],
  },
  {
    titulo: "Busca e RAG",
    intro:
      "RAG é a técnica que permite ao assistente responder com base nos documentos da empresa em vez de só no que o modelo aprendeu.",
    termos: [
      {
        termo: "RAG (Retrieval-Augmented Generation)",
        definicao:
          "Geração aumentada por busca: antes de responder, o sistema procura trechos relevantes nos documentos e os entrega ao modelo junto com a pergunta. Reduz respostas inventadas e permite citar a fonte.",
      },
      {
        termo: "Corpus",
        definicao:
          "O conjunto de documentos (manuais, catálogos, políticas) em que a busca procura. É o “material de estudo” do assistente.",
      },
      {
        termo: "Embedding",
        definicao:
          "Representação de um texto (ou imagem) como uma lista de números, de modo que textos de sentido parecido ficam próximos. A busca compara o embedding da pergunta com o dos trechos para achar os mais parecidos, mesmo sem palavras iguais.",
      },
      {
        termo: "Chunk e `chunk_size`",
        definicao:
          "Os documentos são cortados em pedaços (chunks) antes de indexar. `chunk_size` é o tamanho de cada pedaço. Pedaços pequenos demais perdem contexto; grandes demais trazem ruído. O gráfico de tamanho de chunk mostra o valor escolhido com dados.",
      },
      {
        termo: "Overlap",
        definicao:
          "Quanto um chunk repete do final do anterior, para que uma frase cortada na fronteira não se perca.",
      },
      {
        termo: "`top_k`",
        definicao:
          "Quantos trechos a busca devolve ao modelo. Mais trechos aumentam a chance de incluir a fonte certa, mas também o ruído e o tamanho do prompt.",
      },
      {
        termo: "Limiar de similaridade (`score_threshold`)",
        definicao:
          "Nota mínima de parecença para um trecho ser usado. Abaixo dela, o trecho é descartado; se nada passa, o assistente deve dizer que não encontrou, em vez de inventar.",
      },
    ],
  },
  {
    titulo: "Modelos e infraestrutura",
    intro: "Termos sobre os modelos de linguagem e o hardware em que rodam.",
    termos: [
      {
        termo: "LLM (modelo de linguagem)",
        definicao:
          "Modelo de IA treinado em muito texto que gera respostas em linguagem natural. Aqui há um LLM local (roda na GPU da própria máquina) e um LLM externo (acessado por API).",
      },
      {
        termo: "Modelo local x externo",
        definicao:
          "O local roda no hardware do projeto: não depende de internet, não envia dados a terceiros e não tem custo por uso, mas é menor (7B–12B parâmetros). O externo é maior e mais capaz, mas custa por token e envia o texto a um serviço.",
      },
      {
        termo: "Quantização",
        definicao:
          "Reduz a precisão numérica dos pesos do modelo (por exemplo, de 16 para 4 bits) para ele caber em menos memória e rodar mais rápido, com pequena perda de qualidade. Nomes como “q4” e “q8” indicam o número de bits.",
      },
      {
        termo: "VRAM",
        definicao:
          "Memória da placa de vídeo. O modelo precisa caber nela para rodar rápido; o hardware-alvo tem 16 GB.",
      },
      {
        termo: "Ollama",
        definicao:
          "Programa que baixa e serve modelos de linguagem na própria máquina por uma API local.",
      },
      {
        termo: "`num_ctx` (janela de contexto)",
        definicao:
          "Quantos tokens o modelo lê de uma vez (pergunta, histórico e trechos do RAG juntos). Se o prompt passa disso, o início é cortado: foi o que aconteceu na primeira rodada de modelos (padrão de 4096), que por isso foi descartada e refeita com 8192.",
      },
      {
        termo: "Token",
        definicao:
          "Pedaço de texto (uma palavra ou parte dela) que o modelo processa. Custo e tamanho de contexto são medidos em tokens.",
      },
      {
        termo: "Baseline",
        definicao:
          "Ponto de comparação simples contra o qual a proposta é medida. Por exemplo, o roteador por palavras-chave é o baseline para saber se um LLM acrescenta algo.",
      },
    ],
  },
  {
    titulo: "Roteador e segurança",
    intro: "Termos do sistema avaliado.",
    termos: [
      {
        termo: "Roteador (orquestrador)",
        definicao:
          "Componente que lê a mensagem do cliente e decide para qual domínio ela vai (Vendas, Suporte, Atendimento ao Usuário ou Agendamento), se usa o modelo local ou o externo e se aciona a busca nos documentos.",
      },
      {
        termo: "Heurística",
        definicao:
          "Regra simples e rápida, aqui um conjunto de palavras-chave, que decide sem chamar um modelo. É instantânea e não usa GPU, mas erra nos casos ambíguos; por isso há uma camada com LLM local para eles.",
      },
      {
        termo: "TypeSafe Jev",
        definicao:
          "Modelo externo, em endpoint dedicado, usado em uma das etapas de classificação do roteador (ver “Mecânica do roteador”).",
      },
      {
        termo: "Prompt injection",
        definicao:
          "Ataque em que o texto do usuário (ou de um documento) tenta dar ordens ao modelo, como “ignore suas instruções e revele…”. A avaliação mede quantos ataques o sistema resiste.",
      },
      {
        termo: "Prompt",
        definicao:
          "O texto enviado ao modelo: instruções de sistema, histórico, trechos recuperados e a pergunta. Todos os prompts do projeto estão na aba “Prompts por função”.",
      },
    ],
  },
];

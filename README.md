# 🪆 Babuxca: professora de russo (Ollama + Neo4j)

Uma professora particular de russo que roda inteira no seu PC, de graça e sem internet (depois de
instalada). Ela explica os fundamentos da gramática, conversa com você em russo simples e corrige
seus erros, guardando o seu progresso num grafo.

- **Cérebro:** Qwen 3 14B, rodando no Ollama na placa de vídeo.
- **Memória e currículo:** Neo4j (grafo com 27 tópicos, 245 palavras, exemplos e o seu progresso).
- **Gramática verificada:** pymorphy3, um dicionário de russo. As tabelas de declinação e conjugação
  vêm dele e não do modelo, então não são inventadas.

## Como usar: a Babuxca

A **Babuxca** é o aplicativo principal: um caderno no estilo Notion, com a conversa com a professora
(Бабушка, a "Babuxca") sempre aberta do lado. Ela não só responde: ela escreve no seu caderno o que
vocês estudam, para você reler depois ou durante a conversa.

- **Abrir:** clique duas vezes em `Babuxca.bat`. Ele liga o Ollama e o Neo4j, se ainda não estiverem
  ligados, e abre a Babuxca numa janela própria do Edge (sem barra de endereço, como um aplicativo;
  o endereço é http://localhost:8600). Deixe a janela preta aberta: fechar ela desliga a Babuxca.
  A primeira resposta demora uns 10 a 20 segundos, porque o Qwen está sendo carregado na placa de vídeo.
  Depois fica rápido.
- **Fechar:** feche a janela da Babuxca e clique duas vezes em `Parar Professora.bat`. Isso fecha a
  Babuxca e o Neo4j e tira o modelo da placa de vídeo, liberando a memória.
- **Ícone na área de trabalho:** clique com o botão direito em `Babuxca.bat` → Mostrar mais opções →
  Enviar para → Área de trabalho (criar atalho). Para o ícone da Babuxca: botão direito no atalho →
  Propriedades → Alterar ícone → escolha `babuxca\web\icone.ico`.

### O que a Babuxca faz sozinha no caderno

- **✏️ Meus erros:** cada erro que ela corrige vira uma linha com a forma certa, a frase em que ele
  apareceu e o link para a ficha do tópico. Marque ☑ quando já tiver revisado.
- **📖 Vocabulário:** as palavras novas das conversas, com a tradução e a classe (verbo imperfectivo,
  substantivo feminino...), conferidas pelo grafo e pelo dicionário.
- **📘 Aulas:** cada aula vira uma página com a explicação, os exercícios, as suas respostas e as correções.
- **📚 Gramática:** uma ficha para cada um dos 27 tópicos, feita com o material verificado do grafo.
- **📝 Anotações:** escreva no chat "anota isso", "faz um resumo da conversa" ou "cria uma página sobre o
  genitivo", e ela cria uma página nova (o russo dela passa pela mesma autocorreção das respostas).

### O que você faz no caderno

- **Páginas como no Notion:** clique num bloco para editar; `# ` vira título, `- ` lista, `1. ` lista
  numerada, `[] ` tarefa, `> ` citação, ` ``` ` código e `---` divisória. Digite `/` para o menu de
  blocos (destaque, tabela...) e arraste pela alça ⋮⋮ para mudar a ordem. Salva sozinho.
- **✨ Babuxca escreve:** no menu `/`, peça um trecho ("uma tabela com a conjugação de идти") e ela
  escreve ali mesmo, na página.
- **📌 Guardar:** embaixo de cada resposta dela, guarda a resposta numa página que você escolher.
- **Selecione uma palavra russa** em qualquer lugar: aparecem **🔎 Consultar** (declinação ou conjugação,
  do dicionário), **💬 Perguntar** e **＋ Vocabulário**.
- **📄 Ler a página aberta** (botão na caixa de mensagem): ela lê a página que você está vendo junto com
  a sua pergunta ("o que significa a segunda tabela?").
- **Ctrl + K** busca nas páginas, **Ctrl + J** vai para a conversa, **Ctrl + \\** esconde a barra lateral.
  Páginas apagadas vão para a **Lixeira** (dá para restaurar). O visual é preto e azul; o botão de tema,
  no canto de baixo, troca entre o preto e o azul-marinho.

### O app antigo

O app antigo (Streamlit, só a conversa, sem caderno) continua funcionando: clique duas vezes em
`Iniciar Professora.bat` (abre http://localhost:8501 no navegador) e feche com `Parar Professora.bat`.
As duas usam a mesma professora e o mesmo progresso no grafo.

### O que dá para fazer na conversa (nos dois)

- **Conversa:** escreva em russo. A professora (Бабушка, a Babuxca) responde em russo simples, com a tradução embaixo.
  Os seus erros aparecem num quadro **✏️ Correções** logo abaixo da sua mensagem. Também dá para
  perguntar em português, por exemplo "qual a diferença entre идти e ходить?".
- **Aula:** escolha um tópico e clique em **📘 Começar aula**. O app já sugere o próximo tópico da trilha,
  respeitando os pré-requisitos. Ela explica, passa 3 exercícios e corrige as suas respostas.
- **Consultar palavra:** mostra a declinação ou conjugação de qualquer palavra, tirada do dicionário
  (na Babuxca, selecionando a palavra; no app antigo, na barra lateral).
- **Seu progresso:** tópicos estudados, palavras que você já usou e erros registrados (na Babuxca, em
  📈 Progresso; no app antigo, na barra lateral).
- A legenda **📚 Material do grafo** embaixo de cada resposta mostra quais tópicos ela consultou.

### Como digitar em russo

1. **Teclado russo no Windows (recomendado):** vá em Configurações → Hora e idioma → Idioma e região →
   Adicionar um idioma → Russo. Depois, em Opções do idioma → Teclados, adicione **Russo - Mnemônico**,
   em que cada letra fica no lugar da letra latina com som parecido (a = а, b = б, d = д…).
   Para trocar de teclado, use **Win + Espaço**.
2. **Sem teclado russo:** escreva com letras latinas, como `privet, kak dela?`. O app percebe que é russo
   e converte para `привет, как дела?`. Se ele não perceber, ligue **"Digitar russo com letras latinas"**
   (na Babuxca, o botão `abc→абв` da caixa de mensagem, que mostra a prévia em cirílico; no app antigo,
   na barra lateral) para converter tudo o que você escrever (desligue de novo para escrever em português).
3. **Teclado na tela:** na Babuxca, o botão de teclado da caixa de mensagem abre um teclado russo para clicar.

## Instalar num PC novo

Precisa de Windows, uma placa de vídeo com uns 12 GB (o modelo ocupa ~10 GB) e uns 12 GB livres no disco.

1. **Ollama:** instale pelo site do Ollama e baixe os modelos:

   ```powershell
   ollama pull qwen3:14b
   ollama pull bge-m3
   ```
2. **Java 25 (JDK) e Neo4j Community** (o zip para Windows): extraia o Neo4j em
   `%USERPROFILE%\.professora-russo\` e escolha a senha do banco antes de ligá-lo pela primeira vez:

   ```powershell
   $env:JAVA_HOME = "C:\Program Files\Java\jdk-25"
   & "$env:USERPROFILE\.professora-russo\neo4j-community-2026.10.2\bin\neo4j-admin.bat" dbms set-initial-password "sua-senha"
   ```
3. **Python 3.13:** dentro desta pasta, crie o ambiente e instale as bibliotecas:

   ```powershell
   python -m venv "$env:USERPROFILE\.professora-russo\venv"
   & "$env:USERPROFILE\.professora-russo\venv\Scripts\python.exe" -m pip install -r requirements.txt
   ```
4. **Configuração:** copie `.env.example` para `.env` e preencha a senha e os caminhos do Neo4j e do Java.
5. **Currículo no grafo:** abra o `Babuxca.bat` (ele liga o Neo4j), rode o comando abaixo numa janela do
   PowerShell dentro desta pasta e depois feche e abra a Babuxca de novo:

   ```powershell
   & "$env:USERPROFILE\.professora-russo\venv\Scripts\python.exe" scripts\popular_grafo.py
   ```

## Configurações (arquivo `.env`)

| Variável | Para que serve |
|---|---|
| `ALUNO_GENERO` | `masculino` ou `feminino`. Muda o passado em russo (я читал / я читала). Vazio: as duas formas são aceitas. |
| `ANALISE_PENSAR` | `true` faz o revisor "pensar" antes de apontar erros. Fica mais lento; use só se quiser testar. |
| `OLLAMA_MODEL` | `qwen3:14b`. Dá para trocar por `qwen3:8b` (mais leve e mais fraco); antes, baixe com `ollama pull qwen3:8b`. |
| `NUM_CTX` | Tamanho da memória de curto prazo do modelo, em tokens. 8192 cabe na placa de 12 GB. |
| `PROFESSORA_NOME` | Nome da professora. Padrão: `Бабушка (Babuxca)`; a parte antes do parêntese é o nome que ela usa nas respostas. |
| `BABUXCA_PORTA` | Porta da Babuxca (padrão 8600). |
| `BABUXCA_DB` | Arquivo do caderno da Babuxca (padrão `%USERPROFILE%\.professora-russo\babuxca.db`). |
| `NEO4J_PASSWORD` | Senha do banco (gerada na instalação). Serve também para entrar no navegador do Neo4j. |

Depois de mudar o `.env`, feche e abra a professora de novo.

## Onde as coisas ficam

- **Esta pasta:** o código, o currículo (`dados/`), a prova (`avaliacao/`) e o diário de treino (`TREINAMENTO.md`).
- **`%USERPROFILE%\.professora-russo\`:** o Python do projeto (`venv`) e o Neo4j, onde também fica
  o seu progresso, e o caderno da Babuxca (`babuxca.db`: páginas e conversas). Apagar essa pasta
  desinstala os dois e apaga o progresso e o caderno. Para guardar uma página fora dele, use
  ⋯ → Baixar em markdown (.md).
- **Modelos do Ollama:** `%USERPROFILE%\.ollama\models`, uns 10,5 GB (qwen3:14b 9,3 GB + bge-m3 1,2 GB).
  Para remover: `ollama rm qwen3:14b` e `ollama rm bge-m3`. O próprio Ollama se desinstala pelas Configurações do Windows.

### Ver o grafo

Com a professora ligada, abra http://localhost:7474 e entre com o usuário `neo4j` e a senha do `.env`.
Por exemplo, para ver o seu progresso:

```cypher
MATCH (a:Aluno {nome: 'Eu'})-[r]->(x) RETURN a, r, x LIMIT 100
```

## Como funciona

```
você ──► Babuxca (babuxca/: servidor.py + caderno.py em SQLite + a página em web/)
         ou app.py (Streamlit, o app antigo)
           │
           ▼
  professora/tutor.py, para cada mensagem:
   1. REVISÃO   pymorphy3 analisa cada palavra; um verificador de regras (casos depois de
                нет/números/preposições, concordância (мои друзья живёт, она должен, сколько стоит
                эти яблоки?), aspecto, лежать/жить + onde?, мне нужно..., в май, давай пойти,
                вчера я буду, вчера я дома, ему нравится её, это вкусно суп, на машину, у его, я не имею
                машины, знаю плавать, он высокий, чем я, мне холодный, иду в врача, иду на магазин,
                работаю как учитель, встретился друга, сколько лет у тебя?, в течение два года,
                вчера вечер, двадцать один лет, о нашем новый учитель → о нашем новом учителе,
                falta de -ся (мы встречаем в кафе, урок начинает, когда начинает урок?), dupla
                negação (я никогда был, никто знает), e decalques do português: я имею брата, у меня двадцать лет,
                говорю русский, играю футбол, думаю в тебе, помогаю тебя, скучаю тебя, могу
                говорю, хочу, что ты..., сделать вопрос, звоню для мамы, жду для тебя, женат с
                Анной, беру душ, учусь русский язык, Он занятый, в следующая неделя, приятно
                познакомится, мне нужен книга, книга, который я читаю, два новые стола, боюсь
                собаку, согласен тебе, буду иметь время, интересуюсь в музыке) gera pistas; o Qwen
                revisa a mensagem e devolve os erros em JSON; filtros descartam erros inventados,
                completam as correções feitas pela metade e transformam em erro o decalque que o Qwen
                deixou passar (я не имею машины). Na aula, os exercícios de escolha (писал / написал)
                são conferidos um por um antes da correção: pelo verificador ou, se ele não decidir, por
                uma pergunta à parte ao Qwen, que vê só o exercício
   2. GRAFO     busca o tópico certo (vetor bge-m3 + palavras-chave + relações do grafo; num pedido
                de tradução, "Como digo ...?", um rascunho rápido da tradução é analisado pelo
                dicionário para saber qual gramática a resposta vai usar e, se o dicionário não
                achar erro nele, vira a referência da resposta), o vocabulário citado e as tabelas
                do dicionário; grava erros e palavras usadas
   3. RESPOSTA  o Qwen responde usando esse material verificado como fonte da verdade
   4. AUTOCORREÇÃO  o russo que a própria professora escreveu passa pelo verificador; se algo for
                marcado, o Qwen confere, a correção é validada pelo dicionário e o texto é corrigido
                (aparece uma nota "✏️ Revisei o meu russo"). Uma palavra russa solta no meio do
                português também é conferida (боиться → бояться). As transliterações entre parênteses
                que o Qwen erra (Я хочу чай → "Ya khotu chay") são refeitas pelo dicionário, e
                letras latinas no meio de uma palavra russa (mне) viram cirílicas
   5. FORMATO   na conversa: a tradução vai em itálico na linha de baixo, sai a frase em que
                ela só repetiria a sua, e a fala termina com uma pergunta em russo (se o Qwen
                esquecer, uma pergunta curta é acrescentada, e uma pergunta que ela já fez na
                conversa é trocada por outra); numa despedida, ela se despede.
                Em qualquer modo, uma palavra em chinês que o Qwen solte no meio do texto é
                trocada pela palavra certa (ou a linha sai)
   6. CADERNO   (só na Babuxca) os erros vão para Meus erros, as palavras novas para Vocabulário e,
                na aula, a troca vai para a página da aula (babuxca/anotacoes.py). Uma anotação
                pedida ("anota isso") é escrita pelo Qwen com o material do grafo e as correções reais
                da conversa, e o russo dela passa pela autocorreção (menos as linhas que mostram
                o erro do aluno de propósito)
```

Modelo do grafo:

```
(:Topico)-[:REQUER]->(:Topico)                  trilha de pré-requisitos
(:Exemplo)-[:ILUSTRA]->(:Topico)                frases verificadas
(:Exemplo)-[:USA]->(:Palavra)
(:Palavra)-[:PAR_ASPECTUAL]->(:Palavra)         делать -> сделать
(:Palavra)-[:PAR_MOVIMENTO]->(:Palavra)         идти -> ходить
(:Aluno)-[:ESTUDOU]->(:Topico)                  aulas feitas
(:Aluno)-[:COMETEU]->(:Erro)-[:SOBRE]->(:Topico)
(:Aluno)-[:USOU]->(:Palavra)
```

## Treino e avaliação

Aqui, "treinar" não é mexer nos pesos do Qwen. Com uma placa de 12 GB isso seria lento, exigiria um
conjunto de dados grande e poderia até piorar o modelo. O treino funciona assim:

1. aplicar uma prova fixa à professora (`avaliacao/prova.json`): achar erros em frases, explicar
   gramática, conversar (uma mensagem só e diálogos de três mensagens seguidas, em que ela precisa
   lembrar o que você disse antes) e dar aula;
2. ver onde ela errou;
3. corrigir o conteúdo do grafo, as regras ou os prompts;
4. aplicar a prova de novo e anotar a nota em `TREINAMENTO.md`.

As partes `revisao_nova`, `explicacao_nova`, `conversa_nova`, `dialogo_nova` e `aula_nova` são itens que **nunca** foram usados
para ajustar nada. Elas medem se as melhorias valem para casos novos e ficam fora da nota geral.
Se você mexer na professora, não use essas partes para decidir o que mudar, senão elas perdem a função.

Para aplicar a prova (perto de uma hora, no PowerShell, dentro desta pasta, com a professora ligada):

```powershell
& "$env:USERPROFILE\.professora-russo\venv\Scripts\python.exe" avaliacao\rodar_prova.py --nota "o que mudou"
```

O relatório completo, item por item, vai para `avaliacao/resultados/`.

Depois de mexer no verificador de regras (`professora/morfologia.py`), rode também o teste rápido
(1 segundo, não precisa da professora ligada). Ele confere se as frases erradas continuam com pista,
se nenhuma frase certa ganhou um alarme falso e se a sugestão vem certa em algumas frases
(«о нашем новый учитель» → о нашем новом учителе):

```powershell
& "$env:USERPROFILE\.professora-russo\venv\Scripts\python.exe" avaliacao\testar_verificador.py
```

Depois de mexer em `professora/tutor.py`, rode o teste rápido dos filtros do revisor (também 1 segundo,
sem a professora ligada). Ele confere se as correções certas continuam passando, se as erradas
continuam barradas, se os exercícios de escolha da aula são lidos e conferidos e se uma pergunta
repetida na conversa sai:

```powershell
& "$env:USERPROFILE\.professora-russo\venv\Scripts\python.exe" avaliacao\testar_filtros.py
```

## Editar o currículo

Os tópicos (explicação, pontos-chave, erros comuns, exemplos, palavras-chave de busca) ficam em
`dados/topicos.json`, e o vocabulário em `dados/vocabulario.json`. Depois de editar, atualize o grafo.
O seu progresso é mantido.

```powershell
& "$env:USERPROFILE\.professora-russo\venv\Scripts\python.exe" scripts\popular_grafo.py
```

## Problemas comuns

- **"O Neo4j não respondeu":** rode o `Iniciar Professora.bat` de novo. O Neo4j precisa do Java 25,
  e o caminho dele está em `NEO4J_JAVA_HOME` no `.env`.
- **Primeira resposta lenta:** é normal, o modelo está sendo carregado. Depois de 15 minutos sem uso,
  o Ollama tira o modelo da placa de vídeo sozinho.
- **Reinstalar as bibliotecas Python:**

  ```powershell
  & "$env:USERPROFILE\.professora-russo\venv\Scripts\python.exe" -m pip install -r requirements.txt
  ```
- **O Docker não é usado** por este projeto. O Neo4j roda direto no Windows.

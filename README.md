<div align="center">

<img src="ui/mascot.svg" width="112" alt="Mascote do Azorius: três pontas brancas em volta de um olho que pisca e olha em volta, sobre fundo azul">

# Azorius

**Juiz e deckbuilder de Magic: The Gathering, em português e em inglês**

**Português** · [English](README.en.md)

</div>

Desenvolvo este protótipo em Python para consultar regras e cartas de Magic: The Gathering e montar
decks de Commander. Ele roda no seu computador, com a sua chave do Gemini, da OpenAI ou do Claude.

- **⚖️ Juiz:** responde dúvidas a partir das Comprehensive Rules, do texto das cartas e das notas oficiais. O veredito vem primeiro.
- **🃏 Decks:** cria um deck do zero, melhora uma lista, muda o Bracket ou gera um deck de uma vez, com preços em **R$**.
- **👥 Juiz de mesa:** um chat único para a mesa toda, aberto no celular com um código de 4 letras.
- **🎙️ Voz:** dite a pergunta e ouça a resposta.
- **🔗 Acesso externo:** o app inteiro no celular, por um link do Tailscale com login e senha.
- **🌐 Idioma:** telas e respostas em português ou em inglês, à escolha de cada pessoa.

## Começar

Você precisa do Python 3.11 ou mais novo (testado no 3.11 e no 3.13) e de uma chave de API do Gemini, da OpenAI ou do Claude.

1. Baixe o projeto e instale as dependências:

   ```bash
   git clone https://github.com/enzolfernandes/azorius
   cd azorius
   pip install -r requirements.txt
   ```

2. (Opcional) Crie um arquivo `.env` na pasta do projeto para não redigitar a chave:

   ```
   LLM_PROVIDER=gemini        # ou "openai" ou "claude"
   GOOGLE_API_KEY=...         # se gemini
   OPENAI_API_KEY=...         # se openai
   ANTHROPIC_API_KEY=...      # se claude
   GROQ_API_KEY=...           # opcional: ditado mais preciso (ver Voz)
   ```

3. Abra o app. No Windows, crie o atalho e use-o daí em diante (veja [No Windows](#no-windows-sem-terminal)):

   ```bash
   python scripts/create_shortcut.py
   ```

   Em outros sistemas:

   ```bash
   streamlit run app.py
   ```

4. Sem chave no `.env`, abra **Ajustes**, escolha o provedor, cole a chave e clique em **Aplicar**.
   Essa chave vale só para a sessão aberta e não é gravada em disco.

Na primeira vez, o app baixa as Comprehensive Rules e monta o índice de busca, o que leva alguns minutos
por provedor. Depois confere uma vez por semana se há versão nova e reindexa só o que mudou. Para
conferir na hora, rode `python scripts/setup_rules.py`.

## No Windows, sem terminal

O atalho **Azorius** da Área de Trabalho abre o app no navegador e deixa um ícone na bandeja, ao lado do
relógio. O Windows costuma esconder ícones novos atrás da seta **^**; arraste-o para a barra se quiser vê-lo
sempre.

- **Clique no ícone:** abre o app no navegador. Fechar a aba do navegador não fecha o Azorius, e o acesso externo continua no ar.
- **Reiniciar o servidor** (botão direito): fecha e abre só o servidor, no mesmo endereço, e relê o `.env`. As abas abertas se reconectam. Salas e respostas em andamento se perdem, e ele pergunta antes.
- **Ver registro de erros** (botão direito): o que antes aparecia no terminal, em `data/logs/azorius.log`. O da vez anterior fica ao lado, em `azorius-anterior.log`.
- **Iniciar com o Windows** (botão direito): vem desligado. Ligado, o Azorius sobe com o computador, só com o ícone, sem abrir o navegador; o link público volta junto se estava ligado.
- **Fechar o Azorius** (botão direito): tira o link do ar e encerra tudo. Se houver uma sala aberta ou uma resposta sendo escrita, pergunta antes.
- **Se o app parar sozinho,** um aviso aparece e o clique no ícone abre de novo.
- **Atalho clicado de novo:** volta para o Azorius que já está aberto, sem abrir outro.

Se você mover a pasta do projeto, rode `python scripts/create_shortcut.py` de novo e ligue
**Iniciar com o Windows** outra vez.

## Juiz

Escreva a dúvida citando as cartas pelo nome, naturalmente:

> Se eu controlo Doubling Season e uso a habilidade -2 da Vraska, Golgari Queen, quantas lealdades ela perde?

- **Cartas:** ele aceita apelidos e nomes em português. Para forçar um nome exato em inglês, use `[[colchetes duplos]]`.
- **Resposta:** pergunta e resposta em balões. As cartas da pergunta aparecem em cima e o veredito logo abaixo. A explicação começa fechada e cita as regras usadas.
- **Cartas consultadas:** as cartas de toda a conversa ficam em uma coluna à esquerda; no celular, no botão Cartas. Vale também na Mesa e nos Decks.
- **Conferir:** toque no nome de uma carta para ver a arte e no número de uma regra para ler o texto oficial, em inglês.
- **Coleções, lançamentos e metagame:** perguntas como "qual a melhor carta do Secret Lair de Duna?" usam a lista de cartas do Scryfall e até 3 buscas na web, com as fontes no fim da explicação. Com o Gemini não há busca na web, só a lista.
- **Dúvidas de regra** são respondidas sem a web.
- **Sem esperar na tela:** a resposta continua se você trocar de aba, de visual ou fechar o navegador. Ela fica no histórico (☰), em **Gerando agora**, desde o começo. Só fechar o Azorius a interrompe; aí a conversa oferece **Tentar de novo**. O ☰ aparece em todas as abas: em Ajustes, com todas as conversas; nas outras, com as da aba e o que estiver sendo gerado. A conversa da Mesa também fica salva, só para leitura depois que a sala fecha.

**Acerto:** em 23/12/2026, com o Claude, o juiz acertou as 29 perguntas da medição e a busca achou a regra
certa em 27. Foi uma rodada só, com perguntas de sim ou não; Gemini e OpenAI não foram medidos.

**Custo:** no mesmo dia, também com o Claude, cada dúvida de regra custou de US$ 0,03 a 0,04 e cada
pergunta com pesquisa na web, de US$ 0,10 a 0,19.

## Decks

Abra **Decks** e escolha o fluxo:

| Fluxo | O que você informa | O que recebe |
| --- | --- | --- |
| **Criar do zero** | O que você quer, em conversa | Pacotes de cartas em etapas: sinergia, ramp, draw, remoções, wipes e terrenos |
| **Melhorar lista** | Um deck pronto | O que falta no deck e trocas sugeridas; o que vier em `# Cortes` sai dele |
| **Mudar Bracket** | Um deck pronto e o Bracket desejado | As trocas para chegar lá, com o motivo de cada uma |
| **Geração rápida** | Comandante, Bracket e orçamento | A lista completa |

- **Deck pronto:** cole a lista (Archidekt, Moxfield, Arena ou `Nx Nome`) ou use o link de um deck público do Archidekt. O **Mudar Bracket** também parte do deck da conversa.
- **Escolha das cartas:** nos dois primeiros fluxos é da IA, que lê as notas oficiais. No **Mudar Bracket** e na **Geração rápida** é um cálculo em Python, sem IA e sem essas notas.
- **Na tela:** o deck aparece ao lado da conversa; no celular, alterne entre **Conversa** e **Deck**.
- **Exportar:** use **Baixar lista**, **Copiar lista** ou **Levar ao Archidekt**, que você cola em *Import cards*.

Composição de referência (~99 cartas): terrenos 35–38, ramp 10–12, draw 10, remoções 10–12, board wipes 3–4, sinergia/tema 25–30.

### Preços

O app procura o preço na LigaMagic. Sem ele, estima pelo dólar do dia (PTAX do Banco Central) e avisa na
tela que é estimativa. Em 23/12/2026 a LigaMagic barrava o app com verificação antirrobô, então na
prática os preços são estimativas.

Numa amostra de 20 cartas do mesmo dia (`evals/ligamagic_sample.csv`), a estimativa errou 21% por carta na
mediana e somou 10% a mais no total. Cartas isoladas podem errar bem mais.

### Como a geração rápida escolhe

- **Nota da carta:** popularidade em Commander (Scryfall/EDHREC) mais sinergia com os temas e tribos lidos do texto do comandante.
- **Bracket:** limita Game Changers, mana rápida, turnos extras e destruição de terrenos, e define a curva de mana. Ela ainda não confere combos de duas cartas nem o ritmo do deck, então um pedido de Bracket 1 sai no ritmo do 2. O **Mudar Bracket** confere os dois.
- **Orçamento:** é só um limite. Se a soma passar, sai a carta que mais economiza por ponto perdido.

### Como o Mudar Bracket decide

- **Bracket de hoje:** o maior entre dois pisos, o das cartas e o do ritmo. O das cartas segue o anúncio da Wizards de 14/12/2026 (Game Changers, mana rápida, turnos extras, trava de terrenos e combos de duas cartas). O do ritmo é o que separa o 1 do 2, que têm os mesmos limites de cartas.
- **Ritmo:** 300 partidas simuladas sem adversário estimam em que turno o deck ameaça vencer. Do turno 10 em diante é Bracket 1; de 7,5 a 10, 2; de 6 a 7,5, 3; de 4,5 a 6, 4; antes disso, 5. O método e as faixas são os que o [CommanderBracket](https://commanderbracket.app) descreve publicamente; a simulação é nossa, calibrada com 60 decks prontos oficiais, e não consulta o site deles.
- **Descer:** sai o que o bracket não aceita, e entra uma carta da mesma função. Se o deck ainda for rápido demais, as cartas que mais aceleram dão lugar a cartas mais lentas do tema, só até chegar ao bracket. No combo, sai a peça que desmonta mais combos; o comandante nunca sai.
- **Subir:** primeiro entra o que faz a lista ser do bracket pedido (por exemplo, quatro Game Changers para o 4), pelo caminho que couber no limite de preço; o resto do dinheiro vai para cartas mais fortes. Se não couber, o app não troca nada e diz quanto custaria. Peças de combo do deck ficam. Cartas que travam terrenos ou pedem um deck em volta (Thassa's Oracle, Underworld Breach) não são sugeridas.
- **Combos:** a lista vai ao [Commander Spellbook](https://commanderspellbook.com) antes e depois das trocas. Sem resposta dele, o app avisa que não conferiu.
- **Limites da estimativa:** ela ignora cor de mana e adversários, e a intenção do deck só a mesa conhece. A resposta avisa quando o ritmo fica perto da divisa.

## Visual e conversas

Em **Ajustes** há três visuais, com os nomes das colunas do Senado Azorius: **Sova** (barra azul),
**Lyev** (azul na tela toda) e **Jelenn** (moldura de decreto). Cada um tem cores claras, escuras ou iguais
às do aparelho e lembra a própria escolha. A sala do juiz de mesa e a tela de entrada seguem o visual escolhido.

As conversas do Juiz e dos Decks ficam salvas no seu computador, em `data/conversations/`, e reabrem pelo
menu ☰ no canto. A lista vai por data, com a atual em destaque; o botão ⋯ renomeia ou apaga, e a busca aparece
quando há mais de 8 conversas.

## Idioma

Em **Ajustes → Idioma / Language**, escolha **Português** ou **English**. O padrão é português.

- **O que muda:** as telas, o menu da bandeja e as respostas do Juiz e dos Decks. O botão **Ouvir** usa a voz do idioma em que a resposta foi escrita, e o ditado espera a fala no idioma escolhido.
- **Conversas salvas:** ficam no idioma em que foram escritas. Só a moldura da tela muda.
- **Convidados e tela de entrada:** cada aparelho escolhe o seu, pelo link **English** / **Português** na entrada ou no alto da sala, sem mudar o do administrador nem o dos outros. Na sala, o juiz responde no idioma de quem perguntou.
- **O que não muda:** os preços continuam em R$, e nomes de cartas e o texto das regras continuam em inglês, como são oficialmente.
- **Medição:** o juiz foi medido só em português. Em inglês ele usa as mesmas instruções, com um pedido para responder em inglês, e ainda não foi medido.

## Voz

Vale no Juiz, nos Decks e na sala do juiz de mesa, também para convidados.

- **Ditar:** toque no microfone do campo de mensagem, fale (até 90 segundos) e confirme. O texto aparece
  no campo para você conferir antes de enviar. Nomes de cartas em inglês
  podem sair errados, menos os muito comuns e os já citados na conversa. A transcrição tem dois caminhos:
  - **No computador do Azorius (padrão):** sem chave, e o áudio não sai dele. O primeiro ditado baixa o
    modelo (460 MB); depois ele é carregado quando o app abre e ocupa cerca de 400 MB de memória.
  - **No [Groq](https://console.groq.com/keys):** com `GROQ_API_KEY` no `.env`. Usa um modelo maior
    (Whisper large-v3), que fez metade dos erros nos nossos testes com voz sintética. O áudio, inclusive o
    dos convidados, vai para o Groq. Sem internet ou no limite gratuito, o ditado volta para o computador.
- **Ouvir:** lê a resposta com a voz do aparelho. No Juiz lê o veredito e, se a explicação estiver
  aberta, ela também. Nos Decks pula as listas de cartas.

O navegador só libera o microfone em endereço seguro: o link do Tailscale ou o próprio computador.

## Acesso externo

Uma vez, no computador onde o app roda:

1. Abra **Ajustes → Acesso externo** e crie um login e uma senha (pelo menos 10 caracteres).
2. Ligue **Link público ligado** e guarde o endereço que aparece. Ele se repete a cada vez que o app abre.

No celular ou em outra rede, abra o endereço e entre com o login: o app inteiro aparece, e o aparelho
fica conectado por 30 dias. O link funciona enquanto o computador estiver ligado com o Azorius aberto,
cai quando o app fecha e volta sozinho quando ele abre de novo.

O que protege a sua chave e as suas conversas:

- **Portão antes do app:** sem senha nem código, o visitante recebe só a tela de entrada. Páginas,
  arquivos e conexões do app são recusados.
- **Senha:** só o resumo criptográfico fica em `data/access.json`. Ela só é criada ou trocada no próprio
  computador, onde o app abre sem senha; esqueceu, é só trocar ali.
- **Tentativas:** 10 erros em 10 minutos bloqueiam o endereço; 100 erros somados seguram logins novos
  por 10 minutos, sem derrubar quem já entrou.
- **Aparelho perdido:** **Desconectar todos os aparelhos**, ou trocar a senha, encerra os acessos.
- **Só pelo Tailscale:** o app não atende a rede local diretamente; em casa, use o mesmo link.

**Requisitos no Tailscale (uma vez):** ele instalado e conectado neste computador, com HTTPS e
[Funnel](https://tailscale.com/docs/features/tailscale-funnel) liberados na conta. Se faltar a
liberação do Funnel, a tela mostra o endereço para liberar. O app usa a porta 8443 (ou 10000, se ela
estiver ocupada) e não mexe no que já estiver publicado em outras portas.

## Juiz de mesa

1. Com o link público ligado, abra **Mesa**, diga seu nome e clique em **Abrir sala**.
2. Mande o link e o código aos convidados. Eles não instalam nada: escolhem **Convidado**,
   digitam o código e um nome.
3. Converse ali mesmo. No fim, clique em **Encerrar sala**.

O convidado vê só o chat da sala, sem Juiz, Decks, Ajustes nem conversas salvas. Ele sai quando a sala
é encerrada ou expira. 10 códigos errados em 10 minutos bloqueiam o endereço, e 100 no total trancam
a entrada. O gasto é limitado: uma resposta por vez, teto de perguntas por sala e 100 por dia somando
todas. A conversa fica salva só no seu computador, no histórico (☰), e a tela avisa os convidados. Para eles, ela some quando a sala fecha.

## Desenvolvimento

### Testes

```bash
pip install -r requirements-dev.txt
pytest
```

Os testes não usam chave de API.

### Medir o juiz

Com a chave no `.env`:

```bash
python scripts/evaluate_judge.py --limite 5   # teste curto
python scripts/evaluate_judge.py              # todas as perguntas
python scripts/evaluate_judge.py --so-busca   # só a busca das regras
```

A medição roda sempre em português. Ela gasta créditos: são duas chamadas de LLM por pergunta, ou uma com `--so-busca`. O script mostra
quantas vezes a regra certa foi encontrada, a resposta estava certa e o juiz citou regra que não recebeu.
Os detalhes ficam em `data/evals/`. Perguntas cuja regra mudou no documento oficial saem da conta e são listadas.

### Arquitetura

O juiz usa RAG (Retrieval-Augmented Generation): busca as regras num índice ChromaDB e as entrega ao
modelo junto com as cartas. Com Claude, os embeddings do índice são locais (MiniLM).

As telas ficam em `ui/`, e a lógica em `services/`, sem nenhuma importação de Streamlit. O tom das
respostas está em `RESPONSE_STYLE`, no `services/llm_engine.py`. O que falta fazer está no [ROADMAP.md](ROADMAP.md).

<details>
<summary>O que faz cada arquivo</summary>

- `app.py` — sobe o servidor: junta o portão, as telas e o link público.
- `azorius.pyw` — abre o app no Windows sem terminal, com ícone na bandeja.
- `services/` — módulos puros, sem nenhuma importação de Streamlit:
  - `config.py` — validação de provedor/chave (UI ou `.env`).
  - `providers.py` — factory de provedores (LLM + embeddings), ponto único de injeção de dependência.
  - `rules_setup.py` — download das Comprehensive Rules e verificação semanal de versão nova.
  - `scryfall_api.py` — consulta de cartas e pool Commander na API do Scryfall.
  - `deck_engine.py` — geração rápida (candidatas, preços, lista final) e tools de preço.
  - `deck_selection.py` — nota das cartas, curva do bracket e troca para caber no orçamento.
  - `deck_themes.py` / `card_roles.py` / `deck_brackets.py` — temas do comandante, função da carta e limites de bracket.
  - `decklist_parse.py` / `deck_upgrade.py` — parse de listas e auditoria de upgrade.
  - `deck_assembly.py` / `deck_composition.py` — deck que se acumula na conversa e composição de referência.
  - `card_preview.py` — nomes de cartas e números de regra que abrem ao toque.
  - `bracket_change.py` / `bracket_swaps.py` — sobem ou baixam o bracket de um deck pronto, com o motivo de cada troca.
  - `deck_speed.py` — turno estimado em que a lista ameaça vencer.
  - `spellbook.py` — combos de duas cartas e cartas restritas, pela API do Commander Spellbook.
  - `archidekt.py` — importa deck público pelo link e exporta no formato do Archidekt.
  - `ligamagic_prices.py` — preços BRL (cache em disco) com degradação elegante.
  - `prices.py` — escolhe entre preço real e estimativa; dólar do dia com cache e reserva.
  - `mana_symbols.py` — `{C}`, `{W/U}`, `{T}` etc. → ícones SVG do Scryfall na UI.
  - `conversations.py` — persistência local de chats (Juiz / Deckbuilder).
  - `generation.py` / `answers.py` — respostas em segundo plano, uma por conversa, e as etapas do Juiz e de cada fluxo dos Decks.
  - `vector_db.py` — índice das regras no ChromaDB: busca por sub-regra e devolve a regra inteira.
  - `judge_eval.py` — medição do juiz com perguntas de resposta conhecida.
  - `llm_engine.py` — prompt do juiz, chat agentic do Deckbuilder e streaming.
  - `research.py` — perguntas fora das regras: lista de cartas da coleção e pesquisa na web, com fontes.
  - `table_room.py` — sala do juiz de mesa: código, nomes, fila de perguntas e limites.
  - `table_history.py` — guarda a conversa da sala no histórico do dono.
  - `table_judge.py` — resposta do juiz para a sala, com as mesmas etapas do Modo Juiz.
  - `dictation.py` — ditado: gravação do microfone em texto, no Groq ou no próprio PC;
    `groq_speech.py` — chamada ao Groq.
  - `owner_login.py` — login e senha do dono, aparelhos conectados e limite de tentativas.
  - `desktop.py` — sobe e encerra o servidor para a bandeja, guarda o registro e impede abrir duas vezes.
  - `startup.py` — liga e desliga a abertura junto com o Windows.
  - `public_link.py` / `funnel.py` — abrem e fecham o link do Tailscale junto com o app.
  - `access.py` — separa quem está no próprio PC de quem chega pelo link.
  - `i18n.py` / `i18n_en.py` — idioma de cada visitante e as traduções para o inglês; os textos nascem em português no código, dentro de `t()`.
- `ui/` — telas, sem lógica de negócio:
  - `gate.py` — portão que roda antes do Streamlit: tela de entrada, senha e código da sala.
  - `visitors.py` — quem está usando cada aba: dono, convidado ou ninguém.
  - `language.py` — idioma da aba aberta e o link para trocar.
  - `app_page.py` — Juiz, Decks e Ajustes; `access_panel.py` — ajustes do acesso externo.
  - `table_panel.py` / `table_room.py` — painel da mesa e o chat comum.
  - `skins.py` / `blocks.py` — cores, fontes, logo e ornamentos dos três visuais e os blocos de tela.
  - `background.py` — esperas curtas (ditado, importação) que sobrevivem à troca de aba.
  - `rules.py` — texto oficial das regras para consulta na tela.
  - `tray.py` — ícone da bandeja do Windows e o menu dele.
  - `voice.py` / `speech.py` — campo de mensagem com microfone e o botão Ouvir.
- `scripts/create_shortcut.py` — cria o atalho do Windows na Área de Trabalho.
- `scripts/setup_rules.py` — download automático do arquivo oficial de Regras Abrangentes (.txt).
- `scripts/evaluate_judge.py` — roda essa medição (perguntas em `evals/judge_questions.json`).
- `data/` — regras baixadas e banco vetorial persistente (gerados localmente).

</details>

## Minha contribuição e estado

Meu histórico registra a [separação da configuração e dos provedores](https://github.com/enzolfernandes/azorius/commit/2c2d69c830689bec80dbc3a85196ac3fe167951f) e o [tratamento do histórico de cartas e consultas](https://github.com/enzolfernandes/azorius/commit/f7b5f69a6665e9bb5e5d37f2921c58a9713a3cba). Os SDKs, modelos, ChromaDB e dados consultados são dependências e serviços externos.

O projeto é um protótipo. A recuperação de contexto ajuda a fundamentar as respostas, mas não garante correção: confira a regra citada e sua versão ao avaliar uma resposta.

Projeto de fã, sem vínculo com a Wizards of the Coast.

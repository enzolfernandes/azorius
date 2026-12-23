# Azorius — Juiz e Deckbuilder de Magic: The Gathering

Desenvolvo este protótipo em Python para consultar regras e cartas de Magic: The Gathering e montar
decks de Commander. Ele tem três modos:

- **Modo Juiz** — RAG (Retrieval-Augmented Generation) sobre as Comprehensive Rules:
  cartas via Scryfall, resposta por LLM (Gemini, OpenAI ou Claude) com contexto recuperado.
- **Modo Deckbuilder** — chat agentic em micro-passos, geração rápida (motor Python) ou
  melhoria de lista colada. Orçamento em **R$**: preço da LigaMagic ou, se ela não
  informar, estimativa pelo dólar do dia (PTAX do Banco Central), sempre identificada como tal.
- **Juiz de mesa** — chat único para a mesa toda, aberto no celular por um código de 4 letras.

O app inteiro também abre fora de casa, por um link público do Tailscale: o dono entra com login e
senha, e o convidado só no juiz de mesa.

## Arquitetura

- `app.py` — sobe o servidor: junta o portão, as telas e o link público.
- `services/` — módulos puros, sem nenhuma importação de Streamlit:
  - `config.py` — validação de provedor/chave (UI ou `.env`).
  - `providers.py` — factory de provedores (LLM + embeddings), ponto único de injeção de dependência.
  - `rules_setup.py` — download das Comprehensive Rules e verificação semanal de versão nova.
  - `scryfall_api.py` — consulta de cartas e pool Commander na API do Scryfall.
  - `deck_engine.py` — geração rápida (candidatas, preços, lista final) e tools de preço.
  - `deck_selection.py` — nota das cartas, curva do bracket e troca para caber no orçamento.
  - `deck_themes.py` / `card_roles.py` / `deck_brackets.py` — temas do comandante, função da carta e limites de bracket.
  - `decklist_parse.py` / `deck_upgrade.py` — parse de listas e auditoria de upgrade.
  - `bracket_change.py` / `bracket_swaps.py` — sobem ou baixam o bracket de um deck pronto, com o motivo de cada troca.
  - `deck_speed.py` — turno estimado em que a lista ameaça vencer.
  - `spellbook.py` — combos de duas cartas e cartas restritas, pela API do Commander Spellbook.
  - `archidekt.py` — importa deck público pelo link e exporta no formato do Archidekt.
  - `ligamagic_prices.py` — preços BRL (cache em disco) com degradação elegante.
  - `prices.py` — escolhe entre preço real e estimativa; dólar do dia com cache e reserva.
  - `mana_symbols.py` — `{C}`, `{W/U}`, `{T}` etc. → ícones SVG do Scryfall na UI.
  - `conversations.py` — persistência local de chats (Juiz / Deckbuilder).
  - `vector_db.py` — índice das regras no ChromaDB: busca por sub-regra e devolve a regra inteira.
  - `judge_eval.py` — medição do juiz com perguntas de resposta conhecida.
  - `llm_engine.py` — prompt do juiz, chat agentic do Deckbuilder e streaming.
  - `research.py` — perguntas fora das regras: lista de cartas da coleção e pesquisa na web, com fontes.
  - `table_room.py` — sala do juiz de mesa: código, nomes, fila de perguntas e limites.
  - `table_judge.py` — resposta do juiz para a sala, com as mesmas etapas do Modo Juiz.
  - `dictation.py` — ditado: gravação do microfone em texto, com o Whisper rodando no próprio PC.
  - `owner_login.py` — login e senha do dono, aparelhos conectados e limite de tentativas.
  - `public_link.py` / `funnel.py` — abrem e fecham o link do Tailscale junto com o app.
  - `access.py` — separa quem está no próprio PC de quem chega pelo link.
- `ui/` — telas, sem lógica de negócio:
  - `gate.py` — portão que roda antes do Streamlit: tela de entrada, senha e código da sala.
  - `visitors.py` — quem está usando cada aba: dono, convidado ou ninguém.
  - `app_page.py` — Juiz, Decks e Ajustes; `access_panel.py` — ajustes do acesso externo.
  - `table_panel.py` / `table_room.py` — painel da mesa e o chat comum.
  - `skins.py` / `blocks.py` — cores, fontes, logo e ornamentos dos três visuais e os blocos de tela.
  - `voice.py` / `speech.py` — campo de mensagem com microfone e o botão Ouvir.
- `scripts/setup_rules.py` — download automático do arquivo oficial de Regras Abrangentes (.txt).
- `scripts/evaluate_judge.py` — roda essa medição (perguntas em `evals/judge_questions.json`).
- `data/` — regras baixadas e banco vetorial persistente (gerados localmente).

## Setup

1. Instale as dependências:

   ```bash
   pip install -r requirements.txt
   ```

2. (Opcional) Preencha o `.env` para uso solo e não redigitar a chave. A chave colada em
   **Ajustes** vale só para a sessão aberta e não é gravada em disco; o app lembra
   apenas o provedor e o visual escolhidos:

   ```
   LLM_PROVIDER=gemini        # ou "openai" ou "claude"
   GOOGLE_API_KEY=...         # se gemini
   OPENAI_API_KEY=...         # se openai
   ANTHROPIC_API_KEY=...      # se claude
   ```

   Com Claude, o chat usa a API Anthropic; os embeddings do RAG são locais (MiniLM via
   Chroma), num índice separado — a primeira ingestão desse provedor pode demorar mais.

3. As Comprehensive Rules são baixadas na primeira execução e conferidas uma vez por semana;
   só as regras alteradas são reindexadas. Para conferir na hora:

   ```bash
   python scripts/setup_rules.py
   ```

4. Rode a aplicação (a primeira execução por provedor ingere as regras no ChromaDB, o que leva alguns minutos):

   ```bash
   streamlit run app.py
   ```

5. Com a chave no `.env`, o app abre direto no Juiz. Sem ela, abre em **Ajustes**: escolha o
   provedor (Gemini, OpenAI ou Claude), cole a chave e clique em **Aplicar**.

## Telas e visual

O menu tem **Juiz**, **Mesa**, **Decks** e **Ajustes**, no computador e no celular. No Juiz, toque no
nome de uma carta para ver a arte e no número de uma regra para ler o texto oficial (em inglês).

Em **Ajustes** há três visuais, com os nomes das colunas do Senado Azorius: **Sova** (barra azul),
**Lyev** (azul na tela toda) e **Jelenn** (moldura de decreto). Cada um tem cores claras, escuras ou iguais às do aparelho e lembra a própria escolha.
A sala do juiz de mesa e a tela de entrada usam o visual escolhido, mas os convidados não têm acesso aos Ajustes.

## Voz

Vale no Juiz, nos Decks e na sala do juiz de mesa, também para convidados.

- **Ditar:** toque no microfone do campo de mensagem, fale (até 90 segundos) e confirme. O texto aparece
  no campo para você conferir antes de enviar. A transcrição roda no computador do Azorius: não gasta
  créditos nem manda áudio a terceiros. O primeiro ditado baixa o modelo (460 MB); com ele carregado, o
  app usa cerca de 1 GB de memória. Nomes de cartas em inglês podem sair errados, menos os muito comuns e os já citados na conversa.
- **Ouvir:** lê a resposta com a voz do aparelho. No Juiz lê o veredito e, se a explicação estiver
  aberta, ela também. Nos Decks pula as listas de cartas.

O navegador só libera o microfone em endereço seguro: o link do Tailscale ou o próprio computador.

## Modo Deckbuilder

1. Abra **Decks** e escolha o fluxo: **Criar do zero**, **Melhorar lista**, **Mudar Bracket** ou **Geração rápida**.
2. **Criar do zero**: briefing → pacotes pelo template (sinergia → ramp → draw → remoções → wipes → lands).
3. **Melhorar lista**: importe um deck público pelo link do Archidekt ou cole a lista (Archidekt, Moxfield, Arena ou `Nx Nome`), audite gaps e peça upgrades. O que vier em `# Cortes` sai do deck.
   Para levar o deck ao Archidekt, abra **Levar ao Archidekt** e cole em *Import cards*.
4. **Mudar Bracket**: parte do deck da conversa, de uma lista colada ou do Archidekt e mostra as trocas para chegar ao bracket pedido. Não usa a IA.
5. **Geração rápida**: comandante, bracket e orçamento → lista escolhida em Python.

### Como o Mudar Bracket decide

- **Bracket de hoje:** o maior entre dois pisos, o das cartas e o do ritmo. O das cartas segue o anúncio da Wizards de 14/12/2026 (Game Changers, mana rápida, turnos extras, trava de terrenos e combos de duas cartas). O do ritmo é o que separa o 1 do 2, que têm os mesmos limites de cartas.
- **Ritmo:** 300 partidas simuladas sem adversário estimam em que turno o deck ameaça vencer. Do turno 10 em diante é Bracket 1; de 7,5 a 10, 2; de 6 a 7,5, 3; de 4,5 a 6, 4; antes disso, 5. O método e as faixas são os que o [CommanderBracket](https://commanderbracket.app) descreve publicamente; a simulação é nossa, calibrada com 60 decks prontos oficiais, e não consulta o site deles.
- **Descer:** sai o que o bracket não aceita, e entra uma carta da mesma função. Se o deck ainda for rápido demais, as cartas que mais aceleram dão lugar a cartas mais lentas do tema, só até chegar ao bracket. No combo, sai a peça que desmonta mais combos; o comandante nunca sai.
- **Subir:** primeiro entra o que faz a lista ser do bracket pedido (por exemplo, quatro Game Changers para o 4), pelo caminho que couber no limite de preço; o resto do dinheiro vai para cartas mais fortes. Se não couber, o app não troca nada e diz quanto custaria. Peças de combo do deck ficam. Cartas que travam terrenos ou pedem um deck em volta (Thassa's Oracle, Underworld Breach) não são sugeridas.
- **Combos:** a lista vai ao [Commander Spellbook](https://commanderspellbook.com) antes e depois das trocas. Sem resposta dele, o app avisa que não conferiu.
- **Limites da estimativa:** ela ignora cor de mana e adversários, e a intenção do deck só a mesa conhece. A resposta avisa quando o ritmo fica perto da divisa.

### Como a geração rápida escolhe

- **Nota da carta:** popularidade em Commander (Scryfall/EDHREC) mais sinergia com os temas e tribos lidos do texto do comandante.
- **Bracket:** limita Game Changers, mana rápida, turnos extras e destruição de terrenos, e define a curva de mana. A geração rápida não detecta combos de duas cartas; o **Mudar Bracket** detecta.
- **Orçamento:** é só um limite. Se a soma passar, sai a carta que mais economiza por ponto perdido. Sem limite, não interfere.

Template de composição (~99 cartas): terrenos 35–38, ramp 10–12, draw 10, remoções 10–12, board wipes 3–4, sinergia/tema 25–30.

O deck em montagem aparece ao lado da conversa; no celular, alterne entre **Conversa** e **Deck**.
Conversas ficam em `data/conversations/`. **Reenviar última mensagem** repete o último pedido.

Preços estimados e cartas sem preço são sinalizados na tela.
Em 23/12/2026 a LigaMagic barrava o app com verificação antirrobô, na nuvem e em casa, então na prática os preços são estimativas.
Numa amostra de 20 cartas colhida em 23/12/2026 (`evals/ligamagic_sample.csv`, menor preço da edição mostrada pela LigaMagic) a estimativa
errou 21% por carta na mediana e somou 10% a mais no total. Cartas isoladas podem errar bem mais.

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
todas. O chat não é gravado: fechou a sala, a conversa some.

## Uso

Digite sua dúvida no chat citando as cartas pelo nome, naturalmente:

> Se eu controlo Doubling Season e uso a habilidade -2 da Vraska, Golgari Queen, quantas lealdades ela perde?

O sistema identifica as cartas via LLM (aceita apelidos e nomes em português, traduzindo para o
nome oficial em inglês). Se quiser forçar um nome exato, use [[colchetes duplos]] — eles têm
prioridade e pulam a etapa de identificação.

As cartas citadas aparecem junto da resposta, que abre com o veredito. A explicação, fechada no início,
destrincha a pergunta em texto corrido e cita as regras oficiais usadas.

As notas oficiais de cada carta ("Notes and Rules Information") entram na resposta do juiz e na conversa
dos Decks. A **Geração rápida** escolhe por sinergia e popularidade, sem IA, e não lê essas notas.

O tom das respostas, igual no Juiz, na sala e nos Decks, está em `RESPONSE_STYLE`, no
`services/llm_engine.py`.

Perguntas sobre coleções, lançamentos e metagame ("qual a melhor carta do Secret Lair de Duna?") usam a
lista de cartas do Scryfall e pesquisa na web, com as fontes no fim da explicação. São até 3 buscas por
resposta, cobradas à parte pelo provedor, também nas perguntas da mesa. Dúvidas de regra nunca passam
pela web. Com o Gemini não há pesquisa na web, só a lista de cartas.

## Medir o juiz

Com a chave no `.env`:

```bash
python scripts/evaluate_judge.py --limite 5   # teste curto
python scripts/evaluate_judge.py              # todas as perguntas
```

O script mostra quantas vezes a regra certa foi encontrada, a resposta estava certa e o juiz citou
regra que não recebeu. São duas chamadas de LLM por pergunta; os detalhes ficam em `data/evals/`.
Perguntas cuja regra mudou no documento oficial saem da conta e são listadas.

## Minha contribuição e estado

Meu histórico registra a [separação da configuração e dos provedores](https://github.com/enzolfernandes/azorius/commit/2c2d69c830689bec80dbc3a85196ac3fe167951f) e o [tratamento do histórico de cartas e consultas](https://github.com/enzolfernandes/azorius/commit/f7b5f69a6665e9bb5e5d37f2921c58a9713a3cba). Os SDKs, modelos, ChromaDB e dados consultados são dependências e serviços externos.

O projeto é um protótipo. A recuperação de contexto ajuda a fundamentar as respostas, mas não garante correção: confira a regra citada e sua versão ao avaliar uma resposta.

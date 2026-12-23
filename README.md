# Azorius — Juiz e Deckbuilder de Magic: The Gathering

Desenvolvo este protótipo em Python para consultar regras e cartas de Magic: The Gathering e montar
decks de Commander. Ele tem três modos:

- **Modo Juiz** — RAG (Retrieval-Augmented Generation) sobre as Comprehensive Rules:
  cartas via Scryfall, resposta por LLM (Gemini, OpenAI ou Claude) com contexto recuperado.
- **Modo Deckbuilder** — chat agentic em micro-passos, geração rápida (motor Python) ou
  melhoria de lista colada. Orçamento em **R$**: preço da LigaMagic ou, se ela não
  informar, estimativa pelo dólar do dia (PTAX do Banco Central), sempre identificada como tal.
- **Juiz de mesa** — chat único para a mesa toda, aberto no celular por um link público do
  Tailscale e um código de 4 letras.

## Arquitetura

- `app.py` — interface Streamlit (exclusivamente UI; nenhuma lógica de negócio).
- `services/` — módulos puros, sem nenhuma importação de Streamlit:
  - `config.py` — validação de provedor/chave (UI ou `.env`).
  - `providers.py` — factory de provedores (LLM + embeddings), ponto único de injeção de dependência.
  - `rules_setup.py` — download das Comprehensive Rules e verificação semanal de versão nova.
  - `scryfall_api.py` — consulta de cartas e pool Commander na API do Scryfall.
  - `deck_engine.py` — geração rápida (candidatas, preços, lista final) e tools de preço.
  - `deck_selection.py` — nota das cartas, curva do bracket e troca para caber no orçamento.
  - `deck_themes.py` / `card_roles.py` / `deck_brackets.py` — temas do comandante, função da carta e limites de bracket.
  - `decklist_parse.py` / `deck_upgrade.py` — parse de listas e auditoria de upgrade.
  - `archidekt.py` — importa deck público pelo link e exporta no formato do Archidekt.
  - `ligamagic_prices.py` — preços BRL (cache em disco) com degradação elegante.
  - `prices.py` — escolhe entre preço real e estimativa; dólar do dia com cache e reserva.
  - `mana_symbols.py` — `{C}`, `{W/U}`, `{T}` etc. → ícones SVG do Scryfall na UI.
  - `conversations.py` — persistência local de chats (Juiz / Deckbuilder).
  - `vector_db.py` — índice das regras no ChromaDB: busca por sub-regra e devolve a regra inteira.
  - `judge_eval.py` — medição do juiz com perguntas de resposta conhecida.
  - `llm_engine.py` — prompt do juiz, chat agentic do Deckbuilder e streaming.
  - `table_room.py` — sala do juiz de mesa: código, nomes, fila de perguntas e limites.
  - `table_judge.py` — resposta do juiz para a sala, com as mesmas etapas do Modo Juiz.
  - `table_host.py` / `funnel.py` — abrem e fecham o processo da sala e o link do Tailscale.
  - `access.py` — separa o dono da sala de quem chega pelo link.
- `ui/` — telas do juiz de mesa: painel do dono (`table_panel.py`), processo da sala
  (`table_server.py`) e chat (`table_room.py`). Também a aparência de tudo: cores, fontes e
  ornamentos dos três visuais (`skins.py`) e os blocos de tela (`blocks.py`).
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

Em **Ajustes** há três visuais no tema da guilda Azorius: **Faixa azul**, **Fundo azul** e **Moldura
de decreto**. Cada um tem cores claras, escuras ou iguais às do aparelho e lembra a própria escolha.
A sala do juiz de mesa usa o visual escolhido, mas os convidados não têm acesso aos Ajustes.

## Modo Deckbuilder

1. Abra **Decks** e escolha o fluxo: **Criar do zero**, **Melhorar lista** ou **Geração rápida**.
2. **Criar do zero**: briefing → pacotes pelo template (sinergia → ramp → draw → remoções → wipes → lands).
3. **Melhorar lista**: importe um deck público pelo link do Archidekt ou cole a lista (Archidekt, Moxfield, Arena ou `Nx Nome`), audite gaps e peça upgrades. O que vier em `# Cortes` sai do deck.
   Para levar o deck ao Archidekt, abra **Levar ao Archidekt** e cole em *Import cards*.
4. **Geração rápida**: comandante, bracket e orçamento → lista escolhida em Python.

### Como a geração rápida escolhe

- **Nota da carta:** popularidade em Commander (Scryfall/EDHREC) mais sinergia com os temas e tribos lidos do texto do comandante.
- **Bracket:** limita Game Changers, mana rápida, turnos extras e destruição de terrenos, e define a curva de mana. Combos de duas cartas não são detectados.
- **Orçamento:** é só um limite. Se a soma passar, sai a carta que mais economiza por ponto perdido. Sem limite, não interfere.

Template de composição (~99 cartas): terrenos 35–38, ramp 10–12, draw 10, remoções 10–12, board wipes 3–4, sinergia/tema 25–30.

O deck em montagem aparece ao lado da conversa; no celular, alterne entre **Conversa** e **Deck**.
Conversas ficam em `data/conversations/`. **Reenviar última mensagem** repete o último pedido.

Preços estimados e cartas sem preço são sinalizados na tela.
Em 23/12/2026 a LigaMagic barrava o app com verificação antirrobô, na nuvem e em casa, então na prática os preços são estimativas.
Numa amostra de 20 cartas colhida em 23/12/2026 (`evals/ligamagic_sample.csv`, menor preço da edição mostrada pela LigaMagic) a estimativa
errou 21% por carta na mediana e somou 10% a mais no total. Cartas isoladas podem errar bem mais.

## Juiz de mesa

No computador onde o app roda:

1. Abra **Mesa**, diga seu nome e clique em **Abrir sala e link público**.
2. Mande o link e o código aos convidados. Eles não instalam nada: digitam o código e um nome.
3. Clique em **Abrir o chat** para entrar também. No fim, **Encerrar sala** tira o link do ar.

O que protege a sua chave e as suas conversas:

- **Processo separado:** o link alcança só a página da sala, em outra porta. O app principal
  (Ajustes, Decks, conversas salvas) não está nesse endereço.
- **Link só durante o jogo:** ele cai quando a sala é encerrada, expira ou o app fecha.
- **Código:** 10 erros em 10 minutos bloqueiam o endereço; 100 erros no total trancam a entrada.
- **Gasto:** uma resposta por vez, limite de perguntas por sala e 100 por dia somando todas.

O chat não é gravado: fechou a sala, a conversa some.

**Requisitos no Tailscale (uma vez):** ele instalado e conectado neste computador, com HTTPS e
[Funnel](https://tailscale.com/docs/features/tailscale-funnel) liberados na conta. Se faltar a
liberação do Funnel, a tela mostra o endereço para liberar. A sala usa a porta 8443 (ou 10000) e
não mexe no que já estiver publicado em outras portas.

## Compartilhar o app inteiro

Para uma mesa de jogo, use o **Juiz de mesa**, acima. Os caminhos abaixo abrem o app todo.

Cada visitante usa a **própria** chave em Ajustes. Se houver chave no `.env` do host,
qualquer visitante consegue usá-la, então deixe o `.env` sem chave ao compartilhar. As conversas
salvas ainda são comuns a todos os visitantes.

### Na mesma rede (LAN)

No computador host:

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

Descubra o IP local do host (ex.: `ipconfig` no Windows) e acesse no outro dispositivo:

```
http://192.168.x.x:8501
```

### Fora da rede (tunnel)

Exponha a porta 8501 com um tunnel, por exemplo:

- [ngrok](https://ngrok.com/): `ngrok http 8501`
- [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/): `cloudflared tunnel --url http://localhost:8501`

Envie a URL gerada. O host precisa ter rodado `scripts/setup_rules.py` antes; a primeira abertura por provedor (Gemini vs OpenAI) pode demorar pela ingestão do Chroma.

### Streamlit Community Cloud

Hospedagem gratuita da Streamlit a partir do GitHub. Boa para URL pública; o disco é limitado/efêmero, então a **primeira ingestão do Chroma** pode ser lenta ou precisar ser refeita após restart.

#### Pré-requisitos

1. Conta em [share.streamlit.io](https://share.streamlit.io) e GitHub conectado.
2. Repositório do Azorius no GitHub (público ou privado com permissão ao Streamlit).
3. Push do código atualizado: na primeira execução o app **baixa sozinho** as
   Comprehensive Rules se `data/MagicCompRules.txt` não estiver no repo.
   Não versione a pasta `data/chroma/`.

#### Criar o app

1. Em [share.streamlit.io](https://share.streamlit.io) → **New app**.
2. Selecione o repositório, a branch `master` e o arquivo principal: `app.py`.
3. **Deploy**.

#### Secrets (opcional)

Se quiser pré-preencher provedor/chave via ambiente (usado se ninguém digitar outra), em **App settings → Secrets**:

```toml
LLM_PROVIDER = "gemini"
GOOGLE_API_KEY = "sua-chave"
# OPENAI_API_KEY = "..."
# ANTHROPIC_API_KEY = "..."
```

Recomendado para demo: cada visitante colar a **própria** chave em Ajustes (não exponha a sua nos Secrets se o app for público).

#### Depois do deploy

1. Abra a URL `https://….streamlit.app`.
2. Em **Ajustes**, escolha o provedor, cole a chave e clique em **Aplicar**.
3. A **primeira** visita por provedor baixa/ingere o índice Chroma — pode levar vários minutos; não feche a aba.
4. Push na branch redesploya o app.

#### Limitações

- App “dorme” após ociosidade; a próxima visita demora a acordar.
- Disco não é storage permanente confiável: o Chroma pode ser reconstruído.
- Claude usa embeddings locais (MiniLM): ingestão ainda mais pesada no plano free.
- Se a build falhar, veja **Manage app → Logs**.

Para testes rápidos com amigos mantendo o índice estável na sua máquina, preferir tunnel/LAN (seções acima).

## Uso

Digite sua dúvida no chat citando as cartas pelo nome, naturalmente:

> Se eu controlo Doubling Season e uso a habilidade -2 da Vraska, Golgari Queen, quantas lealdades ela perde?

O sistema identifica as cartas via LLM (aceita apelidos e nomes em português, traduzindo para o
nome oficial em inglês). Se quiser forçar um nome exato, use [[colchetes duplos]] — eles têm
prioridade e pulam a etapa de identificação.

As cartas citadas aparecem junto da resposta, que abre com o veredito, e a resposta do juiz cita os números
das regras oficiais usadas.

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

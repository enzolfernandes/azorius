# Azorius — Juiz e Deckbuilder de Magic: The Gathering

Desenvolvo este protótipo em Python para consultar regras e cartas de Magic: The Gathering e montar
decks de Commander. Ele tem dois modos:

- **Modo Juiz** — RAG (Retrieval-Augmented Generation) sobre as Comprehensive Rules:
  cartas via Scryfall, resposta por LLM (Gemini, OpenAI ou Claude) com contexto recuperado.
- **Modo Deckbuilder** — chat agentic em micro-passos, geração rápida (motor Python) ou
  melhoria de lista colada. Orçamento em **R$ via LigaMagic** (mercado Brasil; sem USD).

## Arquitetura

- `app.py` — interface Streamlit (exclusivamente UI; nenhuma lógica de negócio).
- `services/` — módulos puros, sem nenhuma importação de Streamlit:
  - `config.py` — validação de provedor/chave (UI ou `.env`).
  - `providers.py` — factory de provedores (LLM + embeddings), ponto único de injeção de dependência.
  - `rules_setup.py` — download automático das Comprehensive Rules quando o arquivo falta.
  - `scryfall_api.py` — consulta de cartas e pool Commander na API do Scryfall.
  - `deck_engine.py` — motor autopilot, tools de preço/budget e export de lista.
  - `decklist_parse.py` / `deck_upgrade.py` — parse de listas e auditoria de upgrade.
  - `ligamagic_prices.py` — preços BRL (cache em disco) com degradação elegante.
  - `mana_symbols.py` — `{C}`, `{W/U}`, `{T}` etc. → ícones SVG do Scryfall na UI.
  - `conversations.py` — persistência local de chats (Juiz / Deckbuilder).
  - `vector_db.py` — chunking das regras e persistência/consulta no ChromaDB.
  - `llm_engine.py` — prompt do juiz, chat agentic do Deckbuilder e streaming.
- `scripts/setup_rules.py` — download automático do arquivo oficial de Regras Abrangentes (.txt).
- `data/` — regras baixadas e banco vetorial persistente (gerados localmente).

## Setup

1. Instale as dependências:

   ```bash
   pip install -r requirements.txt
   ```

2. (Opcional) Preencha o `.env` para uso solo e não redigitar a chave. A chave colada em
   **Configurações** vale só para a sessão aberta e não é gravada em disco; o app lembra
   apenas o provedor escolhido:

   ```
   LLM_PROVIDER=gemini        # ou "openai" ou "claude"
   GOOGLE_API_KEY=...         # se gemini
   OPENAI_API_KEY=...         # se openai
   ANTHROPIC_API_KEY=...      # se claude
   ```

   Com Claude, o chat usa a API Anthropic; os embeddings do RAG são locais (MiniLM via
   Chroma), num índice separado — a primeira ingestão desse provedor pode demorar mais.

3. As Comprehensive Rules são baixadas automaticamente na primeira execução se
   `data/MagicCompRules.txt` não existir. Para baixar manualmente:

   ```bash
   python scripts/setup_rules.py
   ```

4. Rode a aplicação (a primeira execução por provedor ingere as regras no ChromaDB, o que leva alguns minutos):

   ```bash
   streamlit run app.py
   ```

5. Na tela inicial, escolha o provedor (Gemini, OpenAI ou Claude), cole a chave (ou deixe vazio para usar a do `.env`) e clique em **Aplicar**.
   Só então o Juiz ou o Deckbuilder sobem. Depois, alterne os modos na sidebar; **⚙️ Configurações** reabre o popup.

## Modo Deckbuilder

1. Selecione **Modo Deckbuilder** — escolha o fluxo: **Criar do zero**, **Melhorar lista** ou **Geração rápida**.
2. **Criar do zero**: briefing → pacotes pelo template (sinergia → ramp → draw → remoções → wipes → lands).
3. **Melhorar lista**: cole `Nx Nome`, audite gaps e peça upgrades no chat.
4. **Geração rápida**: formulário (comandante + bracket + budget) → lista do motor Python.

Template de composição (~99 cartas): terrenos 35–38, ramp 10–12, draw 10, remoções 10–12, board wipes 3–4, sinergia/tema 25–30.

Listas com `# Categoria` aparecem em expanders; no Juiz, passe o mouse no nome da carta para o preview.
No Deckbuilder, a sidebar **Lista do deck** acumula os pacotes sugeridos (com download).
Conversas ficam em `data/conversations/`. Botão **↻ Repetir / próxima** reenvia a última mensagem.

Com budget, preços vêm só do LigaMagic (R$). Cartas sem preço BRL são sinalizadas; o app não usa Scryfall USD no orçamento.

## Compartilhar com pessoas próximas

Cada visitante usa a **própria** chave em Configurações. Se houver chave no `.env` do host,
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

Se quiser pré-preencher provedor/chave via ambiente (fallback da sidebar), em **App settings → Secrets**:

```toml
LLM_PROVIDER = "gemini"
GOOGLE_API_KEY = "sua-chave"
# OPENAI_API_KEY = "..."
# ANTHROPIC_API_KEY = "..."
```

Recomendado para demo: deixar a sidebar e cada visitante colar a **própria** chave (não exponha a sua nos Secrets se o app for público).

#### Depois do deploy

1. Abra a URL `https://….streamlit.app`.
2. Em **Configurações** (popup na sidebar), escolha o provedor, cole a chave e clique em **Aplicar**.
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

As imagens das cartas citadas aparecem na barra lateral e a resposta do juiz cita os números
das regras oficiais usadas.

## Minha contribuição e estado

Meu histórico registra a [separação da configuração e dos provedores](https://github.com/enzolfernandes/azorius/commit/2c2d69c830689bec80dbc3a85196ac3fe167951f) e o [tratamento do histórico de cartas e consultas](https://github.com/enzolfernandes/azorius/commit/f7b5f69a6665e9bb5e5d37f2921c58a9713a3cba). Os SDKs, modelos, ChromaDB e dados consultados são dependências e serviços externos.

O projeto é um protótipo. A recuperação de contexto ajuda a fundamentar as respostas, mas não garante correção: confira a regra citada e sua versão ao avaliar uma resposta.

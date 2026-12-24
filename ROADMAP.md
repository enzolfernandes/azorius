# Roadmap — Azorius

Backlog e status. Itens `[x]` já estão no código.

## Deckbuilder

- [x] **Lista em blocos na montagem** — `# Header` + `Nx Nome` → `st.expander` (`services/decklist_parse.py`).
- [x] **Geração de deck rápida** — autopilot via `build_autopilot_deck` + frase opcional do LLM.
- [x] **Modo de melhoria de deck** — colar lista → gaps (`deck_upgrade.py`) → prompt dedicado.
- [x] **Preços via LigaMagic** — `ligamagic_prices.py` (BRL) em todos os modos do Deckbuilder; estimativa pelo dólar do dia quando falta preço, identificada na tela.
- [x] **Template de composição** — faixas em `deck_composition.py` (lands 35–38, ramp 10–12, draw 10, removal 10–12, wipes 3–4, sinergia 25–30); prompts, gaps e autopilot.
- [x] **Escolha por comandante, bracket e orçamento** — `deck_selection.py`.
- [x] **Archidekt** — importar deck público pelo link e exportar para o *Import cards* (`archidekt.py`).
- [x] **Mudar Bracket** — sobe ou baixa o bracket de um deck pronto, com o motivo de cada troca (`bracket_change.py`).
- [x] **Combos de duas cartas** — detectados pelo Commander Spellbook no Mudar Bracket.
- [x] **Ritmo do deck** — turno estimado, que separa o Bracket 1 do 2 (`deck_speed.py`).
- [ ] **Ritmo na geração rápida** — hoje um deck pedido no Bracket 1 sai no ritmo do 2.
- [ ] **Combos na geração rápida** — usar a mesma conferência nos brackets 1 a 3.

## Juiz

- [x] **Regras sempre atuais** — verificação semanal e reindexação só do que mudou.
- [x] **Medição** — `scripts/evaluate_judge.py`.
- [x] **Juiz de mesa** — sala com chat único, código de 4 letras e link pelo Tailscale Funnel.
- [x] **Voz no chat** — ditado transcrito no Groq ou no próprio PC e botão Ouvir nas respostas.
- [x] **Acesso externo** — app inteiro pelo mesmo link, com login e senha; convidado só na sala.
- [ ] **Medir o juiz em inglês** — a medição cobre só as respostas em português.

## UX / interface

- [x] **Histórico de conversas** — JSON em `data/conversations/`; gaveta ☰ com busca, renomear e apagar (Juiz e Decks separados).
- [x] **Geração em segundo plano** — Juiz, Mesa e Decks respondem fora da tela (`services/generation.py`); trocar de aba não interrompe, e o ☰ aparece em todas as abas.
- [x] **Bandeja do Windows** — abre sem terminal, com registro de erros, aviso se parar, reinício do servidor e início junto com o Windows (`azorius.pyw`).
- [x] **Reenviar última mensagem** — botão que repete a última mensagem do usuário.
- [x] **Três visuais da guilda Azorius** — Sova, Lyev e Jelenn, cada um claro, escuro ou igual ao aparelho; valem também na sala.
- [x] **Celular** — menu sempre visível, resposta começa no veredito, deck e conversa alternados.
- [x] **Cartas e regras ao toque** — arte ampliada e texto oficial da regra citada, sem JavaScript.
- [x] **Português e inglês** — telas, bandeja e respostas da IA no idioma escolhido nos Ajustes; cada convidado escolhe o seu (`services/i18n.py`, traduções em `services/i18n_en.py`).

## Notas

- Manter isolamento: telas em `ui/`, lógica em `services/`.
- Texto novo de tela vai em português dentro de `t()`, com a tradução em `services/i18n_en.py`; `tests/unit/test_i18n.py` acusa o que faltar.
- Juiz (RAG) e Deckbuilder permanecem desacoplados; refinamentos de UX não devem alterar o pipeline de regras.

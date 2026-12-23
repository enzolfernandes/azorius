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
- [ ] **Combos de duas cartas** — detectar para validar os brackets 1 a 3.

## Juiz

- [x] **Regras sempre atuais** — verificação semanal e reindexação só do que mudou.
- [x] **Medição** — `scripts/evaluate_judge.py`.
- [x] **Juiz de mesa** — sala com chat único, código de 4 letras e link pelo Tailscale Funnel.

## UX / interface

- [x] **Histórico de conversas** — JSON em `data/conversations/`; nova / retomar / apagar na sidebar (Juiz e Deckbuilder separados).
- [x] **Repetir / próxima** — botão que reenvia a última mensagem do usuário.
- [x] **Configurações em dialog** — botão na sidebar abre `st.dialog` (provedor + chave); radio de modo só Juiz | Deckbuilder.
- [x] **Preview estilo LigaMagic** — nomes marcados nas listas/`[[menções]]`; imagem flutuante no hover dentro do chat (`st.html` + Scryfall cacheado).

## Notas

- Manter isolamento: UI em `app.py`, lógica em `services/`.
- Juiz (RAG) e Deckbuilder permanecem desacoplados; refinamentos de UX não devem alterar o pipeline de regras.

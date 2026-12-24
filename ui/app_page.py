"""Telas do Azorius em Streamlit, abertas por `app.py`.

Este arquivo é EXCLUSIVAMENTE camada de apresentação: toda a lógica de negócio
vive em /services. Aqui apenas orquestramos as chamadas (injetando o provedor
de IA nos services que precisam dele) e traduzimos erros em mensagens de UI.
"""

from __future__ import annotations

import itertools
import json
import re
from collections.abc import Callable
from datetime import datetime
from functools import partial
from pathlib import Path

import streamlit as st

from services import answers, generation, i18n
from services.archidekt import ArchidektError, fetch_archidekt_deck, format_archidekt_export
from services.config import (
    CHROMA_DIR,
    VALID_PROVIDERS,
    ConfigError,
    api_key_from_env,
    load_appearance,
    load_ui_defaults,
    save_appearance,
    save_language,
    save_ui_settings,
    settings_from_values,
)
from services.conversations import (
    MODE_DECKBUILDER as CONV_DECK,
    MODE_JUDGE as CONV_JUDGE,
    MODE_TABLE as CONV_TABLE,
    Conversation,
    load_conversation,
    new_id,
    unanswered,
)
from services.i18n import every, mark, t
from services.bracket_change import SWAP_LINE
from services.card_preview import linkify_known_cards, popover_ids
from services.deck_assembly import (
    format_export,
    group_by_section,
    rebuild_from_messages,
    starts_quick_deck,
    total_cards,
)
from services.decklist_parse import is_cut_section, parse_decklist_text
from services.ligamagic_prices import fetch_ligamagic_brl
from services.prices import resolve_brl_price
from services.mana_symbols import MANA_SYMBOL_CSS
from services.llm_engine import DECKBUILDER_BOOTSTRAP_MESSAGE
from services.providers import ProviderError, get_provider
from services.scryfall_api import fetch_card_image_url, fetch_card_market_info, prefetch_cards
from services.table_history import conversation_of
from services.table_judge import CARD_MENTION
from services.vector_db import VectorDBError, initialize_db
from ui import (
    access_panel,
    background,
    blocks,
    conversation_list,
    language,
    skins,
    speech,
    table_panel,
    table_room,
    visitors,
    voice,
)
from ui.rules import official_rules

# Estes nomes ficam guardados na sessão; o que aparece na tela passa por `t()`.
MODE_JUDGE = "Modo Juiz"
MODE_DECKBUILDER = "Modo Deckbuilder"
MODE_TABLE = "Juiz de mesa"
MODE_SETTINGS = "Configurações"
# Telas do menu, na ordem em que aparecem.
NAV_LABELS = {
    MODE_JUDGE: mark("Juiz"),
    MODE_TABLE: mark("Mesa"),
    MODE_DECKBUILDER: mark("Decks"),
    MODE_SETTINGS: mark("Ajustes"),
}
FLOW_CREATE, FLOW_UPGRADE = mark("Criar do zero"), mark("Melhorar lista")
FLOW_BRACKET, FLOW_QUICK = mark("Mudar Bracket"), mark("Geração rápida")
PANE_CHAT, PANE_DECK = mark("Conversa"), "Deck"
PROVIDER_LABELS = {"gemini": "Google Gemini", "openai": "OpenAI", "claude": "Claude (Anthropic)"}
_BASIC_PRICE_ZERO = frozenset(
    {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}
)

# Campos dos Decks: o que foi preenchido volta igual depois de uma visita a outra aba.
# Fora de `st.form`, que só entregaria os valores ao enviar; mudar um campo não redesenha a tela.
_KEEP = {"persist_state": "session", "on_change": "ignore"}

st.set_page_config(page_title="Azorius", page_icon=Path(__file__).with_name("icon.png"), layout="wide")


@st.cache_resource(show_spinner=False)
def _load_collection(provider_name: str, _api_key: str):
    settings = settings_from_values(provider_name, _api_key)
    embed_provider = get_provider(settings)
    persist_dir = CHROMA_DIR / provider_name
    return initialize_db(embed_fn=embed_provider.embed, persist_dir=persist_dir)


def get_collection(provider_name: str, api_key: str):
    # O aviso do `cache_resource` é fixado na importação; este sai no idioma de quem espera.
    with st.spinner(
        t("Preparando as regras. A primeira vez leva alguns minutos..."), show_time=False
    ):
        return _load_collection(provider_name, api_key)


def _ensure_session_defaults() -> None:
    state = st.session_state
    if "llm_provider" not in state or "api_key" not in state:
        state.llm_provider, state.api_key = load_ui_defaults()
    if "app_ready" not in state:
        # Com chave no .env o app abre direto; sem ela, começa em Ajustes.
        state.app_ready = _session_settings_valid()
    if "app_mode" not in state:
        state.app_mode = MODE_JUDGE if state.app_ready else MODE_SETTINGS
    if "skin" not in state:
        skin, modes = load_appearance()
        state.skin = skins.resolve(skin, modes)[0]
        state.skin_modes = {key: skins.resolve(key, modes)[1] for key in skins.SKINS}
    for key, value in {
        "judge_messages": [],
        "deckbuilder_messages": [],
        "card_history": [],
        "assembled_deck": [],
        "judge_conversation_id": None,
        "deck_conversation_id": None,
        "table_conversation_id": None,
        "deck_submode": FLOW_CREATE,
        "deck_pane": PANE_CHAT,
    }.items():
        state.setdefault(key, value)
    # Valor de um widget só pode mudar antes de ele ser desenhado.
    for key in ("app_mode", "deck_pane"):
        if f"_next_{key}" in state:
            state[key] = state.pop(f"_next_{key}")


def _bootstrap_deckbuilder_chat() -> None:
    st.session_state.deckbuilder_messages = [
        {"role": "assistant", "content": t(DECKBUILDER_BOOTSTRAP_MESSAGE)}
    ]
    st.session_state.assembled_deck = []


def _greet_in_current_language() -> None:
    """Conversa dos Decks ainda sem pergunta: a saudação acompanha o idioma da tela."""
    messages = st.session_state.deckbuilder_messages
    greeting = t(DECKBUILDER_BOOTSTRAP_MESSAGE)
    if (
        len(messages) == 1
        and messages[0]["content"] in every(DECKBUILDER_BOOTSTRAP_MESSAGE)
        and messages[0]["content"] != greeting
    ):
        messages[0] = {**messages[0], "content": greeting}


def _session_settings_valid() -> bool:
    try:
        settings_from_values(
            st.session_state.llm_provider, st.session_state.api_key
        )
        return True
    except ConfigError:
        return False


def _apply_settings(provider: str, api_key: str) -> None:
    """Guarda a chave na sessão e libera Juiz e Decks."""
    st.session_state.llm_provider = provider
    st.session_state.api_key = api_key.strip()
    save_ui_settings(provider)
    st.session_state.app_ready = True


@st.cache_data(ttl=60 * 60 * 12, show_spinner=False)
def cached_card_image_url(name: str) -> str | None:
    """URL de imagem Scryfall com cache de sessão/disco do Streamlit."""
    return fetch_card_image_url(name)


@st.cache_data(ttl=60 * 60 * 12, show_spinner=False)
def cached_card_market(name: str) -> dict:
    """Preço em R$ e origem (LigaMagic; estimado só se faltar), tipo e custo da carta."""
    info = fetch_card_market_info(name) or {}
    if name in _BASIC_PRICE_ZERO:
        brl, source = 0.0, None
    else:
        brl, source = resolve_brl_price(
            ligamagic_brl=fetch_ligamagic_brl(name), usd=info.get("usd")
        )
    return {
        "brl": brl,
        "estimated": source == "estimated",
        "type_line": info.get("type_line") or "",
        "cmc": info.get("cmc"),
    }


def _priced_deck_rows(cards: list[tuple[int, str]] | list[dict]) -> tuple[list[dict], float, int]:
    """Monta linhas {qty, name, image_url, line_brl, ...} + total + sem preço."""
    pairs = [
        (int(c.get("qty") or 1), (c.get("name") or "").strip())
        if isinstance(c, dict)
        else (int(c[0]), str(c[1]).strip())
        for c in cards
    ]
    pairs = [(qty, name) for qty, name in pairs if name and qty > 0]
    prefetch_cards([name for _, name in pairs])
    rows = []
    for qty, name in pairs:
        market = cached_card_market(name)
        line = None if market["brl"] is None else float(market["brl"]) * qty
        rows.append(
            {
                **market,
                "qty": qty,
                "name": name,
                "image_url": cached_card_image_url(name),
                "line_brl": line,
            }
        )
    total = round(sum(r["line_brl"] or 0 for r in rows), 2)
    return rows, total, sum(r["line_brl"] is None for r in rows)


def _go_to(mode: str) -> None:
    st.session_state._next_app_mode = mode
    st.rerun()


def _render_ai_form() -> None:
    """Provedor de IA e chave."""
    provider_options = list(VALID_PROVIDERS)
    if "ui_llm_provider" not in st.session_state:
        st.session_state.ui_llm_provider = st.session_state.llm_provider
    provider = st.selectbox(
        t("Quem responde"),
        options=provider_options,
        format_func=PROVIDER_LABELS.get,
        key="ui_llm_provider",
    )
    # Chave em uso (desta sessão ou do .env) nunca volta para o campo: o valor
    # iria para o navegador de quem abrir a página.
    session_key = (
        st.session_state.api_key if provider == st.session_state.llm_provider else ""
    )
    fallback_key = session_key or api_key_from_env(provider)
    typed_key = st.text_input(
        t("Chave de API"),
        type="password",
        key=f"ui_api_key_{provider}",
        placeholder=t("Já configurada; deixe vazio para manter") if fallback_key else "",
    )
    st.caption(
        t(
            "A chave vale só enquanto esta página estiver aberta e não é gravada. "
            "Para não digitar de novo, coloque-a no arquivo `.env`."
        )
    )
    if not st.button(t("Aplicar"), type="primary", key="apply_ai"):
        return
    api_key = typed_key.strip() or fallback_key
    try:
        settings_from_values(provider, api_key)
    except ConfigError as exc:
        st.error(str(exc))
        return
    first_time = not st.session_state.app_ready
    _apply_settings(provider, api_key)
    if first_time:
        _go_to(MODE_JUDGE)
    st.success(t("Chave e provedor aplicados."))


def _save_language() -> None:
    save_language(st.session_state.ui_language)


def _render_language_picker() -> None:
    # O título fica nos dois idiomas, para quem não lê o atual achar onde trocar.
    st.header("Idioma / Language")
    st.session_state.ui_language = i18n.saved()
    st.segmented_control(
        "Idioma / Language",
        options=list(i18n.LANGUAGES),
        format_func=i18n.LANGUAGES.get,
        key="ui_language",
        required=True,
        on_change=_save_language,
        label_visibility="collapsed",
    )
    st.caption(
        t(
            "Vale para as telas, o menu da bandeja e as respostas da IA. As conversas já "
            "salvas ficam no idioma em que foram escritas. Na Mesa, cada convidado escolhe "
            "o próprio idioma na entrada."
        )
    )


def _save_skin() -> None:
    state = st.session_state
    state.skin = state.ui_skin
    save_appearance(state.skin, state.skin_modes)


def _save_skin_mode(skin_id: str) -> None:
    state = st.session_state
    state.skin_modes = {**state.skin_modes, skin_id: state[f"ui_mode_{skin_id}"]}
    save_appearance(state.skin, state.skin_modes)


def _render_skin_picker() -> None:
    state = st.session_state
    skin_id = state.skin
    state.setdefault("ui_skin", skin_id)
    st.radio(
        t("Visual"),
        options=list(skins.SKINS),
        format_func=lambda key: skins.SKINS[key].label,
        captions=[t(skin.description) for skin in skins.SKINS.values()],
        key="ui_skin",
        on_change=_save_skin,
    )
    state.setdefault(f"ui_mode_{skin_id}", state.skin_modes[skin_id])
    st.segmented_control(
        t("Cores de {skin}", skin=skins.SKINS[skin_id].label),
        options=list(skins.MODE_LABELS),
        format_func=lambda mode: t(skins.MODE_LABELS[mode]),
        key=f"ui_mode_{skin_id}",
        required=True,
        on_change=_save_skin_mode,
        args=(skin_id,),
    )
    st.caption(t("Cada visual guarda a própria escolha de cores."))


def _rules_date_label(date: str) -> str:
    try:
        return i18n.day(datetime.strptime(date, "%B %d, %Y").date())
    except ValueError:
        return date


def run_settings() -> None:
    if not st.session_state.app_ready:
        st.info(t("Para começar, escolha quem responde e informe a chave de API."))
    left, right = st.columns(2, gap="large")
    with left:
        st.header(t("Inteligência artificial"))
        _render_ai_form()
        st.header(t("Ditado"))
        st.caption(voice.engine_label())
        st.header(t("Aparência"))
        _render_skin_picker()
    with right:
        _render_language_picker()
        access_panel.render()
        _, date = official_rules()
        if date:
            st.header(t("Regras"))
            st.caption(
                t("Regras oficiais em vigor desde {date}.", date=_rules_date_label(date))
            )


def render_topbar() -> str:
    """Menu sempre visível. Devolve a tela escolhida."""
    with st.container(
        key="az-topo",
        horizontal=True,
        vertical_alignment="center",
        horizontal_alignment="distribute",
    ):
        menu = conversation_list.menu_button() if st.session_state.app_ready else ""
        st.html(f'<div class="az-left">{menu}<div class="az-brand">{blocks.mascot()}Azorius</div></div>')
        return st.segmented_control(
            t("Ir para"),
            options=list(NAV_LABELS),
            format_func=lambda mode: t(NAV_LABELS[mode]),
            key="app_mode",
            required=True,
            label_visibility="collapsed",
        )


_MESSAGES = {"judge": "judge_messages", "deck": "deckbuilder_messages"}
_CONV_MODES = {"judge": CONV_JUDGE, "deck": CONV_DECK}


def _reset_conversation(prefix: str) -> None:
    state = st.session_state
    for key in ("synced", "awaiting", "notice"):
        state.pop(f"_{prefix}_{key}", None)
    state[f"{prefix}_conversation_id"] = None
    if prefix == "deck":
        _bootstrap_deckbuilder_chat()
        state._next_deck_pane = PANE_CHAT
    else:
        state.judge_messages = []
        state.card_history = []


def _take_from_disk(prefix: str, saved: Conversation) -> None:
    state = st.session_state
    state[f"{prefix}_conversation_id"] = saved.id
    state[_MESSAGES[prefix]] = list(saved.messages)
    if prefix == "judge":
        state.card_history = list(saved.card_history)
    else:
        state.assembled_deck = list(saved.assembled_deck)
    state[f"_{prefix}_synced"] = saved.updated_at


def _open_conversation(prefix: str, conversation_id: str) -> None:
    loaded = load_conversation(conversation_id)
    if not loaded:
        return
    _reset_conversation(prefix)
    _take_from_disk(prefix, loaded)
    if prefix == "judge":
        st.session_state["_hydrate_cards"] = not loaded.card_history
    _scroll_to_last_question(prefix, loaded.messages)


def _sync_conversation(prefix: str) -> generation.Generation | None:
    """Traz o que foi salvo fora desta tela. Devolve a resposta em andamento, se houver."""
    state = st.session_state
    conversation_id = state[f"{prefix}_conversation_id"]
    if not conversation_id:
        return None
    # Antes de ler o arquivo: se já terminou, o que está salvo é o final.
    running = generation.running(conversation_id)
    saved = load_conversation(conversation_id)
    if saved is None:
        _reset_conversation(prefix)
        return None
    if saved.updated_at != state.get(f"_{prefix}_synced"):
        _take_from_disk(prefix, saved)
    awaiting = state.get(f"_{prefix}_awaiting")
    if awaiting == "asked" or (awaiting and not running):
        _scroll_to_last_question(prefix, saved.messages)
        state[f"_{prefix}_awaiting"] = "answer" if running else None
    if awaiting and not running and prefix == "deck" and not unanswered(saved.messages):
        if starts_quick_deck(_last_user_message(saved.messages) or ""):
            state.deck_pane = PANE_DECK
    return running


def _ask(prefix: str, question: str, work: generation.Work, request: dict | None = None) -> None:
    """Começa a responder em segundo plano, na conversa aberta."""
    state = st.session_state
    id_key = f"{prefix}_conversation_id"
    # O número entra na sessão antes: um segundo toque cai na mesma conversa e é recusado.
    state[id_key] = state[id_key] or new_id()
    state[f"_{prefix}_awaiting"] = "asked"
    started = generation.start(
        state[id_key],
        _CONV_MODES[prefix],
        question,
        work,
        request=request,
        opening=state[_MESSAGES[prefix]],
    )
    if not started:
        st.toast(t("Esta conversa já espera uma resposta."), icon="⏳")


_TABS = {CONV_JUDGE: MODE_JUDGE, CONV_DECK: MODE_DECKBUILDER, CONV_TABLE: MODE_TABLE}


def _open_saved(conversation: Conversation) -> None:
    """Abre uma conversa do histórico na aba dela."""
    state = st.session_state
    if conversation.mode == CONV_TABLE:
        state.table_conversation_id = conversation.id
    else:
        prefix = "judge" if conversation.mode == CONV_JUDGE else "deck"
        _open_conversation(prefix, conversation.id)
    state._next_app_mode = _TABS[conversation.mode]


def _close_saved_table() -> None:
    st.session_state.table_conversation_id = None


def render_conversations(conv_mode: str, prefix: str):
    """Gaveta de conversas e botões do topo. Devolve o lugar das cartas consultadas."""
    state = st.session_state
    conversation_list.render(
        conv_mode,
        state.get(f"{prefix}_conversation_id"),
        _open_saved,
        partial(_reset_conversation, prefix),
    )
    with st.container(horizontal=True, key="az-acoes"):
        # Conversa sem pergunta já é nova.
        if _last_user_message(state[_MESSAGES[prefix]]) and st.button(
            t("Nova conversa"), icon=":material/edit_square:", key=f"{prefix}_new_conv"
        ):
            _reset_conversation(prefix)
            st.rerun()
        return st.empty()


def _render_deck_actions(assembled: list[dict]) -> None:
    export = format_export(assembled)
    with st.container(horizontal=True):
        st.download_button(
            t("Baixar lista"),
            data=export,
            file_name="azorius-deck.txt",
            mime="text/plain",
            key="deck_export_download",
        )
        with st.popover(t("Copiar lista")):
            st.code(export, language=None)
        with st.popover(t("Levar ao Archidekt")):
            st.caption(
                t(
                    "No Archidekt, abra ou crie um deck, clique em Import cards e cole. "
                    "O site não aceita acentos nas categorias, por isso eles saem."
                )
            )
            st.code(format_archidekt_export(assembled), language=None)


def render_deck(sections: list[tuple[str, list[dict]]], assembled: list[dict]) -> None:
    """Deck em montagem: resumo, curva de mana e cartas com preço."""
    rows = [row for _, section_rows in sections for row in section_rows]
    commander = next(
        (r for title, rs in sections if title.lower() in ("comandante", "commander") for r in rs),
        None,
    )
    ids = popover_ids("deck")
    st.html(
        blocks.deck_header(
            commander,
            cards=total_cards(assembled),
            total=sum(r["line_brl"] or 0 for r in rows),
            missing=sum(r["line_brl"] is None for r in rows),
            ids=ids,
        )
    )
    _render_deck_actions(assembled)
    curve = blocks.mana_curve(rows)
    if curve:
        st.html(curve)
    show = (
        blocks.deck_piles
        if skins.SKINS[st.session_state.skin].deck_as_images
        else blocks.deck_list
    )
    st.html(show(sections, ids))
    estimated = blocks.estimate_note(rows)
    if estimated:
        st.caption(estimated)


def resolve_provider():
    try:
        settings = settings_from_values(
            st.session_state.llm_provider, st.session_state.api_key
        )
    except ConfigError as exc:
        st.session_state.app_ready = False
        st.warning(str(exc))
        st.stop()

    try:
        return get_provider(settings), settings
    except (ProviderError, ConfigError) as exc:
        st.session_state.app_ready = False
        st.error(str(exc))
        st.stop()


def _known_cards(text: str, names: list[str] | None = None) -> list[dict]:
    """Cartas da conversa, as de `names` e as citadas entre [[colchetes]], com imagem."""
    cards = [dict(c) for c in st.session_state.card_history if (c.get("name") or "").strip()]
    known = {c["name"].lower() for c in cards}
    cards += [{"name": n} for n in [*(names or []), *answers.mentioned_cards(text)] if n.lower() not in known]
    prefetch_cards([c["name"] for c in cards if not c.get("image_url")])
    for card in cards:
        if not card.get("image_url"):
            card["image_url"] = cached_card_image_url(card["name"])
    return cards


def _without_brackets(text: str) -> str:
    return CARD_MENTION.sub(r"\1", text)


# Acima disto é um deck inteiro, que já aparece em imagens ao lado da conversa.
MAX_PICTURED_CARDS = 30


def _deck_reply_html(
    content: str, cards: list[dict], key: str, written_in: str | None = None
) -> str:
    """Resposta do Deckbuilder: texto, imagens, listas com preço e total.

    `written_in`: idioma em que a resposta foi escrita, para a leitura em voz alta.
    """
    ids = popover_ids(key)

    def linked(text: str) -> str:
        return linkify_known_cards(_without_brackets(text), cards, {}, ids)

    parsed = parse_decklist_text(content)
    if not parsed.has_structured_list:
        cited = blocks.cards_in_text(_without_brackets(content), cards)
        return (
            blocks.card_strip(cited, ids)
            + linked(content)
            + speech.button(content, language=written_in)
        )

    sections = [(block.title, _priced_deck_rows(block.cards)[0]) for block in parsed.blocks]
    entering = [r for title, rows in sections if not is_cut_section(title) for r in rows]
    images = {
        c["name"].lower(): c["image_url"]
        for c in [*cards, *(r for _title, rows in sections for r in rows)]
        if c.get("image_url")
    }

    def prose(text: str) -> tuple[str, bool]:
        """Texto com as linhas de troca em imagens; diz também se havia trocas."""
        parts, swapped = [], False
        by_kind = itertools.groupby(text.split("\n"), key=lambda ln: bool(SWAP_LINE.match(ln)))
        for is_swap, lines in by_kind:
            if is_swap:
                swapped = True
                found = [SWAP_LINE.match(line).groupdict("") for line in lines]
                parts.append(blocks.swap_rows(found, images, ids))
            else:
                parts.append(linked("\n".join(lines)))
        return "".join(parts), swapped

    before, swapped = prose(parsed.prose_before or "")
    # As listas e as trocas ficam de fora da leitura: seriam dezenas de nomes.
    spoken = "\n".join(
        line
        for line in f"{parsed.prose_before or ''}\n{parsed.prose_after or ''}".split("\n")
        if not SWAP_LINE.match(line)
    )
    listed = blocks.deck_list(sections, ids)
    if swapped:
        listed = blocks.folded_list(listed)
    elif len(entering) <= MAX_PICTURED_CARDS:
        listed = blocks.card_grid(entering, ids) + listed
    return "".join(
        [
            before,
            speech.button(spoken, language=written_in),
            listed,
            blocks.list_total(entering),
            linked(parsed.prose_after or ""),
        ]
    )


def _anchor(prefix: str, index: int) -> str:
    return f"az-{prefix}-pergunta-{index}"


def _scroll_to_last_question(prefix: str, messages: list[dict]) -> None:
    """Pede que a próxima tela comece na última pergunta, com a resposta à vista."""
    asked = [i for i, m in enumerate(messages) if m.get("role") == "user"]
    if asked:
        st.session_state._scroll_to = _anchor(prefix, asked[-1])


def _run_pending_scroll() -> None:
    target = st.session_state.pop("_scroll_to", None)
    if not target:
        return
    # O número muda o conteúdo: sem isso o navegador não executaria de novo.
    count = st.session_state["_scroll_count"] = st.session_state.get("_scroll_count", 0) + 1
    st.html(
        f"<script>/* {count} */setTimeout(()=>document.getElementById({json.dumps(target)})"
        "?.scrollIntoView({block:'start'}),60)</script>",
        unsafe_allow_javascript=True,
    )


def _render_question(prefix: str, index: int, text: str) -> None:
    bubble = blocks.message(text, mine=True)
    st.html(f'<div class="az-anchor" id="{_anchor(prefix, index)}">{bubble}</div>')


def _last_user_message(messages: list[dict]) -> str | None:
    for msg in reversed(messages):
        if msg.get("role") == "user" and msg.get("content"):
            return str(msg["content"])
    return None


# Onde cada tela guarda as cartas da conversa, que ajudam o ditado a acertar nomes.
_CONVERSATION_CARDS = {"judge": "card_history", "deck": "assembled_deck"}


def _chat_controls(
    prefix: str,
    messages: list[dict],
    *,
    busy: bool,
    ask: Callable[[str], None],
    repeat: Callable[[], None],
) -> None:
    """Campo de mensagem fixo no rodapé e botão para reenviar a última."""
    if _last_user_message(messages) and not busy and not unanswered(messages):
        st.button(
            t("Reenviar última mensagem"),
            key=f"{prefix}_repeat",
            type="tertiary",
            on_click=repeat,
        )
    with st.container(key="az-entrada"):
        known = st.session_state[_CONVERSATION_CARDS[prefix]]
        voice.chat_box(
            t("Pergunte ao juiz") if prefix == "judge" else t("Fale sobre o deck"),
            key=f"{prefix}_chat_input",
            card_names=[card["name"] for card in known],
            disabled=busy,
            on_text=ask,
        )


INTERRUPTED = mark("A resposta parou no meio porque o Azorius foi fechado.")


def _render_pending(
    prefix: str,
    messages: list[dict],
    running: generation.Generation | None,
    repeat: Callable[[], None],
) -> None:
    """O que vem depois da última pergunta: o andamento, ou por que não há resposta."""
    question = unanswered(messages)
    if running:
        _render_progress(running, show_draft=question is not None)
    elif question:
        st.error(question.get("error") or t(INTERRUPTED))
        st.button(t("Tentar de novo"), key=f"{prefix}_retry", type="primary", on_click=repeat)


@st.fragment(run_every=1)
def _render_progress(running: generation.Generation, *, show_draft: bool) -> None:
    """Acompanha a resposta sem ser dono dela: sair desta tela não a interrompe."""
    if not running.is_running:
        st.rerun()
    if show_draft and running.draft:
        draft = blocks.judge_draft(_without_brackets(running.draft), popover_ids("escrevendo"))
        # Só com a palavra de abertura ainda não há o que mostrar.
        if draft:
            st.html(draft)
    st.html(blocks.progress(running.doing, blocks.THINKS))


def _show_consulted(spot, groups: list[list[dict]], *, beside: bool = True) -> None:
    cards = blocks.consulted_cards(groups)
    if cards:
        spot.html(blocks.card_history(cards, popover_ids("consultadas"), beside=beside))


def _render_judge_history(history_spot) -> None:
    messages = st.session_state.judge_messages
    rules, _ = official_rules()
    asked = ""
    consulted: list[list[dict]] = []
    for i, message in enumerate(messages):
        content = message["content"]
        if message["role"] == "user":
            asked = content
            _render_question("judge", i, content)
            continue
        cards = _known_cards(content)
        shown = blocks.cards_of_answer(asked, content, cards, message.get("cards"))
        consulted.append(shown)
        st.html(
            blocks.judge_answer(
                _without_brackets(content),
                shown,
                rules,
                popover_ids(f"juiz{i}"),
                language=message.get("lang"),
            )
        )
    _show_consulted(history_spot, consulted)
    if messages[-1]["role"] == "assistant":
        for note in messages[-1].get("notes", []):
            st.warning(note)


def run_judge_mode(provider, settings) -> None:
    state = st.session_state
    running = _sync_conversation("judge")
    history_spot = render_conversations(CONV_JUDGE, "judge")
    messages = state.judge_messages

    try:
        collection = get_collection(settings.llm_provider, settings.api_key)
    except (VectorDBError, ProviderError, ConfigError) as exc:
        st.error(str(exc))
        st.stop()

    if (
        state.pop("_hydrate_cards", False)
        and not running
        and any(m["role"] == "assistant" for m in messages)
        and not state.card_history
    ):
        generation.complete(state.judge_conversation_id, answers.recover_cards(provider))
        running = generation.running(state.judge_conversation_id)

    def ask(question: str) -> None:
        _ask("judge", question, answers.judge(provider, collection))

    def repeat() -> None:
        ask(_last_user_message(messages))

    if messages:
        _render_judge_history(history_spot)
    else:
        st.html(
            blocks.empty(
                t("Qual é a dúvida?"),
                t(
                    "Conte a jogada e cite as cartas pelo nome. "
                    "A resposta vem das regras oficiais."
                ),
            )
        )
    _render_pending("judge", messages, running, repeat)
    _chat_controls("judge", messages, busy=running is not None, ask=ask, repeat=repeat)
    _run_pending_scroll()


# Pedidos dos Decks -----------------------------------------------------------
# Rodam como callback, antes de a tela ser redesenhada: assim um toque logo em
# seguida não perde o pedido.


def _ask_deck(provider, question: str, request: dict) -> None:
    _ask("deck", question, answers.deck(provider, request), request)


def _budget(prefix: str) -> float | None:
    state = st.session_state
    return None if state[f"{prefix}_unlimited"] else float(state[f"{prefix}_budget"])


def _submit_autopilot(provider) -> None:
    state = st.session_state
    commander = state.quick_commander.strip()
    if not commander:
        state._deck_notice = t("Informe o comandante.")
        return
    request = {
        "flow": answers.FLOW_AUTOPILOT,
        "commander": commander,
        "bracket": int(state.quick_bracket),
        "budget": _budget("quick"),
    }
    question = answers.quick_question(commander, request["bracket"], request["budget"])
    _ask_deck(provider, question, request)


def _submit_upgrade(provider) -> None:
    state = st.session_state
    pasted = state.upgrade_paste
    if not pasted.strip():
        state._deck_notice = t("Cole uma lista primeiro.")
        return
    request = {
        "flow": answers.FLOW_UPGRADE,
        "commander": state.upgrade_commander.strip(),
        "bracket": int(state.upgrade_bracket),
        "budget_note": state.upgrade_budget.strip(),
        "pasted": pasted,
    }
    question = answers.upgrade_question(pasted, request["bracket"], request["budget_note"])
    _ask_deck(provider, question, request)


def _submit_bracket(provider, current: str, asks_commander: bool) -> None:
    """`current` é o deck da conversa; vazio, vale a lista colada."""
    state = st.session_state
    pasted = "" if current else state.upgrade_paste
    if not current and not pasted.strip():
        state._deck_notice = t("Cole uma lista primeiro.")
        return
    request = {
        "flow": answers.FLOW_BRACKET,
        "target": int(state.bracket_target),
        "commander": state.upgrade_commander.strip() if asks_commander else "",
        "pasted": pasted,
        "current": current,
        "budget": _budget("bracket"),
    }
    question = answers.bracket_question(pasted, request["target"], request["budget"])
    _ask_deck(provider, question, request)


def _render_notice() -> None:
    notice = st.session_state.pop("_deck_notice", None)
    if notice:
        st.warning(notice)


def _render_autopilot_panel(provider, *, busy: bool) -> None:
    st.caption(
        t(
            "Escolhe pela sinergia com o comandante e pela popularidade em Commander, dentro "
            "das regras do bracket. Pode levar alguns minutos por causa dos preços."
        )
    )
    with st.container(border=True):
        st.text_input(
            t("Comandante"),
            placeholder="Niv-Mizzet, Parun",
            key="quick_commander",
            **_KEEP,
        )
        st.select_slider(
            "Bracket",
            options=[1, 2, 3, 4, 5],
            value=3,
            key="quick_bracket",
            **_KEEP,
        )
        st.number_input(
            t("Orçamento máximo (R$)"),
            min_value=0.0,
            value=800.0,
            step=50.0,
            format="%.0f",
            key="quick_budget",
            **_KEEP,
        )
        st.checkbox(t("Sem limite de orçamento"), key="quick_unlimited", **_KEEP)
        st.button(
            t("Gerar deck"),
            key="quick_submit",
            type="primary",
            disabled=busy,
            on_click=_submit_autopilot,
            args=(provider,),
        )
    _render_notice()


def _start_import() -> None:
    link = st.session_state.archidekt_link
    background.begin(
        "archidekt", t("Lendo o deck no Archidekt..."), lambda: fetch_archidekt_deck(link)
    )


def _render_archidekt_import(next_button: str) -> None:
    """Preenche o formulário abaixo com um deck público do Archidekt."""
    with st.container(border=True):
        st.text_input(
            t("Link do Archidekt (opcional)"),
            placeholder="https://archidekt.com/decks/123456",
            key="archidekt_link",
            **_KEEP,
        )
        st.button(
            t("Importar"),
            key="archidekt_import",
            disabled=background.is_running("archidekt"),
            on_click=_start_import,
        )
    if background.is_running("archidekt"):
        background.render_wait("archidekt")
        return
    imported = background.take("archidekt")
    if not imported:
        return
    if imported.error:
        if not isinstance(imported.error, ArchidektError):
            raise imported.error
        st.error(str(imported.error))
        return
    deck = imported.result
    st.session_state.upgrade_commander = deck.commander
    st.session_state.upgrade_paste = deck.text
    title = t("{deck} de {owner}", deck=deck.name, owner=deck.owner) if deck.owner else deck.name
    # O nome vem de terceiros: sem escapar, viraria link ou imagem na tela.
    title = re.sub(r"([\\`*_\[\]<>$!:#~])", r"\\\1", title)
    st.success(
        t(
            "{count} cartas importadas de {title}: {url}. Confira abaixo e clique em {button}.",
            count=deck.total,
            title=title,
            url=deck.url,
            button=next_button,
        )
    )
    for note in deck.notes:
        st.warning(note)


def _render_upgrade_panel(provider, *, busy: bool) -> None:
    st.caption(
        t(
            "Importe do Archidekt ou cole a lista (Moxfield, Arena ou `1x Nome`) para receber "
            "sugestões de troca."
        )
    )
    _render_archidekt_import(t("Sugerir trocas"))
    with st.container(border=True):
        st.text_input(t("Comandante (opcional)"), key="upgrade_commander", **_KEEP)
        st.select_slider(
            t("Bracket alvo"),
            options=[1, 2, 3, 4, 5],
            value=3,
            key="upgrade_bracket",
            **_KEEP,
        )
        st.text_input(
            t("Orçamento em R$"),
            placeholder=t("R$ 800 / sem limite"),
            key="upgrade_budget",
            **_KEEP,
        )
        st.text_area(
            t("Lista do deck"),
            height=220,
            placeholder=t("# Comandante\n1x Sol Ring\n..."),
            key="upgrade_paste",
            **_KEEP,
        )
        st.button(
            t("Sugerir trocas"),
            key="upgrade_submit",
            type="primary",
            disabled=busy,
            on_click=_submit_upgrade,
            args=(provider,),
        )
    _render_notice()


def _render_bracket_panel(provider, *, busy: bool) -> None:
    """Sobe ou baixa o bracket do deck da conversa ou de uma lista colada."""
    assembled = st.session_state.assembled_deck
    if assembled:
        st.caption(
            t(
                "Vale para o deck desta conversa ({count} cartas). "
                "Para outro deck, abra uma conversa nova.",
                count=total_cards(assembled),
            )
        )
    else:
        st.caption(
            t("Importe do Archidekt ou cole a lista. As trocas saem com o motivo de cada uma.")
        )
        _render_archidekt_import(t("Ver trocas"))
    has_commander = any(
        c["section"].lower() in ("comandante", "commander") for c in assembled
    )
    with st.container(border=True):
        st.select_slider(
            t("Bracket desejado"),
            options=[1, 2, 3, 4, 5],
            value=3,
            key="bracket_target",
            **_KEEP,
        )
        if not has_commander:
            st.text_input(
                t("Comandante"),
                key="upgrade_commander",
                help=t("Dispensável se a lista já o indica."),
                **_KEEP,
            )
        if not assembled:
            st.text_area(
                t("Lista do deck"),
                height=220,
                placeholder=t("# Comandante\n1x Krenko, Mob Boss\n\n# Deck\n1x Sol Ring\n..."),
                key="upgrade_paste",
                **_KEEP,
            )
        st.number_input(
            t("Limite para as cartas novas (R$)"),
            min_value=0.0,
            value=200.0,
            step=50.0,
            format="%.0f",
            key="bracket_budget",
            **_KEEP,
        )
        st.checkbox(t("Sem limite de preço"), key="bracket_unlimited", **_KEEP)
        st.button(
            t("Ver trocas"),
            key="bracket_submit",
            type="primary",
            disabled=busy,
            on_click=_submit_bracket,
            args=(provider, format_export(assembled) if assembled else "", not has_commander),
        )
    _render_notice()


def _cards_of_deck_reply(message: dict, known: list[dict]) -> list[dict]:
    """Cartas de uma resposta dos Decks: as listadas, as trocadas e as citadas no texto."""
    content = message["content"]
    listed = [name for b in parse_decklist_text(content).blocks for _qty, name in b.cards]
    swaps = [m.groupdict("") for m in map(SWAP_LINE.match, content.split("\n")) if m]
    names = listed + [swap[side] for swap in swaps for side in ("out", "into")]
    prefetch_cards(names)
    cards = [{"name": name, "image_url": cached_card_image_url(name)} for name in names]
    # Sem imagem, o nome não é de uma carta que o Scryfall conheça.
    return [c for c in cards + blocks.cards_in_text(content, known) if c.get("image_url")]


def _render_deck_chat(provider, deck_rows: list[dict], history_spot, running) -> None:
    """Coluna da conversa: fluxo escolhido, mensagens e campo de texto."""
    messages = st.session_state.deckbuilder_messages
    busy = running is not None
    submode = st.segmented_control(
        t("Como montar"),
        options=[FLOW_CREATE, FLOW_UPGRADE, FLOW_BRACKET, FLOW_QUICK],
        format_func=t,
        key="deck_submode",
        persist_state="session",
        required=True,
        label_visibility="collapsed",
    )
    if submode != FLOW_CREATE:
        with st.expander(t(submode), expanded=len(messages) < 2):
            if submode == FLOW_QUICK:
                _render_autopilot_panel(provider, busy=busy)
            elif submode == FLOW_BRACKET:
                _render_bracket_panel(provider, busy=busy)
            else:
                _render_upgrade_panel(provider, busy=busy)

    in_deck = {row["name"].lower() for row in deck_rows}
    consulted: list[list[dict]] = []
    for i, message in enumerate(messages):
        if message["role"] == "user":
            _render_question("deck", i, message["content"])
        else:
            cards = _known_cards(message["content"], message.get("cards")) + deck_rows
            st.html(
                blocks.reply(
                    _deck_reply_html(message["content"], cards, f"msg{i}", message.get("lang"))
                )
            )
            consulted.append(
                # As do deck já estão na lista ao lado.
                [c for c in _cards_of_deck_reply(message, cards) if c["name"].lower() not in in_deck]
            )
    _show_consulted(history_spot, consulted, beside=not deck_rows)

    flow = answers.FLOW_CREATE if submode == FLOW_CREATE else answers.FLOW_IMPROVE

    def repeat() -> None:
        last = next(m for m in reversed(messages) if m["role"] == "user")
        _ask_deck(provider, last["content"], last.get("request") or {"flow": flow})

    _render_pending("deck", messages, running, repeat)
    # Na geração rápida não há conversa: o formulário faz tudo.
    if submode != FLOW_QUICK:
        _chat_controls(
            "deck",
            messages,
            busy=busy,
            ask=lambda text: _ask_deck(provider, text, {"flow": flow}),
            repeat=repeat,
        )
    _run_pending_scroll()


def run_deckbuilder_mode(provider) -> None:
    state = st.session_state
    if not state.deckbuilder_messages:
        _bootstrap_deckbuilder_chat()
    _greet_in_current_language()
    running = _sync_conversation("deck")
    messages = state.deckbuilder_messages
    # Conversas antigas: reconstrói a partir do chat. A lista de um pedido ainda sem
    # resposta não foi conferida, então fica de fora.
    if not state.assembled_deck:
        answered = messages[:-1] if unanswered(messages) else messages
        state.assembled_deck = rebuild_from_messages(answered)

    history_spot = render_conversations(CONV_DECK, "deck")
    assembled = state.assembled_deck
    if not assembled:
        _render_deck_chat(provider, [], history_spot, running)
        return

    count = total_cards(assembled)
    with st.container(key="az-alterna"):
        pane = st.segmented_control(
            t("Mostrar"),
            options=[PANE_CHAT, PANE_DECK],
            format_func=lambda p: t("Deck ({count})", count=count) if p == PANE_DECK else t(p),
            key="deck_pane",
            persist_state="session",
            required=True,
            label_visibility="collapsed",
        )
    st.html(f"<style>{skins.two_panes_css(show_deck=pane == PANE_DECK)}</style>")
    with st.spinner(t("Buscando imagens e preços...")):
        sections = [
            (title, _priced_deck_rows(cards)[0]) for title, cards in group_by_section(assembled)
        ]
    deck_column, chat_column = st.columns([2.1, 1], gap="medium")
    with deck_column, st.container(key="az-deck"):
        render_deck(sections, assembled)
    with chat_column, st.container(key="az-conversa"):
        rows = [row for _, section_rows in sections for row in section_rows]
        _render_deck_chat(provider, rows, history_spot, running)


def _render_missing_key() -> None:
    st.html(
        blocks.empty(
            t("Falta a chave da IA"), t("Ela é necessária para responder e montar decks.")
        )
    )
    with st.container(horizontal=True, horizontal_alignment="center"):
        if st.button(t("Abrir Ajustes"), type="primary"):
            _go_to(MODE_SETTINGS)


def main() -> None:
    # Antes de qualquer outra coisa: convidado não passa daqui.
    language.begin()
    role = visitors.current_role()
    if role != visitors.OWNER:
        if role == visitors.GUEST:
            table_room.render_as_guest()
        else:
            table_room.render_signed_out()
        return

    _ensure_session_defaults()
    state = st.session_state
    st.html(f"<style>{skins.css(state.skin, state.skin_modes[state.skin])}</style>")
    st.html(MANA_SYMBOL_CSS)
    voice.enable_reading()

    mode = render_topbar()
    if mode == MODE_SETTINGS:
        if state.app_ready:
            conversation_list.render(None, None, _open_saved, lambda: None, can_start=False)
        run_settings()
        return
    if not (state.app_ready and _session_settings_valid()):
        state.app_ready = False
        _render_missing_key()
        return

    provider, settings = resolve_provider()
    if mode == MODE_TABLE:
        live = conversation_of(visitors.ROOM)
        chosen = state.table_conversation_id
        conversation_list.render(
            CONV_TABLE, chosen or live, _open_saved, _close_saved_table, can_start=False
        )
        saved = load_conversation(chosen) if chosen and chosen != live else None
        if saved:
            table_panel.render_saved(saved, _close_saved_table)
            return
        table_panel.render(
            settings,
            prepare_rules=lambda: get_collection(settings.llm_provider, settings.api_key),
            open_settings=lambda: _go_to(MODE_SETTINGS),
        )
    elif mode == MODE_DECKBUILDER:
        run_deckbuilder_mode(provider)
    else:
        run_judge_mode(provider, settings)


main()

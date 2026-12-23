"""Telas do Azorius em Streamlit, abertas por `app.py`.

Este arquivo é EXCLUSIVAMENTE camada de apresentação: toda a lógica de negócio
vive em /services. Aqui apenas orquestramos as chamadas (injetando o provedor
de IA nos services que precisam dele) e traduzimos erros em mensagens de UI.
"""

from __future__ import annotations

import itertools
import json
import re
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

import streamlit as st

from services.archidekt import ArchidektError, fetch_archidekt_deck, format_archidekt_export
from services.config import (
    CHROMA_DIR,
    VALID_PROVIDERS,
    ConfigError,
    api_key_from_env,
    load_appearance,
    load_ui_defaults,
    save_appearance,
    save_ui_settings,
    settings_from_values,
)
from services.conversations import (
    MODE_DECKBUILDER as CONV_DECK,
    MODE_JUDGE as CONV_JUDGE,
    delete_conversation,
    list_conversations,
    load_conversation,
    new_conversation,
    save_conversation,
    title_from_messages,
)
from services.bracket_change import SWAP_LINE, change_bracket
from services.card_preview import format_brl_label, linkify_known_cards, popover_ids
from services.deck_assembly import (
    AUTOPILOT_MARKER,
    BRACKET_MARKER,
    UPGRADE_MARKER,
    extract_entries_from_text,
    format_export,
    group_by_section,
    merge_entries,
    rebuild_from_messages,
    total_cards,
)
from services.deck_composition import PACKAGE_LABELS_PT
from services.deck_engine import build_autopilot_deck
from services.deck_upgrade import build_upgrade_brief
from services.decklist_parse import is_cut_section, normalize_pasted_text, parse_decklist_text
from services.ligamagic_prices import clear_last_warning, fetch_ligamagic_brl, get_last_warning
from services.prices import resolve_brl_price
from services.mana_symbols import MANA_SYMBOL_CSS
from services.llm_engine import (
    DECKBUILDER_BOOTSTRAP_MESSAGE,
    chat_deckbuilder,
    chat_deckbuilder_upgrade,
    extract_card_names_from_answer,
    extract_card_names_llm,
    introduce_autopilot_deck,
    rewrite_rules_query,
)
from services.providers import ProviderError, get_provider
from services.research import plan_research, stream_answer
from services.scryfall_api import fetch_card_data, fetch_card_image_url, fetch_card_market_info, prefetch_cards
from services.vector_db import (
    JUDGE_RULES,
    VectorDBError,
    initialize_db,
    query_rules,
)
from ui import access_panel, blocks, skins, speech, table_panel, table_room, visitors, voice
from ui.rules import official_rules

# Convenção da comunidade MTG: cartas citadas entre [[colchetes duplos]].
CARD_MENTION_PATTERN = re.compile(r"\[\[([^\[\]]+)\]\]")

MODE_JUDGE = "Modo Juiz"
MODE_DECKBUILDER = "Modo Deckbuilder"
MODE_TABLE = "Juiz de mesa"
MODE_SETTINGS = "Configurações"
# Telas do menu, na ordem em que aparecem.
NAV_LABELS = {
    MODE_JUDGE: "Juiz",
    MODE_TABLE: "Mesa",
    MODE_DECKBUILDER: "Decks",
    MODE_SETTINGS: "Ajustes",
}
FLOW_CREATE, FLOW_UPGRADE = "Criar do zero", "Melhorar lista"
FLOW_BRACKET, FLOW_QUICK = "Mudar Bracket", "Geração rápida"
PANE_CHAT, PANE_DECK = "Conversa", "Deck"
PROVIDER_LABELS = {"gemini": "Google Gemini", "openai": "OpenAI", "claude": "Claude (Anthropic)"}
_BASIC_PRICE_ZERO = frozenset(
    {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}
)

st.set_page_config(page_title="Azorius", page_icon=Path(__file__).with_name("icon.png"), layout="wide")


@st.cache_resource(show_spinner="Preparando as regras. A primeira vez leva alguns minutos...")
def get_collection(provider_name: str, _api_key: str):
    settings = settings_from_values(provider_name, _api_key)
    embed_provider = get_provider(settings)
    persist_dir = CHROMA_DIR / provider_name
    return initialize_db(embed_fn=embed_provider.embed, persist_dir=persist_dir)


def extract_card_names(text: str) -> list[str]:
    """Extrai nomes de cartas citados como [[Nome da Carta]]."""
    seen: list[str] = []
    for name in CARD_MENTION_PATTERN.findall(text):
        cleaned = name.strip()
        if cleaned and cleaned.lower() not in (s.lower() for s in seen):
            seen.append(cleaned)
    return seen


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
        "deck_submode": FLOW_CREATE,
        "deck_pane": PANE_CHAT,
        "judge_conversation_id": None,
        "deck_conversation_id": None,
        "pending_chat_submit": None,
        "judge_notes": [],
    }.items():
        state.setdefault(key, value)
    # Valor de um widget só pode mudar antes de ele ser desenhado.
    for key in ("app_mode", "deck_pane"):
        if f"_next_{key}" in state:
            state[key] = state.pop(f"_next_{key}")


def _bootstrap_deckbuilder_chat() -> None:
    st.session_state.deckbuilder_messages = [
        {"role": "assistant", "content": DECKBUILDER_BOOTSTRAP_MESSAGE}
    ]
    st.session_state.deck_conversation_id = None
    st.session_state.assembled_deck = []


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
        "Quem responde",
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
        "Chave de API",
        type="password",
        key=f"ui_api_key_{provider}",
        placeholder="Já configurada; deixe vazio para manter" if fallback_key else "",
    )
    st.caption(
        "A chave vale só enquanto esta página estiver aberta e não é gravada. "
        "Para não digitar de novo, coloque-a no arquivo `.env`."
    )
    if not st.button("Aplicar", type="primary"):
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
    st.success("Chave e provedor aplicados.")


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
        "Visual",
        options=list(skins.SKINS),
        format_func=lambda key: skins.SKINS[key].label,
        captions=[skin.description for skin in skins.SKINS.values()],
        key="ui_skin",
        on_change=_save_skin,
    )
    state.setdefault(f"ui_mode_{skin_id}", state.skin_modes[skin_id])
    st.segmented_control(
        f"Cores de {skins.SKINS[skin_id].label}",
        options=list(skins.MODE_LABELS),
        format_func=skins.MODE_LABELS.get,
        key=f"ui_mode_{skin_id}",
        required=True,
        on_change=_save_skin_mode,
        args=(skin_id,),
    )
    st.caption("Cada visual guarda a própria escolha de cores.")


def _rules_date_label(date: str) -> str:
    try:
        return f"{datetime.strptime(date, '%B %d, %Y'):%d/%m/%Y}"
    except ValueError:
        return date


def run_settings() -> None:
    if not st.session_state.app_ready:
        st.info("Para começar, escolha quem responde e informe a chave de API.")
    st.header("Inteligência artificial")
    _render_ai_form()
    st.header("Aparência")
    _render_skin_picker()
    access_panel.render()
    _, date = official_rules()
    if date:
        st.header("Regras")
        st.caption(f"Regras oficiais em vigor desde {_rules_date_label(date)}.")


def render_topbar() -> str:
    """Menu sempre visível. Devolve a tela escolhida."""
    with st.container(
        key="az-topo",
        horizontal=True,
        vertical_alignment="center",
        horizontal_alignment="distribute",
    ):
        st.html('<div class="az-brand">Azorius</div>')
        return st.segmented_control(
            "Ir para",
            options=list(NAV_LABELS),
            format_func=NAV_LABELS.get,
            key="app_mode",
            required=True,
            label_visibility="collapsed",
        )


def _reset_conversation(prefix: str) -> None:
    state = st.session_state
    state.pop("_confirm_delete", None)
    if prefix == "deck":
        _bootstrap_deckbuilder_chat()
        state._next_deck_pane = PANE_CHAT
    else:
        state.judge_messages = []
        state.judge_conversation_id = None
        state.card_history = []
        state.judge_notes = []


def _open_conversation(prefix: str, conversation_id: str) -> None:
    state = st.session_state
    loaded = load_conversation(conversation_id)
    if not loaded:
        return
    _reset_conversation(prefix)
    state[f"{prefix}_conversation_id"] = loaded.id
    if prefix == "judge":
        state.judge_messages = list(loaded.messages)
        state.card_history = list(loaded.card_history or [])
        state["_hydrate_cards"] = not loaded.card_history
    else:
        state.deckbuilder_messages = list(loaded.messages)
        state.assembled_deck = list(loaded.assembled_deck or []) or rebuild_from_messages(
            loaded.messages
        )
    _scroll_to_last_question(prefix, loaded.messages)


def render_conversations(conv_mode: str, prefix: str):
    """Conversas salvas: abrir, começar outra e apagar. Devolve o lugar das cartas consultadas."""
    state = st.session_state
    current = state.get(f"{prefix}_conversation_id")
    with st.container(horizontal=True, key="az-conversas"):
        with st.popover("Conversas"):
            items = list_conversations(conv_mode)[:30]
            if not items:
                st.caption("Nenhuma conversa salva ainda.")
            for conv in items:
                confirming = state.get("_confirm_delete") == conv.id
                with st.container(horizontal=True, vertical_alignment="center"):
                    if st.button(
                        ("● " if conv.id == current else "") + (conv.title or "Conversa"),
                        key=f"{prefix}_open_{conv.id}",
                        width="stretch",
                    ):
                        _open_conversation(prefix, conv.id)
                        st.rerun()
                    # Dois toques, porque apagar não tem volta e o dedo erra.
                    if st.button(
                        "Apagar?" if confirming else "✕",
                        key=f"{prefix}_del_{conv.id}",
                        help="Apagar conversa",
                    ):
                        if confirming:
                            delete_conversation(conv.id)
                            state.pop("_confirm_delete")
                            if conv.id == current:
                                _reset_conversation(prefix)
                        else:
                            state._confirm_delete = conv.id
                        st.rerun()
        if st.button("Nova conversa", key=f"{prefix}_new_conv"):
            _reset_conversation(prefix)
            st.rerun()
        return st.empty()


def _persist_messages(prefix: str, conv_mode: str, messages: list[dict]) -> None:
    id_key = f"{prefix}_conversation_id"
    conv_id = st.session_state.get(id_key)
    if conv_id:
        conv = load_conversation(conv_id)
        if conv is None:
            conv = new_conversation(conv_mode)
            st.session_state[id_key] = conv.id
    else:
        conv = new_conversation(conv_mode)
        st.session_state[id_key] = conv.id
    conv.messages = list(messages)
    conv.title = title_from_messages(messages, fallback=conv.title)
    conv.mode = conv_mode
    if conv_mode == CONV_JUDGE:
        conv.card_history = list(st.session_state.get("card_history") or [])
    else:
        conv.assembled_deck = list(st.session_state.get("assembled_deck") or [])
    save_conversation(conv)


def _ingest_assistant_deck_text(content: str) -> None:
    """Incorpora cartas da resposta do assistente ao deck em montagem."""
    entries = extract_entries_from_text(content)
    if not entries:
        return
    st.session_state.assembled_deck = merge_entries(
        st.session_state.get("assembled_deck") or [], entries
    )


def _render_deck_actions(assembled: list[dict]) -> None:
    export = format_export(assembled)
    with st.container(horizontal=True):
        st.download_button(
            "Baixar lista",
            data=export,
            file_name="azorius-deck.txt",
            mime="text/plain",
            key="deck_export_download",
        )
        with st.popover("Copiar lista"):
            st.code(export, language=None)
        with st.popover("Levar ao Archidekt"):
            st.caption(
                "No Archidekt, abra ou crie um deck, clique em Import cards e cole. "
                "O site não aceita acentos nas categorias, por isso eles saem."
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


def _slim_card_for_storage(card: dict) -> dict:
    """Campos mínimos persistidos no JSON da conversa."""
    return {
        "name": card.get("name", ""),
        "mana_cost": card.get("mana_cost", ""),
        "type_line": card.get("type_line", ""),
        "oracle_text": card.get("oracle_text", ""),
        "image_url": card.get("image_url"),
    }


def update_card_history(new_cards: list[dict]) -> None:
    if not new_cards:
        return
    ordered: list[dict] = []
    seen: set[str] = set()
    for card in new_cards:
        key = (card.get("name") or "").lower()
        if not key or key in seen:
            continue
        ordered.append(_slim_card_for_storage(card))
        seen.add(key)
    history = [
        card
        for card in st.session_state.card_history
        if (card.get("name") or "").lower() not in seen
    ]
    st.session_state.card_history = ordered + history


def hydrate_card_history_from_messages(provider, messages: list[dict]) -> list[dict]:
    """Reconstrói histórico de cartas a partir do texto (conversas antigas)."""
    names: list[str] = []
    for msg in messages:
        content = msg.get("content") or ""
        names.extend(extract_card_names(content))
    blob = "\n\n".join(
        str(m.get("content") or "") for m in messages if m.get("content")
    )
    if blob.strip():
        try:
            names.extend(extract_card_names_from_answer(provider, blob))
        except ProviderError:
            pass
    # Dedup preservando ordem
    unique: list[str] = []
    seen: set[str] = set()
    for name in names:
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(name)
    resolved: list[dict] = []
    for name in unique[:40]:
        card = fetch_card_data(name, question=blob[:500] or name)
        if card:
            resolved.append(_slim_card_for_storage(card))
    return resolved


def resolve_cards(
    names: list[str],
    *,
    context: str,
    skip_known: bool = True,
) -> tuple[list[dict], list[str]]:
    known = {card["name"].lower() for card in st.session_state.card_history}
    resolved: list[dict] = []
    missing: list[str] = []
    seen_resolved: set[str] = set()
    for name in names:
        if skip_known and name.lower() in known:
            continue
        card = fetch_card_data(name, question=context)
        if card is None:
            missing.append(name)
            continue
        key = card["name"].lower()
        if key in seen_resolved or (skip_known and key in known):
            continue
        resolved.append(card)
        seen_resolved.add(key)
    return resolved, missing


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
    cards += [{"name": n} for n in [*(names or []), *extract_card_names(text)] if n.lower() not in known]
    prefetch_cards([c["name"] for c in cards if not c.get("image_url")])
    for card in cards:
        if not card.get("image_url"):
            card["image_url"] = cached_card_image_url(card["name"])
    return cards


def _without_brackets(text: str) -> str:
    return CARD_MENTION_PATTERN.sub(r"\1", text)


# Acima disto é um deck inteiro, que já aparece em imagens ao lado da conversa.
MAX_PICTURED_CARDS = 30


def _deck_reply_html(content: str, cards: list[dict], key: str) -> str:
    """Resposta do Deckbuilder: texto, imagens, listas com preço e total."""
    ids = popover_ids(key)

    def linked(text: str) -> str:
        return linkify_known_cards(_without_brackets(text), cards, {}, ids)

    parsed = parse_decklist_text(content)
    if not parsed.has_structured_list:
        cited = blocks.cards_in_text(_without_brackets(content), cards)
        return blocks.card_strip(cited, ids) + linked(content) + speech.button(content)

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
    listed = blocks.deck_list(sections, ids, columns=1)
    if swapped:
        listed = blocks.folded_list(listed)
    elif len(entering) <= MAX_PICTURED_CARDS:
        listed = blocks.card_grid(entering, ids) + listed
    return "".join(
        [
            before,
            speech.button(spoken),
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


def _chat_controls(prefix: str, messages: list[dict]) -> str | None:
    """Campo de mensagem fixo no rodapé e botão para reenviar a última."""
    resend_slot = st.empty()
    with st.container(key="az-entrada"):
        known = st.session_state[_CONVERSATION_CARDS[prefix]]
        typed = voice.chat_box(
            "Pergunte ao juiz" if prefix == "judge" else "Fale sobre o deck",
            key=f"{prefix}_chat_input",
            card_names=[card["name"] for card in known],
        )
    pending = st.session_state.pending_chat_submit
    if pending and pending.get("prefix") == prefix:
        st.session_state.pending_chat_submit = None
        return pending.get("text")
    if typed:
        return typed

    last = _last_user_message(messages)
    if last and resend_slot.button(
        "Reenviar última mensagem", key=f"{prefix}_repeat", type="tertiary"
    ):
        st.session_state.pending_chat_submit = {"prefix": prefix, "text": last}
        st.rerun()
    return None


def _drop_unanswered(messages: list[dict]) -> None:
    """Uma falha deixa a pergunta sem resposta; reenviar não pode duplicá-la."""
    if messages and messages[-1].get("role") == "user":
        messages.pop()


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
                _without_brackets(content), shown, rules, popover_ids(f"juiz{i}")
            )
        )
    _show_consulted(history_spot, consulted)
    for note in st.session_state.judge_notes:
        st.warning(note)


def _show_while_written(chunks: Iterable[str]) -> str:
    """Mostra a resposta chegando e devolve o texto completo."""
    spot, answer, shown = st.empty(), "", ""
    with st.spinner("O juiz está escrevendo a explicação..."):
        for chunk in chunks:
            answer += chunk
            draft = blocks.judge_draft(_without_brackets(answer), popover_ids("escrevendo"))
            if draft != shown:
                spot.html(draft)
                shown = draft
    return answer


def run_judge_mode(provider, settings) -> None:
    history_spot = render_conversations(CONV_JUDGE, "judge")
    messages = st.session_state.judge_messages

    try:
        collection = get_collection(settings.llm_provider, settings.api_key)
    except (VectorDBError, ProviderError, ConfigError) as exc:
        st.error(str(exc))
        st.stop()

    if (
        st.session_state.pop("_hydrate_cards", False)
        and messages
        and not st.session_state.card_history
    ):
        with st.spinner("Procurando as cartas da conversa..."):
            st.session_state.card_history = hydrate_card_history_from_messages(
                provider, messages
            )
            _persist_messages("judge", CONV_JUDGE, messages)

    intro = st.empty()
    if messages:
        _render_judge_history(history_spot)
    question = _chat_controls("judge", messages)
    if not question:
        if not messages:
            intro.html(
                blocks.empty(
                    "Qual é a dúvida?",
                    "Conte a jogada e cite as cartas pelo nome. "
                    "A resposta vem das regras oficiais.",
                )
            )
        _run_pending_scroll()
        return

    st.session_state.judge_notes = []
    _drop_unanswered(messages)
    history = list(messages)
    messages.append({"role": "user", "content": question})
    _render_question("judge", len(messages) - 1, question)
    _scroll_to_last_question("judge", messages)
    _run_pending_scroll()

    notes: list[str] = []
    card_names = extract_card_names(question)
    if not card_names:
        with st.spinner("Identificando as cartas..."):
            card_names = extract_card_names_llm(provider, question, history, warnings=notes)

    with st.spinner("Consultando as cartas..."):
        cards, missing_cards = resolve_cards(card_names, context=question, skip_known=False)
    notes += [f"Carta não encontrada no Scryfall: {name}" for name in missing_cards]
    notes += [
        f"Não consegui conferir as notas oficiais de {c['name']}."
        for c in cards
        if c["rulings"] is None
    ]

    with st.spinner("Vendo o que a pergunta pede..."):
        research = plan_research(provider, question, history, warnings=notes)

    try:
        with st.spinner("Procurando nas regras oficiais..."):
            search_query = rewrite_rules_query(
                provider, question, history, cards, warnings=notes
            )
            rules_context = query_rules(
                collection, provider.embed, search_query, n_results=JUDGE_RULES
            )
        stream = stream_answer(
            provider, cards, rules_context, question, history, missing_cards,
            research, warnings=notes,
        )
        doing = "pesquisando" if research.needed else "analisando"
        with st.spinner(f"O juiz está {doing}. Pode demorar um pouco..."):
            first_chunk = next(stream, "")
        answer = _show_while_written(itertools.chain([first_chunk], stream))
    except (VectorDBError, ProviderError) as exc:
        update_card_history(cards)
        st.error(str(exc))
        return

    messages.append(
        {"role": "assistant", "content": answer, "cards": [card["name"] for card in cards]}
    )
    # Salva já: a busca de cartas abaixo pode demorar ou falhar.
    update_card_history(cards)
    _persist_messages("judge", CONV_JUDGE, messages)
    with st.spinner("Preparando as cartas citadas..."):
        answer_cards, _ = resolve_cards(
            extract_card_names_from_answer(provider, answer), context=answer
        )
        update_card_history(cards + answer_cards)
        _persist_messages("judge", CONV_JUDGE, messages)
    st.session_state.judge_notes = notes
    _scroll_to_last_question("judge", messages)
    st.rerun()


def _render_autopilot_panel(provider) -> None:
    st.caption(
        "Escolhe pela sinergia com o comandante e pela popularidade em Commander, dentro "
        "das regras do bracket. Pode levar alguns minutos por causa dos preços."
    )
    with st.form("autopilot_form"):
        commander = st.text_input("Comandante", placeholder="Niv-Mizzet, Parun")
        bracket = st.select_slider("Bracket", options=[1, 2, 3, 4, 5], value=3)
        budget = st.number_input(
            "Orçamento máximo (R$)", min_value=0.0, value=800.0, step=50.0, format="%.0f"
        )
        unlimited = st.checkbox("Sem limite de orçamento")
        submitted = st.form_submit_button("Gerar deck", type="primary")

    if not submitted:
        return
    if not commander.strip():
        st.warning("Informe o comandante.")
        return

    limit = None if unlimited else float(budget)
    with st.spinner("Buscando cartas, escolhendo e consultando preços..."):
        result = build_autopilot_deck(commander.strip(), int(bracket), limit)
    if not result["ok"]:
        st.error(result["error"])
        return

    commander_name = result["commander"]["name"]
    with st.spinner("Escrevendo a apresentação..."):
        intro = introduce_autopilot_deck(
            provider,
            result["export"],
            commander_name=commander_name,
            bracket=int(bracket),
            themes=result["themes"],
        )
    # Os avisos vão na mensagem: a página recarrega em seguida e apagaria um st.warning.
    notes = "\n".join(f"- {note}" for note in result["notes"])
    answer = "\n\n".join(part for part in (intro, notes, result["export"]) if part)

    budget_label = "sem limite" if limit is None else f"até R$ {limit:.0f}"
    st.session_state.deckbuilder_messages += [
        {
            "role": "user",
            "content": (
                f"{AUTOPILOT_MARKER} {commander_name} · Bracket {bracket} · {budget_label}"
            ),
        },
        {"role": "assistant", "content": answer},
    ]
    st.session_state.assembled_deck = []
    _ingest_assistant_deck_text(answer)
    _persist_messages("deck", CONV_DECK, st.session_state.deckbuilder_messages)
    st.session_state._next_deck_pane = PANE_DECK
    st.rerun()


def _upgrade_notes(analysis: dict, warning: str | None) -> list[str]:
    """Resumo da auditoria que acompanha a resposta do assistente."""
    notes = [
        f"{analysis['total_cards']} cartas reconhecidas, "
        f"{format_brl_label(analysis['total_brl'])} no total."
    ]
    if analysis["missing"]:
        notes.append("Não encontradas no Scryfall: " + ", ".join(analysis["missing"]) + ".")
    if analysis["unpriced"]:
        notes.append("Sem preço, fora do total: " + ", ".join(analysis["unpriced"]) + ".")
    if analysis["gaps"]:
        notes.append(
            "Abaixo do recomendado: "
            + ", ".join(
                f"{PACKAGE_LABELS_PT[g['package']]} (faltam {g['deficit']})"
                for g in analysis["gaps"]
            )
            + "."
        )
    if warning:
        notes.append(warning)
    return notes


def _render_archidekt_import(next_button: str) -> None:
    """Preenche o formulário abaixo com um deck público do Archidekt."""
    with st.form("archidekt_form"):
        link = st.text_input(
            "Link do Archidekt (opcional)",
            placeholder="https://archidekt.com/decks/123456",
            key="archidekt_link",
        )
        submitted = st.form_submit_button("Importar")
    if not submitted:
        return
    try:
        with st.spinner("Lendo o deck no Archidekt..."):
            deck = fetch_archidekt_deck(link)
    except ArchidektError as exc:
        st.error(str(exc))
        return
    st.session_state.upgrade_commander = deck.commander
    st.session_state.upgrade_paste = deck.text
    title = f"{deck.name} de {deck.owner}" if deck.owner else deck.name
    # O nome vem de terceiros: sem escapar, viraria link ou imagem na tela.
    title = re.sub(r"([\\`*_\[\]<>$!:#~])", r"\\\1", title)
    st.success(
        f"{deck.total} cartas importadas de {title}: {deck.url}. "
        f"Confira abaixo e clique em {next_button}."
    )
    for note in deck.notes:
        st.warning(note)


def _render_upgrade_panel(provider) -> None:
    st.caption(
        "Importe do Archidekt ou cole a lista (Moxfield, Arena ou `1x Nome`) para receber "
        "sugestões de troca."
    )
    _render_archidekt_import("Sugerir trocas")
    with st.form("upgrade_form"):
        commander = st.text_input("Comandante (opcional)", key="upgrade_commander")
        bracket = st.select_slider(
            "Bracket alvo", options=[1, 2, 3, 4, 5], value=3, key="upgrade_bracket"
        )
        budget_note = st.text_input(
            "Orçamento em R$",
            placeholder="R$ 800 / sem limite",
            key="upgrade_budget",
        )
        pasted = st.text_area(
            "Lista do deck",
            height=220,
            placeholder="# Comandante\n1x Sol Ring\n...",
            key="upgrade_paste",
        )
        submitted = st.form_submit_button("Sugerir trocas", type="primary")

    if not submitted:
        return
    if not pasted.strip():
        st.warning("Cole uma lista primeiro.")
        return

    clear_last_warning()
    with st.spinner(
        "Conferindo a lista e os preços. Pode demorar..."
    ):
        brief, analysis = build_upgrade_brief(
            pasted,
            commander_name=commander.strip() or None,
            bracket=int(bracket),
            budget_note=budget_note.strip(),
        )

    if not analysis["entries"]:
        st.error("Nenhuma carta da lista foi reconhecida no Scryfall.")
        return

    pasted_list = normalize_pasted_text(pasted, analysis["names"])
    user_msg = (
        f"{UPGRADE_MARKER} (Bracket {bracket}"
        + (f", {budget_note}" if budget_note.strip() else "")
        + f").\n\n{pasted_list}"
    )
    history_before = list(st.session_state.deckbuilder_messages)

    llm_input = (
        f"{brief}\n\n"
        "Com base na auditoria acima e na lista do jogador, inicie o Passo de upgrades "
        "pelo pacote com maior déficit. Liste o que sai em `# Cortes` e o que entra em `# Entradas`, "
        "no formato Nx Nome. Orçamento e preços só em R$."
    )
    with st.spinner("Escolhendo as trocas..."):
        try:
            answer = chat_deckbuilder_upgrade(provider, llm_input, history_before)
        except ProviderError as exc:
            st.error(str(exc))
            return

    notes = _upgrade_notes(analysis, get_last_warning())
    answer = "\n".join(f"- {note}" for note in notes) + f"\n\n{answer}"

    st.session_state.deckbuilder_messages += [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": answer},
    ]
    # A lista colada substitui o deck atual; cortes e entradas valem sobre ela.
    st.session_state.assembled_deck = []
    _ingest_assistant_deck_text(pasted_list)
    _ingest_assistant_deck_text(answer)
    _persist_messages("deck", CONV_DECK, st.session_state.deckbuilder_messages)
    _scroll_to_last_question("deck", st.session_state.deckbuilder_messages)
    st.rerun()


def _render_bracket_panel() -> None:
    """Sobe ou baixa o bracket do deck da conversa ou de uma lista colada."""
    assembled = st.session_state.assembled_deck
    if assembled:
        st.caption(
            f"Vale para o deck desta conversa ({total_cards(assembled)} cartas). "
            "Para outro deck, abra uma conversa nova."
        )
    else:
        st.caption("Importe do Archidekt ou cole a lista. As trocas saem com o motivo de cada uma.")
        _render_archidekt_import("Ver trocas")
    has_commander = any(
        c["section"].lower() in ("comandante", "commander") for c in assembled
    )
    with st.form("bracket_form"):
        target = st.select_slider("Bracket desejado", options=[1, 2, 3, 4, 5], value=3)
        commander, pasted = "", ""
        if not has_commander:
            commander = st.text_input(
                "Comandante", key="upgrade_commander", help="Dispensável se a lista já o indica."
            )
        if not assembled:
            pasted = st.text_area(
                "Lista do deck",
                height=220,
                placeholder="# Comandante\n1x Krenko, Mob Boss\n\n# Deck\n1x Sol Ring\n...",
                key="upgrade_paste",
            )
        budget = st.number_input(
            "Limite para as cartas novas (R$)",
            min_value=0.0, value=200.0, step=50.0, format="%.0f",
        )
        unlimited = st.checkbox("Sem limite de preço")
        submitted = st.form_submit_button("Ver trocas", type="primary")

    if not submitted:
        return
    if not assembled and not pasted.strip():
        st.warning("Cole uma lista primeiro.")
        return

    with st.spinner("Conferindo a lista e escolhendo as trocas. Pode demorar..."):
        result = change_bracket(
            format_export(assembled) if assembled else pasted,
            int(target),
            commander_name=commander.strip(),
            budget=None if unlimited else float(budget),
        )
    if not result["ok"]:
        st.error(result["error"])
        return

    limit = "sem limite de preço" if unlimited else f"até R$ {budget:.0f} em cartas novas"
    if assembled:
        request = f"Levar este deck ao Bracket {target}, {limit}."
    else:
        pasted_list = normalize_pasted_text(pasted, result["names"])
        if commander.strip():
            # Por último, para valer a seção mesmo se a carta já veio na lista.
            leaders = "\n".join(f"1x {name}" for name in result["commanders"])
            pasted_list += f"\n\n# Comandante\n{leaders}"
        request = f"{BRACKET_MARKER} para {target}, {limit}.\n\n{pasted_list}"
        _ingest_assistant_deck_text(pasted_list)
    messages = st.session_state.deckbuilder_messages
    messages += [
        {"role": "user", "content": request},
        {"role": "assistant", "content": result["answer"]},
    ]
    _ingest_assistant_deck_text(result["answer"])
    _persist_messages("deck", CONV_DECK, messages)
    _scroll_to_last_question("deck", messages)
    st.rerun()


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


def _render_deck_chat(provider, deck_rows: list[dict], history_spot) -> None:
    """Coluna da conversa: fluxo escolhido, mensagens e campo de texto."""
    messages = st.session_state.deckbuilder_messages
    submode = st.segmented_control(
        "Como montar",
        options=[FLOW_CREATE, FLOW_UPGRADE, FLOW_BRACKET, FLOW_QUICK],
        key="deck_submode",
        required=True,
        label_visibility="collapsed",
    )
    if submode != FLOW_CREATE:
        with st.expander(submode, expanded=len(messages) < 2):
            if submode == FLOW_QUICK:
                _render_autopilot_panel(provider)
            elif submode == FLOW_BRACKET:
                _render_bracket_panel()
            else:
                _render_upgrade_panel(provider)

    in_deck = {row["name"].lower() for row in deck_rows}
    consulted: list[list[dict]] = []
    for i, message in enumerate(messages):
        if message["role"] == "user":
            _render_question("deck", i, message["content"])
        else:
            cards = _known_cards(message["content"], message.get("cards")) + deck_rows
            st.html(blocks.reply(_deck_reply_html(message["content"], cards, f"msg{i}")))
            consulted.append(
                # As do deck já estão na lista ao lado.
                [c for c in _cards_of_deck_reply(message, cards) if c["name"].lower() not in in_deck]
            )
    _show_consulted(history_spot, consulted, beside=not deck_rows)

    # Na geração rápida não há conversa: o formulário faz tudo.
    if submode == FLOW_QUICK:
        _run_pending_scroll()
        return

    user_input = _chat_controls("deck", messages)
    if not user_input:
        _run_pending_scroll()
        return

    _drop_unanswered(messages)
    history_before = list(messages)
    messages.append({"role": "user", "content": user_input})
    _render_question("deck", len(messages) - 1, user_input)
    _scroll_to_last_question("deck", messages)
    _run_pending_scroll()

    clear_last_warning()
    chat = chat_deckbuilder if submode == FLOW_CREATE else chat_deckbuilder_upgrade
    try:
        with st.spinner("Montando o próximo pacote..."):
            answer = chat(provider, user_input, history_before)
    except ProviderError as exc:
        st.error(str(exc))
        return
    warning = get_last_warning()
    if warning:
        answer = f"{answer}\n\n{warning}"

    messages.append({"role": "assistant", "content": answer})
    _ingest_assistant_deck_text(answer)
    _persist_messages("deck", CONV_DECK, messages)
    if not parse_decklist_text(answer).has_structured_list:
        with st.spinner("Preparando as cartas citadas..."):
            messages[-1]["cards"] = extract_card_names_from_answer(provider, answer)
        _persist_messages("deck", CONV_DECK, messages)
    _scroll_to_last_question("deck", messages)
    st.rerun()


def run_deckbuilder_mode(provider) -> None:
    state = st.session_state
    if not state.deckbuilder_messages:
        _bootstrap_deckbuilder_chat()
    # Conversas antigas / sessão sem lista: reconstrói a partir do chat.
    if not state.assembled_deck:
        state.assembled_deck = rebuild_from_messages(state.deckbuilder_messages) or []

    history_spot = render_conversations(CONV_DECK, "deck")
    assembled = state.assembled_deck
    if not assembled:
        _render_deck_chat(provider, [], history_spot)
        return

    count = total_cards(assembled)
    with st.container(key="az-alterna"):
        pane = st.segmented_control(
            "Mostrar",
            options=[PANE_CHAT, PANE_DECK],
            format_func=lambda p: f"Deck ({count})" if p == PANE_DECK else p,
            key="deck_pane",
            required=True,
            label_visibility="collapsed",
        )
    st.html(f"<style>{skins.two_panes_css(show_deck=pane == PANE_DECK)}</style>")
    with st.spinner("Buscando imagens e preços..."):
        sections = [
            (title, _priced_deck_rows(cards)[0]) for title, cards in group_by_section(assembled)
        ]
    deck_column, chat_column = st.columns([2.1, 1], gap="medium")
    with deck_column, st.container(key="az-deck"):
        render_deck(sections, assembled)
    with chat_column, st.container(key="az-conversa"):
        _render_deck_chat(provider, [r for _, rows in sections for r in rows], history_spot)


def _render_missing_key() -> None:
    st.html(blocks.empty("Falta a chave da IA", "Ela é necessária para responder e montar decks."))
    with st.container(horizontal=True, horizontal_alignment="center"):
        if st.button("Abrir Ajustes", type="primary"):
            _go_to(MODE_SETTINGS)


def main() -> None:
    # Antes de qualquer outra coisa: convidado não passa daqui.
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
        run_settings()
        return
    if not (state.app_ready and _session_settings_valid()):
        state.app_ready = False
        _render_missing_key()
        return

    provider, settings = resolve_provider()
    if mode == MODE_TABLE:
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

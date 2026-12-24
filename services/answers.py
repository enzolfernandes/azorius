"""O que o Juiz e os Decks fazem para responder, etapa por etapa.

Cada função devolve o trabalho que `services.generation` executa em segundo plano.
Módulo puro: sem Streamlit.
"""

from __future__ import annotations

from typing import Any

from .bracket_change import change_bracket
from .card_preview import format_brl_label
from .conversations import Conversation
from .deck_assembly import (
    AUTOPILOT_MARKER,
    BRACKET_MARKER,
    UPGRADE_MARKER,
    extract_entries_from_text,
    merge_entries,
)
from .deck_composition import PACKAGE_LABELS_PT
from .deck_engine import build_autopilot_deck
from .deck_upgrade import build_upgrade_brief
from .decklist_parse import (
    COMMANDER_SECTION,
    CUTS_SECTION,
    ENTRIES_SECTION,
    normalize_pasted_text,
    parse_decklist_text,
)
from .generation import Generation, GenerationError, Work
from . import i18n
from .i18n import t
from .ligamagic_prices import clear_last_warning, get_last_warning
from .llm_engine import (
    chat_deckbuilder,
    chat_deckbuilder_upgrade,
    extract_card_names_from_answer,
    extract_card_names_llm,
    introduce_autopilot_deck,
    rewrite_rules_query,
)
from .providers import AIProvider, ProviderError
from .research import plan_research, stream_answer
from .scryfall_api import fetch_card_data
from .table_judge import CARD_MENTION
from .vector_db import JUDGE_RULES, VectorDBError, query_rules

FLOW_CREATE, FLOW_IMPROVE = "create", "improve"
FLOW_AUTOPILOT, FLOW_UPGRADE, FLOW_BRACKET = "autopilot", "upgrade", "bracket"


# Cartas da conversa ----------------------------------------------------------


def _written_in() -> dict:
    """Marca a resposta com o idioma em que foi escrita; sem marca, é português."""
    language = i18n.current()
    return {} if language == i18n.DEFAULT else {"lang": language}


def mentioned_cards(text: str) -> list[str]:
    """Nomes de cartas citados como [[Nome da Carta]], sem repetir."""
    names: dict[str, str] = {}
    for name in CARD_MENTION.findall(text):
        if name.strip():
            names.setdefault(name.strip().lower(), name.strip())
    return list(names.values())


def slim_card(card: dict) -> dict:
    """Campos mínimos guardados na conversa."""
    return {
        "name": card.get("name", ""),
        "mana_cost": card.get("mana_cost", ""),
        "type_line": card.get("type_line", ""),
        "oracle_text": card.get("oracle_text", ""),
        "image_url": card.get("image_url"),
    }


def with_cards(history: list[dict], new_cards: list[dict]) -> list[dict]:
    """Histórico com as cartas novas na frente."""
    fresh: dict[str, dict] = {}
    for card in new_cards:
        if card.get("name"):
            fresh.setdefault(card["name"].lower(), slim_card(card))
    return [*fresh.values(), *(c for c in history if (c.get("name") or "").lower() not in fresh)]


def _find_cards(names: list[str], context: str) -> tuple[list[dict], list[str]]:
    found: dict[str, dict] = {}
    missing: list[str] = []
    for name in names:
        card = fetch_card_data(name, question=context)
        if card is None:
            missing.append(name)
        else:
            found.setdefault(card["name"].lower(), card)
    return list(found.values()), missing


# Juiz ------------------------------------------------------------------------


def judge(provider: AIProvider, collection: Any) -> Work:
    def work(progress: Generation, conversation: Conversation) -> None:
        *history, asked = conversation.messages
        question = asked["content"]
        notes: list[str] = []

        names = mentioned_cards(question)
        if not names:
            progress.step(t("Identificando as cartas..."))
            names = extract_card_names_llm(provider, question, history, warnings=notes)
        progress.step(t("Consultando as cartas..."))
        cards, missing = _find_cards(names, question)
        notes += [t("Carta não encontrada no Scryfall: {name}", name=name) for name in missing]
        notes += [
            t("Não consegui conferir as notas oficiais de {name}.", name=c["name"])
            for c in cards
            if c["rulings"] is None
        ]
        progress.step(t("Vendo o que a pergunta pede..."))
        research = plan_research(provider, question, history, warnings=notes)

        try:
            progress.step(t("Procurando nas regras oficiais..."))
            query = rewrite_rules_query(provider, question, history, cards, warnings=notes)
            rules = query_rules(collection, provider.embed, query, n_results=JUDGE_RULES)
            progress.step(
                t("O juiz está pesquisando. Pode demorar um pouco...")
                if research.needed
                else t("O juiz está analisando. Pode demorar um pouco...")
            )
            answer = ""
            for chunk in stream_answer(
                provider, cards, rules, question, history, missing, research, warnings=notes
            ):
                answer += chunk
                progress.doing = t("O juiz está escrevendo a explicação...")
                progress.show(answer)
        except (VectorDBError, ProviderError) as exc:
            progress.save(lambda c: setattr(c, "card_history", with_cards(c.card_history, cards)))
            raise GenerationError(str(exc)) from exc
        if not answer.strip():
            raise GenerationError(t("A IA devolveu uma resposta vazia."))

        reply = {
            "role": "assistant",
            "content": answer,
            "cards": [c["name"] for c in cards],
            **_written_in(),
        }
        if notes:
            reply["notes"] = notes

        def add_reply(saved: Conversation) -> None:
            saved.messages.append(reply)
            saved.card_history = with_cards(saved.card_history, cards)

        # Salva já: a busca de cartas abaixo pode demorar ou falhar.
        progress.save(add_reply)
        progress.step(t("Preparando as cartas citadas..."))
        cited = extract_card_names_from_answer(provider, answer)
        known = {c["name"].lower() for c in with_cards(conversation.card_history, cards)}
        found, _ = _find_cards([n for n in cited if n.lower() not in known], answer)
        found = [c for c in found if c["name"].lower() not in known]
        progress.save(
            lambda c: setattr(c, "card_history", with_cards(c.card_history, cards + found))
        )

    return work


MAX_RECOVERED_CARDS = 40


def recover_cards(provider: AIProvider) -> Work:
    """Refaz o histórico de cartas de uma conversa antiga, salva sem ele."""

    def work(progress: Generation, conversation: Conversation) -> None:
        progress.step(t("Procurando as cartas da conversa..."))
        text = "\n\n".join(str(m.get("content") or "") for m in conversation.messages)
        names = mentioned_cards(text) + extract_card_names_from_answer(provider, text)
        unique = list({name.lower(): name for name in reversed(names)}.values())[::-1]
        cards, _ = _find_cards(unique[:MAX_RECOVERED_CARDS], text[:500])
        progress.save(lambda c: setattr(c, "card_history", [slim_card(card) for card in cards]))

    return work


# Decks -----------------------------------------------------------------------


def deck(provider: AIProvider, request: dict) -> Work:
    """Trabalho de um pedido dos Decks; `request["flow"]` diz qual."""
    options = {key: value for key, value in request.items() if key != "flow"}
    return _DECK_FLOWS[request["flow"]](provider, **options)


def quick_question(commander: str, bracket: int, budget: float | None) -> str:
    limit = t("sem limite") if budget is None else t("até R$ {budget}", budget=f"{budget:.0f}")
    return f"{t(AUTOPILOT_MARKER)} {commander} · Bracket {bracket} · {limit}"


def upgrade_question(pasted: str, bracket: int, budget_note: str) -> str:
    limit = f", {budget_note}" if budget_note else ""
    return f"{t(UPGRADE_MARKER)} (Bracket {bracket}{limit}).\n\n{pasted}"


def bracket_question(pasted: str, target: int, budget: float | None) -> str:
    """Sem lista colada, o pedido vale para o deck da conversa."""
    limit = (
        t("sem limite de preço")
        if budget is None
        else t("até R$ {budget} em cartas novas", budget=f"{budget:.0f}")
    )
    if not pasted:
        return t("Levar este deck ao Bracket {target}, {limit}.", target=target, limit=limit)
    asked = t("{marker} para {target}, {limit}.", marker=t(BRACKET_MARKER), target=target, limit=limit)
    return f"{asked}\n\n{pasted}"


def _merged(current: list[dict], *texts: str) -> list[dict]:
    for text in texts:
        current = merge_entries(current, extract_entries_from_text(text))
    return current


def _autopilot(provider: AIProvider, *, commander: str, bracket: int, budget: float | None) -> Work:
    def work(progress: Generation, _conversation: Conversation) -> None:
        progress.step(t("Buscando cartas, escolhendo e consultando preços..."))
        result = build_autopilot_deck(commander, bracket, budget)
        if not result["ok"]:
            raise GenerationError(result["error"])
        name = result["commander"]["name"]
        progress.step(t("Escrevendo a apresentação..."))
        intro = introduce_autopilot_deck(
            provider, result["export"], commander_name=name, bracket=bracket, themes=result["themes"]
        )
        notes = "\n".join(f"- {note}" for note in result["notes"])
        answer = "\n\n".join(part for part in (intro, notes, result["export"]) if part)

        def finish(saved: Conversation) -> None:
            saved.messages[-1]["content"] = quick_question(name, bracket, budget)
            saved.messages.append({"role": "assistant", "content": answer, **_written_in()})
            saved.assembled_deck = _merged([], answer)

        progress.save(finish)

    return work


def _upgrade_notes(analysis: dict, warning: str | None) -> list[str]:
    """Resumo da auditoria que acompanha a resposta do assistente."""
    notes = [
        t(
            "{count} cartas reconhecidas, {total} no total.",
            count=analysis["total_cards"],
            total=format_brl_label(analysis["total_brl"]),
        )
    ]
    if analysis["missing"]:
        notes.append(
            t("Não encontradas no Scryfall: {names}.", names=", ".join(analysis["missing"]))
        )
    if analysis["unpriced"]:
        notes.append(t("Sem preço, fora do total: {names}.", names=", ".join(analysis["unpriced"])))
    if analysis["gaps"]:
        gaps = ", ".join(
            t(
                "{package} (faltam {deficit})",
                package=t(PACKAGE_LABELS_PT[g["package"]]),
                deficit=g["deficit"],
            )
            for g in analysis["gaps"]
        )
        notes.append(t("Abaixo do recomendado: {gaps}.", gaps=gaps))
    if warning:
        notes.append(warning)
    return notes


def _upgrade(
    provider: AIProvider, *, commander: str, bracket: int, budget_note: str, pasted: str
) -> Work:
    def work(progress: Generation, conversation: Conversation) -> None:
        clear_last_warning()
        progress.step(t("Conferindo a lista e os preços. Pode demorar..."))
        brief, analysis = build_upgrade_brief(
            pasted, commander_name=commander or None, bracket=bracket, budget_note=budget_note
        )
        if not analysis["entries"]:
            raise GenerationError(t("Nenhuma carta da lista foi reconhecida no Scryfall."))
        pasted_list = normalize_pasted_text(pasted, analysis["names"])
        progress.step(t("Escolhendo as trocas..."))
        prompt = (
            f"{brief}\n\n"
            "Com base na auditoria acima e na lista do jogador, inicie o Passo de upgrades "
            f"pelo pacote com maior déficit. Liste o que sai em `# {t(CUTS_SECTION)}` e o que "
            f"entra em `# {t(ENTRIES_SECTION)}`, no formato Nx Nome. Orçamento e preços só em R$."
        )
        try:
            answer = chat_deckbuilder_upgrade(provider, prompt, conversation.messages[:-1])
        except ProviderError as exc:
            raise GenerationError(str(exc)) from exc
        notes = _upgrade_notes(analysis, get_last_warning())
        answer = "\n".join(f"- {note}" for note in notes) + f"\n\n{answer}"

        def finish(saved: Conversation) -> None:
            saved.messages[-1]["content"] = upgrade_question(pasted_list, bracket, budget_note)
            saved.messages.append({"role": "assistant", "content": answer, **_written_in()})
            # A lista colada substitui o deck atual; cortes e entradas valem sobre ela.
            saved.assembled_deck = _merged([], pasted_list, answer)

        progress.save(finish)

    return work


def _bracket(
    _provider: AIProvider,
    *,
    target: int,
    commander: str,
    pasted: str,
    current: str,
    budget: float | None,
) -> Work:
    """`current` é o deck da conversa; `pasted`, a lista colada quando não há um."""

    def work(progress: Generation, _conversation: Conversation) -> None:
        progress.step(t("Conferindo a lista e escolhendo as trocas. Pode demorar..."))
        result = change_bracket(pasted or current, target, commander_name=commander, budget=budget)
        if not result["ok"]:
            raise GenerationError(result["error"])
        pasted_list = ""
        if pasted:
            pasted_list = normalize_pasted_text(pasted, result["names"])
            if commander:
                # Por último, para valer a seção mesmo se a carta já veio na lista.
                leaders = "\n".join(f"1x {name}" for name in result["commanders"])
                pasted_list += f"\n\n# {t(COMMANDER_SECTION)}\n{leaders}"

        def finish(saved: Conversation) -> None:
            saved.messages[-1]["content"] = bracket_question(pasted_list, target, budget)
            saved.messages.append({"role": "assistant", "content": result["answer"], **_written_in()})
            saved.assembled_deck = _merged(saved.assembled_deck, pasted_list, result["answer"])

        progress.save(finish)

    return work


def _chat(reply_to) -> Any:
    def make(provider: AIProvider) -> Work:
        def work(progress: Generation, conversation: Conversation) -> None:
            *history, asked = conversation.messages
            clear_last_warning()
            progress.step(t("Montando o próximo pacote..."))
            try:
                answer = reply_to(provider, asked["content"], history)
            except ProviderError as exc:
                raise GenerationError(str(exc)) from exc
            warning = get_last_warning()
            if warning:
                answer = f"{answer}\n\n{warning}"

            def finish(saved: Conversation) -> None:
                saved.messages.append({"role": "assistant", "content": answer, **_written_in()})
                saved.assembled_deck = _merged(saved.assembled_deck, answer)

            progress.save(finish)
            if not parse_decklist_text(answer).has_structured_list:
                progress.step(t("Preparando as cartas citadas..."))
                cited = extract_card_names_from_answer(provider, answer)
                progress.save(lambda saved: saved.messages[-1].update(cards=cited))

        return work

    return make


_DECK_FLOWS = {
    FLOW_CREATE: _chat(chat_deckbuilder),
    FLOW_IMPROVE: _chat(chat_deckbuilder_upgrade),
    FLOW_AUTOPILOT: _autopilot,
    FLOW_UPGRADE: _upgrade,
    FLOW_BRACKET: _bracket,
}

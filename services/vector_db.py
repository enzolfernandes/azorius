"""Ingestão e consulta das Regras Abrangentes no ChromaDB.

Módulo puro: sem Streamlit. A dependência de embeddings é injetada como uma
função `embed_fn: list[str] -> list[list[float]]` (na prática, o método
`embed` de um `AIProvider`). Assim este módulo não conhece Gemini nem OpenAI —
apenas "algo que transforma textos em vetores" — e pode ser testado com um
embed_fn falso.
"""

import re
from collections.abc import Callable
from pathlib import Path

import chromadb

from .config import CHROMA_DIR, RULES_FILE
from .i18n import t
from .rules_setup import RulesDownloadError, ensure_rules_file

COLLECTION_NAME = "mtg_comprehensive_rules"

# Uma regra numerada no nível "100.1." inicia um novo chunk; sub-regras com
# letra ("100.1a") permanecem no mesmo chunk da regra-mãe, que é o que o juiz
# recebe. A busca, porém, é feita por sub-regra (ver `search_pieces`).
RULE_START_PATTERN = re.compile(r"^(\d{3}\.\d+)\.\s")
# Títulos de seção ("6. Spells, Abilities, and Effects", "601. Casting Spells").
SECTION_TITLE_PATTERN = re.compile(r"^\d(?:\d{2})?\.\s+(.*)$")
PIECE_START_PATTERN = re.compile(r"^(\d{3}\.\d+[a-z]?)\.?\s")

EmbedFn = Callable[[list[str]], list[list[float]]]

# Alinhado ao lote de embedding dos providers (100): cada lote embedado é
# gravado imediatamente no Chroma, então falhas de cota não perdem progresso.
ADD_BATCH_SIZE = 100
# Trechos de regra entregues ao juiz em cada pergunta.
JUDGE_RULES = 8


class VectorDBError(Exception):
    """Falha na ingestão ou consulta do banco vetorial."""


def parse_rules_chunks(rules_text: str) -> list[dict]:
    """Divide o texto das Comprehensive Rules em chunks semânticos.

    Cada chunk corresponde a uma regra numerada (ex.: 601.2) junto com todas
    as suas sub-regras (601.2a, 601.2b...). Retorna dicts:
        {"rule_number": "601.2", "title": "Casting Spells",
         "text": "601.2. To cast a spell..."}
    """
    chunks: list[dict] = []
    current_number: str | None = None
    current_lines: list[str] = []
    title = ""

    def flush() -> None:
        nonlocal current_number, current_lines
        if current_number and current_lines:
            chunks.append(
                {
                    "rule_number": current_number,
                    "title": title,
                    "text": "\n".join(current_lines).strip(),
                }
            )
        current_number = None
        current_lines = []

    for line in rules_text.splitlines():
        stripped = line.strip()

        # O arquivo termina com Glossário e Créditos, que não são regras
        # numeradas; encerramos a ingestão ao chegar lá.
        if stripped == "Glossary" and chunks:
            break

        match = RULE_START_PATTERN.match(stripped)
        if match:
            flush()
            current_number = match.group(1)
            current_lines = [stripped]
        elif section := SECTION_TITLE_PATTERN.match(stripped):
            flush()
            title = section.group(1)
        elif current_number and stripped:
            # Sub-regras e exemplos. Linhas em branco não encerram o chunk.
            current_lines.append(stripped)

    flush()
    return chunks


def search_pieces(chunk: dict) -> dict[str, str]:
    """Divide uma regra em {número: texto}, um item por sub-regra.

    O modelo local de embeddings lê só 256 tokens: indexada inteira, uma regra
    longa como a 704.5 (ações baseadas no estado) só seria achada pelo começo.
    """
    pieces: dict[str, str] = {}
    current = chunk["rule_number"]
    for line in chunk["text"].split("\n"):
        match = PIECE_START_PATTERN.match(line)
        # Um exemplo pode começar citando outra regra; só vale sub-regra desta.
        if match and match.group(1).rstrip("abcdefghijklmnopqrstuvwxyz") == chunk["rule_number"]:
            current = match.group(1)
        pieces[current] = f"{pieces[current]}\n{line}" if current in pieces else line
    return pieces


def rule_texts(rules_text: str) -> dict[str, str]:
    """Texto oficial por número, para consulta: "601.2" traz a regra inteira,
    "601.2a" só a sub-regra."""
    texts: dict[str, str] = {}
    for chunk in parse_rules_chunks(rules_text):
        texts.update(search_pieces(chunk))
        texts[chunk["rule_number"]] = chunk["text"]
    return texts


def initialize_db(
    embed_fn: EmbedFn,
    rules_path: Path = RULES_FILE,
    persist_dir: Path = CHROMA_DIR,
) -> chromadb.Collection:
    """Abre (ou cria) a coleção persistente de regras.

    Sincroniza com o arquivo: só regras novas ou com texto alterado são
    embedadas, e as que sumiram do documento são apagadas. Cada lote é gravado
    na hora, então uma falha no meio (ex.: cota de API) não perde o progresso.
    """
    client = chromadb.PersistentClient(path=str(persist_dir))
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
    )

    try:
        ensure_rules_file(rules_path)
    except RulesDownloadError as exc:
        if collection.count() > 0:
            return collection
        raise VectorDBError(
            t(
                "Arquivo de regras não encontrado em {path} e o download "
                "automático falhou: {error}. Execute 'python scripts/setup_rules.py' "
                "ou baixe o .txt em https://magic.wizards.com/en/rules.",
                path=rules_path,
                error=exc,
            )
        ) from exc

    rules_text = rules_path.read_text(encoding="utf-8")
    chunks = parse_rules_chunks(rules_text)
    if not chunks:
        raise VectorDBError(t("Nenhuma regra encontrada no arquivo: formato inesperado."))

    wanted = {
        piece_id: (text, {"rule_number": chunk["rule_number"], "title": chunk["title"]})
        for chunk in chunks
        for piece_id, text in search_pieces(chunk).items()
    }
    # Índices antigos, com a regra inteira por item, não têm "title" e são refeitos.
    stored = collection.get(include=["documents", "metadatas"])
    existing = {
        piece_id: (text, dict(meta or {}))
        for piece_id, text, meta in zip(
            stored["ids"], stored["documents"] or [], stored["metadatas"] or []
        )
    }
    pending = [piece_id for piece_id in wanted if existing.get(piece_id) != wanted[piece_id]]

    for start in range(0, len(pending), ADD_BATCH_SIZE):
        batch = pending[start : start + ADD_BATCH_SIZE]
        texts = [wanted[piece_id][0] for piece_id in batch]
        metas = [wanted[piece_id][1] for piece_id in batch]
        try:
            # O título da seção dá contexto a sub-regras curtas.
            embeddings = embed_fn([f"{m['title']}: {text}" for text, m in zip(texts, metas)])
        except Exception as exc:
            raise VectorDBError(
                t("Falha ao gerar embeddings das regras: {error}", error=exc)
            ) from exc
        collection.upsert(ids=batch, documents=texts, embeddings=embeddings, metadatas=metas)

    removed = sorted(existing.keys() - wanted.keys())
    for start in range(0, len(removed), ADD_BATCH_SIZE):
        collection.delete(ids=removed[start : start + ADD_BATCH_SIZE])

    return collection


def query_rules(
    collection: chromadb.Collection,
    embed_fn: EmbedFn,
    question: str,
    n_results: int = 5,
) -> list[dict]:
    """Retorna as regras mais similares à pergunta, da melhor para a pior.

    A busca é por sub-regra, mas cada regra conta uma vez e volta inteira:
    {"rule_number": str, "text": str}.
    """
    try:
        question_embedding = embed_fn([question])[0]
        total = collection.count()
        limit = min(n_results * 4, total)
        rules: list[str] = []
        while limit:
            found = collection.query(
                query_embeddings=[question_embedding], n_results=limit, include=["metadatas"]
            )
            rules = list(dict.fromkeys(m["rule_number"] for m in found["metadatas"][0]))
            if len(rules) >= n_results or limit == total:
                break
            limit = min(limit * 2, total)
        rules = rules[:n_results]
        if not rules:
            return []
        stored = collection.get(
            where={"rule_number": {"$in": rules}}, include=["documents", "metadatas"]
        )
    except Exception as exc:
        raise VectorDBError(t("Falha na consulta ao banco vetorial: {error}", error=exc)) from exc

    texts: dict[str, list[str]] = {}
    # A ordem dos números ("601.2", "601.2a", "601.2b") é a do documento.
    for _id, text, meta in sorted(
        zip(stored["ids"], stored["documents"], stored["metadatas"]), key=lambda x: x[0]
    ):
        texts.setdefault(meta["rule_number"], []).append(text)
    return [{"rule_number": rule, "text": "\n".join(texts[rule])} for rule in rules]

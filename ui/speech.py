"""Botão Ouvir: a resposta lida pela voz do próprio aparelho.

Módulo puro: prepara o texto falado, o botão e o script que lê. Nada sai do
aparelho por causa da leitura e ela não gasta créditos.
"""

from __future__ import annotations

import html
import re
import unicodedata

from services import i18n
from services.card_preview import WEB_LINK
from services.i18n import EN, PT, every, t
from services.mana_symbols import MANA_SYMBOL_RE
from services.research import SOURCES_HEADER

# Por idioma da resposta, não da tela: uma conversa antiga continua no idioma dela.
_SYMBOL_WORDS = {
    PT: {
        "W": "branco", "U": "azul", "B": "preto", "R": "vermelho", "G": "verde", "C": "incolor",
        "S": "neve", "P": "phyrexiano", "T": "virar", "Q": "desvirar", "E": "energia",
    },
    EN: {
        "W": "white", "U": "blue", "B": "black", "R": "red", "G": "green", "C": "colorless",
        "S": "snow", "P": "Phyrexian", "T": "tap", "Q": "untap", "E": "energy",
    },
}
_OR = {PT: " ou ", EN: " or "}
_SOURCES = re.compile("|".join(re.escape(header) for header in every(SOURCES_HEADER)))
_MARKS = re.compile(r"\*\*|__|`|\[\[|\]\]")
_LINE_START = re.compile(r"^\s*(?:#{1,6}\s+|[-*•]\s+|>\s+)")
_SENTENCE_END = re.compile(r"(?<=[.!?;:])\s+(?=\S)")


def spoken(text: str, language: str | None = None) -> str:
    """Texto como deve ser dito, uma frase por linha. `language`: o idioma do texto."""
    language = i18n.valid(language) or PT
    words = _SYMBOL_WORDS[language]

    def symbol(match: re.Match[str]) -> str:
        parts = match.group(1).upper().split("/")
        return f" {_OR[language].join(words.get(part, part) for part in parts)}, "

    phrases: list[str] = []
    # A lista de fontes é para tocar, não para ouvir.
    for line in WEB_LINK.sub(r"\1", _SOURCES.split(text or "", maxsplit=1)[0]).splitlines():
        line = _MARKS.sub("", _LINE_START.sub("", line))
        line = re.sub(r"^\s*(\d+)\.\s+", r"\1, ", line)
        line = MANA_SYMBOL_RE.sub(symbol, line)
        line = re.sub(r"\s*(?://|\||→)\s*", ", ", line)
        # Emojis e afins seriam lidos pelo nome.
        line = "".join(c for c in line if unicodedata.category(c) not in ("So", "Cf", "Mn"))
        line = re.sub(r"\s+", " ", line)
        line = re.sub(r"(?: ?,)+ ?(?=[.;:!?)]|$)", "", line)
        line = re.sub(r" (?=[,.;:!?)])", "", line).strip(" ,")
        # Frases curtas: alguns navegadores calam no meio de um trecho longo.
        phrases += [p for p in _SENTENCE_END.split(line) if any(c.isalnum() for c in p)]
    return "\n".join(phrases)


def button(text: str, more: str = "", *, language: str | None = None) -> str:
    """Botão que lê `text`; `more` só é lido se a explicação ao lado estiver aberta.

    `language` é o idioma em que o texto foi escrito (sem ele, português): escolhe a
    voz. As palavras do botão seguem o idioma da tela.
    """
    language = i18n.valid(language) or PT
    say = spoken(text, language)
    if not say:
        return ""
    extra = f' data-more="{html.escape(spoken(more, language), quote=True)}"' if more else ""
    labels = (
        f'data-voice="{i18n.html_code(language)}" data-listen="{html.escape(t("Ouvir"), quote=True)}" '
        f'data-stop="{html.escape(t("Parar"), quote=True)}" '
        f'data-failed="{html.escape(t("Sem voz neste aparelho"), quote=True)}"'
    )
    return (
        f'<button type="button" class="az-speak" data-say="{html.escape(say, quote=True)}"{extra} '
        f"{labels}>{html.escape(t('Ouvir'))}</button>"
    )


# Um só ouvinte para a página toda: as respostas são redesenhadas e os botões trocam,
# por isso as palavras e a voz de cada botão vêm nele mesmo (data-*).
# A voz não é escolhida aqui: o Brave embaralha a lista de vozes, e o idioma basta.
SCRIPT = """<script>(()=>{
if(window.azSpeech)return;window.azSpeech=true;
const synth=window.speechSynthesis;let current=null,run=0,queue=[];
const id=b=>b.dataset.say+'\\n'+(b.dataset.more||'');
const paint=failed=>document.querySelectorAll('.az-speak').forEach(b=>{
  const mine=id(b)===(failed||current);
  b.textContent=!mine?b.dataset.listen:failed?b.dataset.failed:b.dataset.stop;
  b.classList.toggle('on',mine&&!failed)});
const stop=failed=>{run++;current=null;queue=[];if(synth&&(synth.speaking||synth.pending))synth.cancel();paint(failed)};
const start=b=>{
  if(current!==null)stop();
  const key=id(b);
  if(!synth)return paint(key);
  const closed=b.parentElement.querySelector('details.az-more:not([open])');
  const text=b.dataset.more&&!closed?id(b):b.dataset.say;
  const mine=++run;let started=false;current=key;
  queue=text.split('\\n').filter(Boolean).map(line=>{
    const u=new SpeechSynthesisUtterance(line);u.lang=b.dataset.voice;
    u.onstart=()=>{if(mine!==run)return;started=true;
      [...document.querySelectorAll('.az-speak')].some(x=>id(x)===key)?paint():stop()};
    u.onerror=()=>{if(mine===run)stop(started?null:key)};
    return u});
  queue[queue.length-1].onend=()=>{if(mine===run)stop()};
  queue.forEach(u=>synth.speak(u));paint();
  setTimeout(()=>{if(mine===run&&!started)stop(key)},6000)};
// Na captura: ao gravar, o Streamlit tira o microfone da tela antes de o clique subir.
document.addEventListener('click',e=>{
  const b=e.target.closest&&e.target.closest('.az-speak');
  if(b)id(b)===current?stop():start(b);
  else if(current!==null&&e.target.closest&&e.target.closest('[data-testid=stChatInput] button'))stop()},true);
addEventListener('pagehide',()=>{if(synth)synth.cancel()});
})()</script>"""

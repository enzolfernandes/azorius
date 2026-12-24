"""Os três visuais do Azorius: cores, fontes e ornamentos.

Módulo puro: monta CSS. Todos usam a mesma marcação (`ui/blocks.py`); o que muda
é só o estilo. O logo e os arcos são desenhos próprios.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from services.i18n import mark

LIGHT, DARK, AUTO = "claro", "escuro", "auto"
# Em português; quem mostra chama `t()`.
MODE_LABELS = {LIGHT: mark("Claro"), DARK: mark("Escuro"), AUTO: mark("Igual ao aparelho")}

# Ordem das cores em cada paleta.
_TOKENS = (
    "bg", "panel", "mine", "ink", "muted", "line", "accent", "on-accent", "link", "bar", "on-bar"
)


@dataclass(frozen=True)
class Skin:
    label: str
    description: str
    default_mode: str
    light: tuple[str, ...]
    dark: tuple[str, ...]
    font_url: str
    font: str
    title_font: str
    css: str
    # Decks em pilhas de imagens, em vez de lista com preços.
    deck_as_images: bool = False


def _mask(width: int, height: int, body: str, origin: str = "0 0") -> str:
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
        f"viewBox='{origin} {width} {height}'><g fill='none' stroke='#000'>{body}</g></svg>"
    )
    return f'url("data:image/svg+xml,{quote(svg)}")'


# O símbolo da guilda em traço mínimo: triângulo aberto por um círculo, com um olho
# (anel e pupila) no centro. `ui/icon.png`, o ícone da aba, da bandeja e do atalho, é
# o mesmo desenho em branco sobre azul.
_MARK_CORNERS = (
    "<path fill='#000' stroke='none' d='M32.0 2.0L43.5 21.7A19.2 19.2 0 0 0 20.5 21.7Z"
    "M62.5 54.8L39.7 54.8A19.2 19.2 0 0 0 51.0 35.0Z"
    "M1.5 54.8L12.9 35.0A19.2 19.2 0 0 0 24.3 54.8Z'/>"
)
_MARK = _mask(
    64,
    57,
    _MARK_CORNERS
    + "<circle cx='32' cy='37.2' r='11.5' stroke-width='5'/>"
    + "<circle cx='32' cy='37.2' r='4' fill='#000' stroke='none'/>",
)

# O mascote é o mesmo símbolo com vida: as três pontas giram em volta do anel, que é o
# olho. Aqui só as pontas, num quadrado centrado no anel, onde cabe a volta inteira.
_MASCOT_BODY = _mask(72, 72, _MARK_CORNERS, origin="-4 1.2")

# O olho é desenhado em CSS (anel de borda, pupila de fundo) para piscar e olhar em volta.
# `--s` é o lado do quadrado; o desenho ocupa os 3/4 de cima, como o símbolo parado.
MASCOT_CSS = """
:is(.az-mascot,[data-testid=stSpinnerIcon]){--s:34px;position:relative;display:inline-block;flex:none;box-sizing:border-box;width:var(--s)!important;height:var(--s)!important;margin:0 0 calc(var(--s)*-.22);padding:0;border:0!important;border-radius:0!important;background:none!important;color:var(--link);animation:none!important}
:is(.az-mascot,[data-testid=stSpinnerIcon])::before{content:"";position:absolute;inset:0;background:currentColor;-webkit-mask:var(--mascot) center/contain no-repeat;mask:var(--mascot) center/contain no-repeat}
:is(.az-mascot,[data-testid=stSpinnerIcon])::after{content:"";position:absolute;inset:30.56%;box-sizing:border-box;border:calc(var(--s)*.0694) solid;border-radius:50%;background:radial-gradient(closest-side,currentColor calc(100% - .75px),transparent) 50% 50%/44.4% 44.4% no-repeat;animation:az-blink 4.6s infinite}
:is(.az-mascot.spins,[data-testid=stSpinnerIcon])::before{animation:az-spin 2.7s linear infinite}
:is(.az-mascot.spins,[data-testid=stSpinnerIcon])::after{animation-duration:2.9s}
span:has(>[data-testid=stSpinnerIcon]){width:auto;height:auto}button [data-testid=stSpinnerIcon]{--s:24px}
.az-mascot.thinks::before{animation:az-ponder 1.5s cubic-bezier(.6,0,.2,1) infinite}
.az-mascot:is(.thinks,.looks)::after{animation:az-blink 3.7s infinite,az-look 5.2s ease-in-out infinite}
@keyframes az-spin{to{transform:rotate(1turn)}}
@keyframes az-ponder{0%{transform:rotate(0)}55%,100%{transform:rotate(120deg)}}
@keyframes az-blink{0%,91%,100%{transform:none}95%{transform:scaleY(.12)}}
@keyframes az-look{0%,12%,88%,100%{background-position:50% 50%}22%,38%{background-position:8% 40%}50%,66%{background-position:92% 40%}76%{background-position:50% 8%}}
@media(prefers-reduced-motion:reduce){:is(.az-mascot,[data-testid=stSpinnerIcon])::before{animation:none!important}}
"""

_ARCHES = _mask(
    36,
    30,
    "<path stroke-width='1.6' d='M4 30V16a14 14 0 0 1 28 0V30M10 30V17a8 8 0 0 1 16 0V30"
    "M0 30V2M36 30V2'/>",
)

_FAIXA_CSS = """
.az-verdict-top{background:var(--accent);color:var(--on-accent);border-radius:14px}
.az-head{position:relative;overflow:hidden;background:var(--accent);color:var(--on-accent);border-radius:14px;padding:16px}
.az-head::after{content:"";position:absolute;right:14px;top:14px;bottom:14px;width:min(170px,38%);background:currentColor;opacity:.13;-webkit-mask:var(--mark) center/contain no-repeat;mask:var(--mark) center/contain no-repeat}
.az-head>*{position:relative;z-index:1}
.az-list h4{border-bottom:2px solid var(--accent)}
"""

_FUNDO_CSS = """
.stApp::before{content:"";position:fixed;top:96px;left:50%;width:min(520px,84vw);aspect-ratio:64/57;transform:translateX(-50%);background:var(--link);opacity:.1;-webkit-mask:var(--mark) center/contain no-repeat;mask:var(--mark) center/contain no-repeat;pointer-events:none}
.az-verdict-top{background:var(--accent);color:var(--on-accent);border-radius:18px}
.az-list h4{border-bottom:1px solid var(--line)}
"""

_DECRETO_CSS = """
:root{--history-top:100px}
.block-container::before{content:"";display:block;height:30px;margin:0 calc(var(--scroll) - var(--edge)) 16px calc(0px - var(--left));background:var(--accent);-webkit-mask:var(--arches) 50% 0 repeat-x;mask:var(--arches) 50% 0 repeat-x}
.az-verdict-top{border:1.5px solid var(--accent);outline:1.5px solid var(--accent);outline-offset:-6px;padding:20px 18px;background:radial-gradient(circle at 0 0,var(--accent) 11px,transparent 11.5px),radial-gradient(circle at 100% 0,var(--accent) 11px,transparent 11.5px),radial-gradient(circle at 0 100%,var(--accent) 11px,transparent 11.5px),radial-gradient(circle at 100% 100%,var(--accent) 11px,transparent 11.5px)}
.az-verdict-top b{color:var(--link);font-size:54px;font-weight:400}
.az-head h1,.az-list h4{font-weight:400;color:var(--link)}
.az-list h4{font-family:var(--title-font);font-size:19px;border-bottom:1.5px solid var(--accent)}
.az-list h4 span{font-family:var(--font)}
.az-brand{font:400 27px/1 var(--title-font)}
.az-curve i{border-radius:9px 9px 0 0}
@media(max-width:640px){
.st-key-az-topo{top:auto!important;bottom:0;padding:4px 8px calc(6px + env(safe-area-inset-bottom))!important}
.st-key-az-entrada{bottom:calc(44px + env(safe-area-inset-bottom))!important}
.block-container{padding-top:0!important;padding-bottom:190px!important}
}
@media(min-width:641px){.block-container{padding-top:54px!important}}
"""

# Nomes das três colunas do Senado Azorius. As chaves ficam como nasceram, porque é
# por elas que o visual escolhido está salvo.
SKINS: dict[str, Skin] = {
    "faixa": Skin(
        label="Sova",
        description=mark("Coluna dos juízes. Barra azul e deck em lista com preços."),
        default_mode=AUTO,
        light=("#FFFFFF", "#EDF3FC", "#CFE1FA", "#10203A", "#4A5C7A", "#C9D8EE",
               "#0B5FD0", "#FFFFFF", "#0B5FD0", "#0B5FD0", "#FFFFFF"),
        dark=("#0C1A30", "#162A49", "#24477C", "#EAF1FC", "#A9BCDA", "#2B4570",
              "#0B5FD0", "#FFFFFF", "#8DBCFA", "#0B5FD0", "#FFFFFF"),
        font_url="Schibsted+Grotesk:wght@400;500;600;700;800",
        font='"Schibsted Grotesk"',
        title_font='"Schibsted Grotesk"',
        css=_FAIXA_CSS,
    ),
    "fundo": Skin(
        label="Lyev",
        description=mark("Coluna da guarda. Azul na tela toda e deck em pilhas de cartas."),
        default_mode=DARK,
        light=("#D3E4FB", "#F3F8FF", "#A9CBF7", "#0A2A66", "#38558F", "#9DBCE8",
               "#0A2A66", "#FFFFFF", "#1246A0", "#D3E4FB", "#0A2A66"),
        dark=("#0A2A66", "#143A82", "#2C5FBE", "#FFFFFF", "#C2D6F7", "#3C66B4",
              "#FFFFFF", "#0A2A66", "#A9CEFF", "#0A2A66", "#FFFFFF"),
        font_url="Figtree:wght@400;500;600;700;800",
        font='"Figtree"',
        title_font='"Figtree"',
        css=_FUNDO_CSS,
        deck_as_images=True,
    ),
    "decreto": Skin(
        label="Jelenn",
        description=mark("Coluna dos legisladores. Resposta em moldura, arcos no topo e menu embaixo no celular."),
        default_mode=LIGHT,
        light=("#FFFFFF", "#F1F5FB", "#D8E5FA", "#13244A", "#4A5B82", "#B9C9E8",
               "#1746A2", "#FFFFFF", "#1746A2", "#FFFFFF", "#1746A2"),
        dark=("#0B1B3D", "#13294F", "#274A85", "#EAF0FC", "#B4C4E4", "#36528A",
              "#8FB4F2", "#0B1B3D", "#A9C8FA", "#0B1B3D", "#A9C8FA"),
        font_url="Alegreya+Sans:wght@400;500;700;800&family=Marcellus",
        font='"Alegreya Sans"',
        title_font='"Marcellus"',
        css=_DECRETO_CSS,
    ),
}
DEFAULT_SKIN = "faixa"

# A tela vai de borda a borda: `--left` cresce quando a coluna de cartas está à esquerda.
# Elementos fixos ou vazios saem do fluxo: cada um deixaria um vão de 16 px no topo.
# `--scroll` é a barra de rolagem do Streamlit (10 px com mouse), que os elementos fixos ignoram.
_BASE_CSS = """
:root{--edge:16px;--left:var(--edge);--scroll:0px}
@media(hover:hover) and (pointer:fine){:root{--scroll:10px}}
html,body,.stApp{background:var(--bg);color:var(--ink)}[data-testid=stAppViewContainer]{background:transparent}
.stApp,.stApp button,.stApp input,.stApp textarea,[data-testid=stPopoverBody],[data-testid=stPopoverBody] button,[role=option],[data-testid=stMarkdownContainer]{font-family:var(--font),system-ui,sans-serif}
[data-testid=stMain]{scrollbar-gutter:stable}
[data-testid=stHeader],[data-testid=stSidebar],[data-testid=stSidebarCollapsedControl]{display:none!important}
.block-container{max-width:none!important;padding:70px calc(var(--edge) - var(--scroll)) 130px var(--left)!important}
:is([data-testid=stLayoutWrapper],[data-testid=stElementContainer]):has(>:is(.st-key-az-topo,.st-key-az-sala),.st-key-az-gaveta,>.st-key-az-acoes>:only-child,>.stHtml>script:only-child){position:absolute}
[data-testid=stMarkdownContainer],.stApp label p,.stApp h1,.stApp h2,.stApp h3{color:var(--ink)}
.stApp h1,.stApp h2,.stApp h3{font-family:var(--title-font),system-ui,sans-serif;line-height:1.15}
.stApp h2{font-size:26px;padding:4px 0 2px}.stApp h3{font-size:20px}
.stApp a{color:var(--link)}
[data-testid=stCaptionContainer],[data-testid=stCaptionContainer] p{color:var(--muted)!important;opacity:1;font-family:var(--font),system-ui,sans-serif;font-size:15px}
button [data-testid=stMarkdownContainer],button p,a[kind] [data-testid=stMarkdownContainer]{color:inherit}
button:focus-visible,summary:focus-visible{outline:3px solid var(--link)!important;outline-offset:2px}

.st-key-az-topo{position:fixed;top:0;left:0;right:0;z-index:999980;width:auto!important;flex-wrap:nowrap!important;gap:8px;padding:8px var(--edge)!important;background:var(--bar)}
.az-brand{display:flex;align-items:center;gap:9px;color:var(--on-bar);font-weight:800;font-size:20px;line-height:1.1}
.az-brand .az-mascot{--s:35px;color:inherit}.az-brand .az-mascot::after{animation-duration:7s}
@media(max-width:640px){.st-key-az-topo .az-brand{font-size:0;gap:0}}
.az-left{display:flex;align-items:center;gap:6px}
.az-menu{all:unset;cursor:pointer;box-sizing:border-box;width:40px;height:38px;margin-left:-10px;flex:none;display:grid;place-items:center;border-radius:10px;color:var(--on-bar)}
.az-menu::before{content:"";width:20px;height:2px;border-radius:2px;background:currentColor;box-shadow:0 -6px currentColor,0 6px currentColor}
.az-menu:hover{background:color-mix(in srgb,currentColor 16%,transparent)}.az-menu:focus-visible{outline:3px solid var(--on-bar);outline-offset:-3px}
.az-veil{display:none;position:fixed;inset:0;background:rgba(3,12,34,.6)}html.az-open .az-veil{display:block}
.st-key-az-gaveta{position:fixed;inset:0 auto 0 0;z-index:999990;box-sizing:border-box;width:min(310px,86vw)!important;height:100dvh;overflow-y:auto;flex-wrap:nowrap!important;gap:2px!important;padding:14px 12px calc(14px + env(safe-area-inset-bottom))!important;background:var(--bg);border-right:1px solid var(--line);scrollbar-width:thin;scrollbar-color:var(--line) transparent;transform:translateX(-100%);visibility:hidden;transition:transform .18s ease-out,visibility .18s}
html.az-open .st-key-az-gaveta{transform:none;visibility:visible}
.st-key-az-gaveta>*{flex:none}.st-key-az-gaveta .st-key-az-nova{margin-bottom:8px}
.st-key-az-gaveta [data-testid=stCaptionContainer] p{font-size:13.5px;font-weight:600;padding:12px 10px 4px}
.st-key-az-gaveta button[kind=tertiary]{color:var(--ink)!important}
.st-key-az-gaveta [class*=st-key-az_abrir_] button,.st-key-az-gaveta [class*=st-key-az_abrir_] button :is(div,span){justify-content:flex-start;text-align:left}
.st-key-az-gaveta [data-testid=stMenuButtonButton]{width:38px;padding:0;justify-content:center}
[data-testid=stMenuButtonButton] [data-testid=stMarkdownContainer]{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}[data-testid=stMenuButtonButton] div[aria-hidden=true]{display:none}
[data-testid=stMenuButtonBody] [role=menu]{background:var(--bg)!important;border:1px solid var(--line)}[data-testid=stMenuButtonBody] [role=menuitem]{color:var(--ink)}[data-testid=stMenuButtonBody] [role=menuitem]:is(:hover,[data-focused=true]){background:var(--mine)}
[data-testid=stTextInputIcon]{color:var(--muted)}
.st-key-az-gaveta [class*=st-key-az-conversa-],.st-key-az-gaveta [class*=st-key-az-atual-]{flex-wrap:nowrap!important;border-radius:10px;padding:0 2px 0 10px}
.st-key-az-gaveta [class*=st-key-az-conversa-]:hover{background:var(--panel)}.st-key-az-gaveta [class*=st-key-az-atual-]{background:var(--mine)}
.st-key-az-apagar [data-testid=stText],.st-key-az-apagar [data-testid=stText] *{font-family:var(--font),system-ui,sans-serif!important;color:var(--ink)!important}.st-key-az-apagar{border:1px solid var(--line);border-radius:10px;padding:10px 12px!important;gap:8px!important}
.st-key-az-topo [role=radiogroup] button[role=radio]{border-color:transparent!important;background:transparent!important;color:var(--on-bar)!important;padding:0 11px!important;min-height:38px}
.st-key-az-topo button[role=radio] *{color:inherit!important;font-size:15px;font-weight:600}
.st-key-az-topo [role=radiogroup] button[role=radio][aria-checked=true]{background:var(--on-bar)!important;color:var(--bar)!important;border-radius:10px!important}

button[kind=primary],button[kind=primaryFormSubmit],.stApp a[kind=primary]{background:var(--accent)!important;border-color:var(--accent)!important;color:var(--on-accent)!important}
button[kind=secondary],button[kind=secondaryFormSubmit],.stApp a[kind=secondary],[data-testid=stPopoverButton]{background:transparent!important;border:1px solid var(--line)!important;color:var(--ink)!important}
button:is([kind=secondary],[kind=secondaryFormSubmit],[data-testid=stPopoverButton]):hover{border-color:var(--link)!important}
button[kind=tertiary]{color:var(--link)!important}
[role=radiogroup] button[role=radio]{padding-left:clamp(8px,2.8vw,16px);padding-right:clamp(8px,2.8vw,16px);background:transparent!important;color:var(--ink)!important;border-color:var(--line)!important}
[role=radiogroup] button[role=radio][aria-checked=true]{background:var(--mine)!important;border-color:var(--link)!important}
[data-testid=stPopoverBody],[data-testid=stSelectboxVirtualDropdown],[role=listbox]{background:var(--bg)!important;color:var(--ink)!important;border-color:var(--line)}
[data-testid=stPopoverBody]{border:1px solid var(--line)}[data-testid=stPopoverBody] .stHorizontalBlock{flex-wrap:nowrap}
[role=option]{background:var(--bg)!important;color:var(--ink)!important}[role=option]:is([aria-selected=true],[data-focused=true],:hover){background:var(--panel)!important}
[data-testid=stTextInputRootElement],[data-testid=stTextAreaRootElement],[data-testid=stNumberInputContainer],[data-testid=stSelectbox] [role=group]{background:var(--panel)!important;border-color:var(--line)!important;color:var(--ink)!important}
:is([data-testid=stTextInputRootElement],[data-testid=stTextAreaRootElement],[data-testid=stNumberInputContainer],[data-testid=stSelectbox] [role=group]):focus-within{border-color:var(--link)!important}
:is([data-testid=stTextInputRootElement],[data-testid=stNumberInputContainer],[data-testid=stSelectbox] [role=group]) button{background:transparent!important;color:var(--ink)!important}
.stApp input,.stApp textarea{color:var(--ink)!important;-webkit-text-fill-color:var(--ink);background:transparent!important;font-size:16px!important}
.stApp input::placeholder,.stApp textarea::placeholder{color:var(--muted)!important;-webkit-text-fill-color:var(--muted)}
[data-testid=stForm],[data-testid=stExpander] details{border-color:var(--line)!important}[data-testid=stExpander] summary{color:var(--ink)!important}[data-testid=stExpander] details,[data-testid=stExpander] summary{background:transparent!important}
[data-testid=stRadioOption]>div>div:first-child,[data-testid=stCheckbox] label>span+div{background:var(--panel)!important;border:1px solid var(--muted)!important}
[data-testid=stRadioOption]>div>div:first-child>div{background:transparent!important}
[data-testid=stRadioOption][data-selected=true]>div>div:first-child,[data-testid=stCheckbox] label[data-selected=true]>span+div{background-color:var(--accent)!important;border-color:var(--accent)!important;color:var(--on-accent)}
[data-testid=stRadioOption][data-selected=true]>div>div:first-child>div{background:var(--on-accent)!important}
[data-testid=stCheckbox] svg{stroke:var(--on-accent)!important}
[data-testid=stSlider] [role=group] div:has(>div>input){background:var(--link)!important}
[data-testid=stSliderThumbValue],[data-testid=stTickBar] *{color:var(--ink)!important}
[data-testid=stChatInput]>div{background:var(--panel)!important;border:1px solid var(--line)!important}
[data-testid=stChatInput]:focus-within>div{border-color:var(--link)!important}
[data-testid=stChatInput] button{background:var(--accent)!important;color:var(--on-accent)!important}[data-testid=stChatInput] button *{color:inherit}
[data-testid=stChatInput] button:disabled{opacity:.45}
[data-testid=stChatInput] button:is([data-testid=stChatInputMicButton],[data-testid=stChatInputCancelButton],[data-testid=stChatInputApproveButton]){width:38px!important;height:38px!important;border-radius:10px!important}
[data-testid=stChatInput] button:is([data-testid=stChatInputMicButton],[data-testid=stChatInputCancelButton]){background:transparent!important;color:var(--link)!important}
[data-testid=stChatInputMicButton] svg,[data-testid=stChatInputCancelButton] svg,[data-testid=stChatInputApproveButton] svg{width:22px!important;height:22px!important}
[data-testid=stAlertContainer]{background:var(--panel)!important;border:1px solid var(--line)}[data-testid=stAlertContainer] *{color:var(--ink)!important}
[data-testid=stSpinner] *{color:var(--ink)}
[data-testid=stMetricValue]{color:var(--link);font:800 44px/1.1 var(--title-font),sans-serif;letter-spacing:.08em}
.stApp pre,.stApp code,[data-testid=stPopoverBody] :is(pre,code,code *){background:var(--panel)!important;color:var(--ink)!important}

.st-key-az-entrada{position:fixed;bottom:0;left:var(--left);right:var(--edge);width:auto!important;z-index:99;background:var(--bg);padding:10px 0 calc(16px + env(safe-area-inset-bottom))}
.az-anchor{scroll-margin-top:64px}
.az-doing{display:flex;align-items:center;gap:10px;min-height:38px;color:var(--ink);font-size:16px}
.az-verdict-top b{display:block;font:800 44px/1 var(--title-font),sans-serif;letter-spacing:-.02em;margin-bottom:8px}
.az-verdict-top p{margin:0 auto;max-width:38em;text-wrap:balance;font-size:19px;line-height:1.35;font-weight:500}
.az-verdict{display:flex;flex-direction:column;margin-bottom:14px}.az-verdict-top{order:2;padding:16px 18px;text-align:center}
.az-strip{display:flex;gap:8px;justify-content:center;padding:4px 0 14px}.az-strip>*{flex:1 1 0;min-width:0;max-width:170px}
.az-msg .az-strip{justify-content:flex-start}.az-msg .az-strip>*{max-width:130px}
.az-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(max(84px,min(130px,22%)),1fr));gap:8px;margin:12px 0}
.az-noart{display:flex;align-items:center;justify-content:center;aspect-ratio:488/680;padding:6px;box-sizing:border-box;border:1px solid var(--line);border-radius:4.75%/3.5%;font-size:13.5px;line-height:1.2;text-align:center}
.az-swaps{margin:0 0 14px}.az-swap{display:grid;grid-template-columns:76px 76px minmax(0,1fr);gap:8px;align-items:center;padding:8px 0}.az-swap+.az-swap{border-top:1px solid var(--line)}.az-swap .out img{filter:grayscale(1);opacity:.6}
.az-swap p{margin:0 0 0 4px;font-size:15px;line-height:1.3}.az-swap p span{display:block;font-size:13.5px;color:var(--muted)}.az-swap p small{display:block;font-size:13.5px;font-weight:400;color:var(--muted)}.az-swap p s,.az-swap p b{text-decoration:none;font-weight:600}.az-swap p span:nth-of-type(2){margin-top:6px}
.az-msg:has(.az-swaps,.az-grid,.az-strip){width:auto}
.az-text{max-width:46em;font-size:16.5px;line-height:1.5;overflow-wrap:anywhere}.az-text p{margin:0 0 .8em}.az-text ul,.az-text ol{margin:.2em 0 .9em;padding-left:1.3em}.az-text li{margin:0 0 .4em}
.az-text h1,.az-text h2,.az-text h3,.az-text h4{font-size:18.5px;margin:1em 0 .35em;padding:0}
.az-speak{all:unset;cursor:pointer;box-sizing:border-box;display:inline-flex;align-items:center;gap:7px;min-height:38px;padding:0 14px;margin:0 0 12px;border:1px solid var(--line);border-radius:10px;color:var(--link);font-size:15px;font-weight:600}.az-speak:focus-visible{outline:3px solid var(--link);outline-offset:2px}
.az-speak::before{content:"";width:0;height:0;border:solid transparent;border-width:6px 0 6px 10px;border-left-color:currentColor}.az-speak.on::before{width:10px;height:10px;border:0;background:currentColor;border-radius:2px}
.az-msg .az-speak{margin:8px 0 2px;border-color:var(--muted)}
.az-more summary{display:flex;align-items:center;justify-content:space-between;min-height:46px;padding:0 16px;border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--ink);font-size:16px;font-weight:600;cursor:pointer;list-style:none}.az-more summary::-webkit-details-marker{display:none}
.az-more summary::after{content:"";width:9px;height:9px;margin:-5px 3px 0 0;border:solid var(--link);border-width:0 2.5px 2.5px 0;transform:rotate(45deg)}.az-more[open] summary::after{transform:rotate(225deg);margin-top:5px}.az-more[open] summary{margin-bottom:14px}
.az-msg{box-sizing:border-box;width:fit-content;max-width:100%;padding:9px 13px;border-radius:14px;background:var(--panel);font-size:16px;line-height:1.45;overflow-wrap:anywhere}.az-msg small{display:block;font-size:13.5px;font-weight:700}
.az-msg.mine{max-width:88%;margin-left:auto;background:var(--mine);white-space:pre-line}.az-msg .az-text{font-size:16px}.az-msg .az-text>:last-child{margin-bottom:0}.az-msg .az-list{margin-top:12px}
.az-msg summary{cursor:pointer;font-weight:600}
.az-msg.az-judge{width:auto;padding:12px 13px 13px}.az-judge>small{margin-bottom:8px}.az-judge>:last-child{margin-bottom:0}
.az-judge .az-verdict{margin-bottom:12px}.az-judge .az-strip{justify-content:center;padding:2px 0 12px}.az-judge .az-strip>*{max-width:170px}
.az-judge .az-more .az-text{margin:0 auto}.az-judge .az-speak{margin:0 0 12px}.az-judge .az-more summary{background:var(--bg)}

.az-card{position:relative}.az-card>button,.az-rule>button{all:unset;cursor:pointer;color:var(--link);font-weight:600;text-decoration:underline;text-underline-offset:3px;text-decoration-thickness:1.5px}
.az-card>button:has(img){display:block;width:100%}.az-card>button img{display:block;width:100%;border-radius:4.75%/3.5%}
.az-card>button:focus-visible,.az-rule>button:focus-visible{outline:3px solid var(--link);outline-offset:2px}
.az-pop{border:0;padding:0;background:transparent;color:var(--ink);max-width:min(340px,86vw);margin:auto;text-align:center;font-weight:600}
.az-pop img{display:block;width:100%;border-radius:4.75%/3.5%}.az-pop em{display:block;font-style:normal;background:var(--bg);color:var(--ink);border-radius:10px;margin-top:8px;padding:8px 12px}
.az-pop>button{all:unset;cursor:pointer;display:block;width:fit-content;margin:10px auto 0;padding:8px 18px;border-radius:10px;background:var(--accent);color:var(--on-accent);font-size:15px;font-weight:600;white-space:normal}.az-pop>button:focus-visible{outline:3px solid var(--link);outline-offset:2px}.az-pop:not(:popover-open)>button{display:none}
.az-pop::backdrop{background:rgba(3,12,34,.72)}
.az-rule .az-pop{background:var(--bg);border:1px solid var(--line);border-radius:12px;padding:16px 18px;text-align:left;font-weight:400;font-size:16px;line-height:1.45;max-width:min(560px,90vw);max-height:76vh;overflow:auto;white-space:pre-line}
@media(hover:hover){.az-card:hover>.az-pop:not(:popover-open){display:block;position:fixed;inset:auto 24px 108px auto;width:250px;margin:0;z-index:999990;pointer-events:none}}

.az-history>button,.az-drawer>.az-close{all:unset;cursor:pointer;box-sizing:border-box;min-height:40px;padding:0 12px;display:inline-flex;align-items:center;border:1px solid var(--line);border-radius:8px;color:var(--ink);font-size:14px}
:is(.az-history>button,.az-drawer>.az-close):focus-visible{outline:3px solid var(--link);outline-offset:2px}
.az-drawer{box-sizing:border-box;border:0;color:var(--ink);background:var(--bg);overflow-y:auto;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.az-drawer:popover-open{position:fixed;inset:0 auto 0 0;margin:0;width:212px;height:100dvh;max-height:none;padding:16px 16px calc(16px + env(safe-area-inset-bottom));border-right:1px solid var(--line)}
.az-drawer::backdrop{background:rgba(3,12,34,.72)}
.az-drawer>.az-card{display:block;width:170px}.az-drawer>.az-card+.az-card{margin-top:10px}
.az-drawer>.az-close{position:sticky;bottom:0;margin-top:14px;background:var(--bg)}
@media(min-width:900px){
:root:has(.az-history.beside){--left:calc(var(--edge) + 206px)}
.az-history.beside>button,.beside>.az-drawer:not(:popover-open)>.az-close{display:none}
.beside>.az-drawer:not(:popover-open){display:block;position:fixed;inset:var(--history-top,70px) auto 24px var(--edge);margin:0;width:196px;padding:0;background:transparent}
.beside>.az-drawer:has(.az-card:hover){z-index:100}
}

.az-head{display:flex;gap:18px;align-items:center}.az-head>.az-card{width:112px;flex:none}.az-head h1{color:inherit;margin:0;padding:0 0 4px;font-size:27px;line-height:1.1;font-family:var(--title-font),sans-serif}.az-head p{margin:0;font-size:16px;line-height:1.4}
.az-list{columns:300px;column-gap:32px}.az-list section{break-inside:avoid-column;margin:0 0 18px}.az-list section.long{break-inside:auto}
.az-list h4{display:flex;justify-content:space-between;gap:10px;align-items:baseline;margin:0 0 4px;padding:0 0 5px;font-size:16px}.az-list h4 span{font-weight:400;font-size:14.5px;color:var(--muted);white-space:nowrap}
.az-row{display:flex;gap:8px;padding:4px 0;font-size:15.5px;line-height:1.35}.az-row>b{font-weight:500;color:var(--muted);width:20px;text-align:right;flex:none}.az-row>.az-card{flex:1;min-width:0}.az-row>.az-card>button{color:var(--ink);font-weight:400;text-decoration:none}.az-row>em{font-style:normal;white-space:nowrap}
.az-total{font-weight:700;margin:0 0 .8em;font-size:16px}.az-total small{display:block;font-weight:400;font-size:14.5px;color:var(--muted)}
.az-piles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 10px;align-items:start}.az-piles h4{margin:0;padding:0 0 6px;font-size:15px;line-height:1.25}.az-piles h4 span{display:block;font-weight:400;font-size:14px;color:var(--muted)}
.az-piles .az-card{display:block}.az-piles .az-card+.az-card{margin-top:-117%}.az-piles .az-card>button{aspect-ratio:488/680;background:var(--panel);border-radius:4.75%/3.5%;text-decoration:none}.az-piles .az-card>button>span{display:block;padding:6px 8px;font-size:13.5px;color:var(--ink)}
.az-piles .az-qty{position:absolute;right:6%;top:1.2%;background:var(--accent);color:var(--on-accent);border-radius:6px;padding:1px 6px;font-size:13px;font-weight:700;pointer-events:none}
.az-curve{display:flex;gap:6px;align-items:flex-end;max-width:420px}.az-curve div{flex:1;text-align:center;font-size:13.5px;line-height:1.25}.az-curve i{display:block;border-radius:3px 3px 0 0;background:var(--accent)}.az-curve span{color:var(--muted)}
.az-empty{padding:12vh 0 0;text-align:center;font-size:17px;line-height:1.45;color:var(--muted)}.az-empty .az-mascot{--s:84px;display:block;margin:0 auto 4px}.az-empty b{display:block;font:700 30px/1.15 var(--title-font),sans-serif;color:var(--ink);margin-bottom:8px}
.st-key-az-alterna{display:none}
@media(min-width:900px){.az-piles{grid-template-columns:repeat(auto-fill,minmax(190px,1fr))}.az-head h1{font-size:32px}}
@media(max-width:899px){.st-key-az-alterna{display:flex}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""


# Página da sala: a barra traz o código no lugar do menu, e fica sempre no topo.
ROOM_CSS = """
.st-key-az-sala{position:fixed;top:0;left:0;right:0;z-index:999980;width:auto!important;flex-wrap:nowrap!important;padding:12px var(--edge)!important;background:var(--bar)}
.az-room{color:var(--on-bar);font-size:16px;line-height:1.2;text-align:right}.az-room b{color:inherit;letter-spacing:.08em}
.stApp .az-room a{color:inherit;padding:10px 0}
@media(max-width:640px){.st-key-az-entrada{bottom:0!important}.block-container{padding-top:70px!important;padding-bottom:130px!important}}
"""


def two_panes_css(*, show_deck: bool) -> str:
    """Deck e conversa lado a lado no computador; no celular, um de cada vez."""
    hidden = "conversa" if show_deck else "deck"
    return (
        "@media(max-width:899px){"
        f"[data-testid=stColumn]:has(.st-key-az-{hidden}){{display:none}}"
        "[data-testid=stColumn]{flex:1 1 100%!important;min-width:100%!important}}"
        "@media(min-width:900px){"
        ".st-key-az-entrada{position:static}"
        ":is([data-testid=stLayoutWrapper],[data-testid=stElementContainer]):has(>.st-key-az-entrada)"
        "{position:sticky;bottom:0}}"
    )


def _palette(values: tuple[str, ...]) -> str:
    return "".join(f"--{name}:{value};" for name, value in zip(_TOKENS, values, strict=True))


def colors_css(skin_id: str, mode: str) -> str:
    """Cores e fontes de um visual, no modo claro, escuro ou do aparelho."""
    skin = SKINS[skin_id]
    first = skin.dark if mode == DARK else skin.light
    root = f"{_palette(first)}color-scheme:{'dark' if mode == DARK else 'light'};"
    rules = [
        f'@import url("https://fonts.googleapis.com/css2?family={skin.font_url}&display=swap");',
        f":root{{{root}--font:{skin.font};--title-font:{skin.title_font};"
        f"--mark:{_MARK};--mascot:{_MASCOT_BODY};--arches:{_ARCHES}}}",
    ]
    if mode == AUTO:
        rules.append(
            f"@media(prefers-color-scheme:dark){{:root{{{_palette(skin.dark)}color-scheme:dark}}}}"
        )
    return "\n".join(rules)


def css(skin_id: str, mode: str) -> str:
    """Folha de estilo completa de um visual para as telas do app."""
    return "\n".join([colors_css(skin_id, mode), _BASE_CSS, MASCOT_CSS, SKINS[skin_id].css])


def resolve(skin_id: str | None, modes: dict | None) -> tuple[str, str]:
    """Visual e modo válidos a partir do que estiver salvo."""
    skin_id = skin_id if skin_id in SKINS else DEFAULT_SKIN
    mode = (modes or {}).get(skin_id)
    return skin_id, mode if mode in MODE_LABELS else SKINS[skin_id].default_mode

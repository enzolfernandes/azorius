"""Traduções para o inglês dos textos do app, pelo texto em português.

Cada chave é o texto exatamente como está no código, dentro de `t()` ou `mark()`.
Mudou um texto lá, muda a chave aqui: `tests/unit/test_i18n.py` acusa o que faltar ou sobrar.
Os `{campos}` são os mesmos dos dois lados. Agrupado pelo arquivo onde o texto aparece primeiro.
"""

EN: dict[str, str] = {
    # azorius.pyw
    "Azorius não abriu": "Azorius did not open",
    # scripts/create_shortcut.py
    "ERRO: o atalho é só para Windows. Use: streamlit run app.py":
        "ERROR: the shortcut is Windows only. Use: streamlit run app.py",
    "ERRO: o atalho não foi criado.": "ERROR: the shortcut was not created.",
    # scripts/setup_rules.py
    "Conferindo a versão oficial das Comprehensive Rules em data/MagicCompRules.txt ...":
        "Checking the official version of the Comprehensive Rules in data/MagicCompRules.txt ...",
    "data não encontrada": "date not found",
    "OK: regras em {path} (em vigor desde: {date})":
        "OK: rules at {path} (effective as of: {date})",
    "ERRO: {error}": "ERROR: {error}",
    "Baixe manualmente o .txt em https://magic.wizards.com/en/rules e salve como {path}":
        "Download the .txt manually from https://magic.wizards.com/en/rules and save it as {path}",
    # services/answers.py
    "{marker} para {target}, {limit}.": "{marker} to {target}, {limit}.",
    "sem limite": "no limit",
    "até R$ {budget}": "up to R$ {budget}",
    "sem limite de preço": "no price limit",
    "até R$ {budget} em cartas novas": "up to R$ {budget} in new cards",
    "Levar este deck ao Bracket {target}, {limit}.": "Take this deck to Bracket {target}, {limit}.",
    "{count} cartas reconhecidas, {total} no total.": "{count} cards recognized, {total} in total.",
    "Consultando as cartas...": "Looking up the cards...",
    "Carta não encontrada no Scryfall: {name}": "Card not found on Scryfall: {name}",
    "Não consegui conferir as notas oficiais de {name}.":
        "I couldn't check the official notes for {name}.",
    "Vendo o que a pergunta pede...": "Working out what the question needs...",
    "Preparando as cartas citadas...": "Getting the cited cards ready...",
    "Procurando as cartas da conversa...": "Looking for the cards in this conversation...",
    "Buscando cartas, escolhendo e consultando preços...":
        "Finding cards, choosing and checking prices...",
    "Escrevendo a apresentação...": "Writing the introduction...",
    "Não encontradas no Scryfall: {names}.": "Not found on Scryfall: {names}.",
    "Sem preço, fora do total: {names}.": "No price, left out of the total: {names}.",
    "Abaixo do recomendado: {gaps}.": "Below the recommended count: {gaps}.",
    "Conferindo a lista e os preços. Pode demorar...":
        "Checking the list and the prices. This can take a while...",
    "Escolhendo as trocas...": "Choosing the swaps...",
    "Conferindo a lista e escolhendo as trocas. Pode demorar...":
        "Checking the list and choosing the swaps. This can take a while...",
    "Identificando as cartas...": "Identifying the cards...",
    "Procurando nas regras oficiais...": "Searching the official rules...",
    "O juiz está escrevendo a explicação...": "The judge is writing the explanation...",
    "A IA devolveu uma resposta vazia.": "The AI returned an empty answer.",
    "{package} (faltam {deficit})": "{package} ({deficit} short)",
    "Nenhuma carta da lista foi reconhecida no Scryfall.":
        "No card in the list was recognized on Scryfall.",
    "Montando o próximo pacote...": "Building the next package...",
    "O juiz está pesquisando. Pode demorar um pouco...":
        "The judge is researching. This can take a moment...",
    "O juiz está analisando. Pode demorar um pouco...":
        "The judge is thinking it through. This can take a moment...",
    # services/archidekt.py
    "Se preferir, exporte o deck no Archidekt e cole a lista no campo abaixo.":
        "If you prefer, export the deck on Archidekt and paste the list in the field below.",
    "Outros": "Other",
    "Esse link não é de um deck do Archidekt. Use o endereço da página do deck, como https://archidekt.com/decks/123456.":
        "That link is not an Archidekt deck. Use the address of the deck page, such as https://archidekt.com/decks/123456.",
    "Esse deck não tem nenhuma carta fora do sideboard e do maybeboard.":
        "That deck has no cards outside the sideboard and the maybeboard.",
    "O deck não tem comandante marcado; informe o nome abaixo.":
        "The deck has no commander marked; enter the name below.",
    "{count} carta(s) personalizada(s) ficaram de fora.": "{count} custom card(s) were left out.",
    "O Archidekt está fora do ar (erro {status}). Tente mais tarde.":
        "Archidekt is down (error {status}). Try again later.",
    "Deck não encontrado ou privado. Confira o link; se o deck for seu, deixe-o público ou não listado no Archidekt.":
        "Deck not found or private. Check the link; if the deck is yours, make it public or unlisted on Archidekt.",
    "O Archidekt está fora do ar ou sem conexão. Tente mais tarde.":
        "Archidekt is down or there is no connection. Try again later.",
    "O Archidekt recusou o acesso (erro {status}).": "Archidekt refused access (error {status}).",
    "O Archidekt respondeu em um formato inesperado.":
        "Archidekt answered in an unexpected format.",
    # services/bracket_change.py
    "ramp": "ramp",
    "compra": "card draw",
    "remoção": "removal",
    "limpeza de mesa": "board wipe",
    "sinergia": "synergy",
    "terreno": "land",
    "⏱️ Ritmo estimado: ameaça vencer por volta do turno {turn}":
        "⏱️ Estimated pace: threatens to win around turn {turn}",
    "O turno é uma estimativa por partidas simuladas sem adversário, no método que o commanderbracket.app descreve; {pace}. A intenção do deck só a mesa conhece.":
        "The turn is an estimate from simulated games with no opponent, using the method commanderbracket.app describes; {pace}. Only the table knows the deck's intent.",
    "Cartas novas: {total}": "New cards: {total}",
    "Não achei nenhuma carta na lista.": "I found no cards in the list.",
    "Informe o comandante: ele define as cores e conta para o bracket.":
        "Enter the commander: it sets the colors and counts toward the bracket.",
    "Comandante não encontrado no Scryfall: {name}": "Commander not found on Scryfall: {name}",
    "terreno básico": "basic land",
    "sem substituta": "no replacement",
    "**A lista já é Bracket {target}, nada precisa mudar.**":
        "**The list is already Bracket {target}, nothing needs to change.**",
    "**Não subi para o Bracket {target}: {reason}.**":
        "**I didn't move it up to Bracket {target}: {reason}.**",
    "1 troca": "1 swap",
    "{count} trocas": "{count} swaps",
    "**Não dá para chegar ao Bracket {target} trocando cartas. {closest}.**":
        "**Swapping cards can't get it to Bracket {target}. {closest}.**",
    "no Bracket {target} a Wizards espera uns {turns} turnos antes de alguém perder":
        "in Bracket {target} Wizards expects about {turns} turns before anyone loses",
    "no Bracket {target} vale tudo, inclusive cEDH":
        "in Bracket {target} anything goes, cEDH included",
    "⚠️ {note}. Passa do seu limite de {budget}, mesmo com as opções mais baratas que achei":
        "⚠️ {note}. That is over your limit of {budget}, even with the cheapest options I found",
    "mana rápida": "fast mana",
    "combina com {theme}": "fits {theme}",
    "custa {new} em vez de {old}": "costs {new} instead of {old}",
    "mais jogada em Commander": "played more in Commander",
    "dá mais cores do deck": "gives more of the deck's colors",
    "**Não dá para chegar ao Bracket {target} trocando cartas.**":
        "**Swapping cards can't get it to Bracket {target}.**",
    "O mais perto é o {bracket}, com {swaps}": "The closest is {bracket}, with {swaps}",
    "Com {swaps} fica mais perto, mas ainda no {bracket}":
        "With {swaps} it gets closer, but it is still {bracket}",
    "O ritmo ficou perto da divisa, que é no turno {turn}: a mesa pode ler para um lado ou para o outro.":
        "The pace landed near the line, which is at turn {turn}: the table could read it either way.",
    "O que põe a lista no Bracket {target} são as cartas; pelo ritmo ela ainda é mais lenta que a média dele.":
        "What puts the list in Bracket {target} is the cards; by pace it is still slower than that bracket's average.",
    "(estimativa)": "(estimate)",
    "- Sai **[[{name}]]**": "- Out **[[{name}]]**",
    "entra **{name}**": "in **{name}**",
    "Trocas de ritmo, saem as que aceleram e entram cartas mais lentas do tema:":
        "Pace swaps, the cards that speed the deck up leave and slower on-theme cards come in:",
    "⚠️ Continua fora: {problem}.": "⚠️ Still outside: {problem}.",
    "São {count} trocas: talvez compense gerar um deck novo no Bracket {target}.":
        "That is {count} swaps: building a new deck at Bracket {target} may be the better call.",
    "❓ Talvez a mesa conte como combo de duas cartas: {combos}.":
        "❓ The table might count these as two-card combos: {combos}.",
    "❓ O Commander Spellbook não respondeu, então não conferi combos de duas cartas.":
        "❓ Commander Spellbook did not answer, so I didn't check for two-card combos.",
    "❓ Não consegui baixar a lista de Game Changers; confira antes de jogar.":
        "❓ I couldn't download the Game Changers list; check it before you play.",
    "❓ Não reconheci e não avaliei: {names}.": "❓ I didn't recognize and didn't evaluate: {names}.",
    "{count} buscas no Scryfall falharam, então escolhi entre menos cartas.":
        "{count} Scryfall searches failed, so I chose from fewer cards.",
    "A lista tem {count} cartas, contando o comandante; o formato pede 100.":
        "The list has {count} cards, counting the commander; the format asks for 100.",
    "O bracket deve ser de 1 a 5.": "The bracket must be 1 to 5.",
    "Hoje a lista é Bracket {bracket}:": "Right now the list is Bracket {bracket}:",
    "sem substituta: escolha uma": "no replacement: pick one",
    "O comandante também conta para o bracket, e ele não sai da lista.":
        "The commander also counts toward the bracket, and it doesn't leave the list.",
    "Nem {count} trocas deixariam o deck lento o bastante; aí é outro deck, não um ajuste.":
        "Not even {count} swaps would make the deck slow enough; that is a different deck, not a tune-up.",
    "❓ O Commander Spellbook parou de responder: não conferi se as cartas novas formam combo.":
        "❓ Commander Spellbook stopped answering: I didn't check whether the new cards form a combo.",
    "Combos conferidos no Commander Spellbook ({link}).":
        "Combos checked on Commander Spellbook ({link}).",
    "Vale saber:": "Good to know:",
    "O Scryfall não devolveu cartas. Tente de novo em alguns minutos.":
        "Scryfall returned no cards. Try again in a few minutes.",
    "Trocas:": "Swaps:",
    # services/bracket_swaps.py
    "acelera demais o deck": "speeds the deck up too much",
    "destruição ou trava de terrenos": "land destruction or land lock",
    "turno extra": "extra turn",
    "{label}, o Bracket {bracket} não aceita": "{label}, Bracket {bracket} allows none",
    "ritmo, ameaça vencer por volta do turno {turn} e o Bracket {bracket} pede {start} ou mais":
        "pace, it threatens to win around turn {turn} and Bracket {bracket} asks for {start} or later",
    "{label}, o limite é {limit}": "{label}, the limit is {limit}",
    "{label}, o Bracket {bracket} aceita até {limit}":
        "{label}, Bracket {bracket} allows up to {limit}",
    "combo de duas cartas": "two-card combo",
    "combo de duas cartas, o Bracket {bracket} não aceita: {pairs}":
        "two-card combo, Bracket {bracket} allows none: {pairs}",
    "combo de duas cartas com {partners}": "two-card combo with {partners}",
    "não achei nas cores do comandante cartas que levem a lista até lá":
        "I found no cards in the commander's colors that take the list there",
    "as trocas que achei não mudam o ritmo do deck o bastante":
        "the swaps I found don't change the deck's pace enough",
    "não cabe em {budget}. As cartas mais baratas que achei para a lista ser desse bracket somam {cheapest} (estimativa)":
        "it doesn't fit in {budget}. The cheapest cards I found that put the list in that bracket add up to {cheapest} (estimate)",
    " e ": " and ",
    # services/card_preview.py
    "Fechar": "Close",
    # services/config.py
    "Provedor inválido: '{provider}'. Use um de: {options}.":
        "Invalid provider: '{provider}'. Use one of: {options}.",
    "Chave de API não informada (obrigatória para provedor={provider}).":
        "API key missing (required for provider={provider}).",
    "Chave de API ausente para provedor={provider} (informe em Ajustes ou defina {key_var} no .env).":
        "API key missing for provider={provider} (enter it in Settings or set {key_var} in .env).",
    # services/conversations.py
    "Nova conversa": "New conversation",
    "Conversa": "Conversation",
    "Hoje": "Today",
    "Ontem": "Yesterday",
    "Últimos 7 dias": "Last 7 days",
    "Últimos 30 dias": "Last 30 days",
    "Mais antigas": "Older",
    # services/deck_assembly.py
    "[Geração rápida]": "[Quick build]",
    "Quero melhorar esta lista": "I want to improve this list",
    "Quero mudar o bracket desta lista": "I want to change this list's bracket",
    # services/deck_composition.py
    "Terrenos": "Lands",
    "Aceleração de Mana (Ramp)": "Mana Ramp",
    "Compra de Cartas (Card Draw)": "Card Draw",
    "Remoções Pontuais": "Spot Removal",
    "Limpezas de Mesa (Board Wipes)": "Board Wipes",
    "Cartas de Sinergia/Tema Principal": "Synergy / Main Theme Cards",
    # services/deck_engine.py
    "Sinergia": "Synergy",
    "Ramp": "Ramp",
    "Compra de cartas": "Card draw",
    "Remoções": "Removal",
    "Limpezas de mesa": "Board wipes",
    "limite de {budget}": "limit of {budget}",
    "Total das 99 cartas: {total} ({limit}).": "Total for the 99 cards: {total} ({limit}).",
    "Temas lidos do comandante: {themes}.": "Themes read from the commander: {themes}.",
    "Temas lidos do comandante: nenhum reconhecido, então pesou só a popularidade em Commander.":
        "Themes read from the commander: none recognized, so only popularity in Commander counted.",
    "{count} preços são estimativas, porque a LigaMagic não informou o valor real.":
        "{count} prices are estimates, because LigaMagic didn't give the real value.",
    "O bracket {bracket} não aceita combos infinitos de duas cartas, e isso o app não confere.":
        "Bracket {bracket} doesn't allow two-card infinite combos, and the app doesn't check that.",
    "Não consegui baixar a lista de Game Changers; confira o bracket antes de jogar.":
        "I couldn't download the Game Changers list; check the bracket before you play.",
    "{count} buscas no Scryfall falharam, então a escolha saiu de um conjunto menor de cartas.":
        "{count} Scryfall searches failed, so the choice came from a smaller set of cards.",
    "Faltam {count} cartas para completar as 99.": "{count} cards are missing to complete the 99.",
    "Informe o nome do comandante.": "Enter the commander's name.",
    "O orçamento não pode ser negativo.": "The budget can't be negative.",
    "{name} não pode ser comandante no formato.": "{name} can't be a commander in the format.",
    "Só achei cartas para parte do deck (faltam {count}). Tente de novo em alguns minutos.":
        "I only found cards for part of the deck ({count} missing). Try again in a few minutes.",
    "Não cabe em {budget}: trocando tudo pelas opções mais baratas, a lista ainda fica em {total}.":
        "It doesn't fit in {budget}: even swapping everything for the cheapest options, the list still comes to {total}.",
    "cartas mais jogadas": "most played cards",
    # services/deck_themes.py
    "fichas": "tokens",
    "marcadores +1/+1": "+1/+1 counters",
    "cemitério": "graveyard",
    "sacrifício": "sacrifice",
    "artefatos": "artifacts",
    "encantamentos": "enchantments",
    "mágicas instantâneas e feitiços": "instants and sorceries",
    "compra de cartas": "card draw",
    "ganho de vida": "lifegain",
    "terrenos": "lands",
    "equipamentos": "equipment",
    "entrada no campo e blink": "enters-the-battlefield and blink",
    "descarte": "discard",
    "ataque e dano de combate": "attacking and combat damage",
    "dano direto": "direct damage",
    "planeswalkers": "planeswalkers",
    "criaturas grandes": "big creatures",
    "tribo {tribe}": "{tribe} tribal",
    # services/decklist_parse.py
    "Comandante": "Commander",
    "Cortes": "Cuts",
    "Entradas": "Additions",
    "Categoria {title}": "Category {title}",
    # services/dictation.py
    "O jogador fala português: bloqueei, ataquei, tomo dano, conjurar mágica, pilha, gatilho, exilar, sacrificar, comandante, planinauta, token indestrutível, fichas, trample, atropelar, deathtouch, toque mortífero, vínculo com a vida.":
        "The player speaks English: I blocked, I attacked, I take damage, cast a spell, the stack, trigger, exile, sacrifice, commander, planeswalker, indestructible token, tokens, trample, deathtouch, lifelink, counter target spell.",
    "Cartas em jogo: {names}.": "Cards in play: {names}.",
    "Magic: The Gathering, com cartas como {common}.":
        "Magic: The Gathering, with cards like {common}.",
    "Não ouvi nenhuma fala na gravação.": "I heard no speech in the recording.",
    "Formato de gravação não reconhecido.": "Recording format not recognized.",
    "O ditado não funcionou no computador do Azorius. Digite a mensagem.":
        "Dictation didn't work on the Azorius computer. Type the message.",
    "Gravação longa demais. O limite é {seconds} segundos.":
        "Recording too long. The limit is {seconds} seconds.",
    # services/funnel.py
    "Não encontrei o Tailscale neste computador.": "I couldn't find Tailscale on this computer.",
    "O link público caiu. Tentando de novo.": "The public link dropped. Trying again.",
    "O Tailscale não abriu: {error}": "Tailscale did not open: {error}",
    "O Tailscale não criou o link.": "Tailscale did not create the link.",
    # services/generation.py
    "Começando...": "Starting...",
    "Algo deu errado: {error}": "Something went wrong: {error}",
    # services/groq_speech.py
    "limite gratuito atingido": "free limit reached",
    "sem resposta do Groq": "no answer from Groq",
    "chave recusada pelo Groq": "key refused by Groq",
    "erro {status} no Groq": "error {status} from Groq",
    # services/ligamagic_prices.py
    "A LigaMagic não respondeu; os preços são estimativas pela cotação do dólar.":
        "LigaMagic did not answer; prices are estimates from the dollar exchange rate.",
    "Preço LigaMagic não encontrado para uma ou mais cartas.":
        "LigaMagic price not found for one or more cards.",
    # services/llm_engine.py
    "Oficina de Commander inicializada. Vamos criar um deck do zero ou fazer o upgrade de uma lista sua? Qual é o Comandante e em qual Bracket (1 a 5) você pretende rodar?":
        "Commander workshop ready. Shall we build a deck from scratch or upgrade a list of yours? Who is the Commander, and which Bracket (1 to 5) do you plan to play in?",
    "Não consegui identificar as cartas da pergunta; use [[Nome da Carta]].":
        "I couldn't identify the cards in the question; use [[Card Name]].",
    "A busca nas regras usou a pergunta original, sem tradução técnica; as regras citadas podem ser menos precisas.":
        "The rules search used the original question, without the technical rewrite; the rules cited may be less precise.",
    # services/owner_login.py
    "Escolha um login.": "Choose a login.",
    "Use uma senha de pelo menos {count} caracteres.":
        "Use a password of at least {count} characters.",
    "Use até {count} caracteres.": "Use up to {count} characters.",
    "A senha não pode ser igual ao login.": "The password can't be the same as the login.",
    "Login ou senha errados.": "Wrong login or password.",
    "O administrador ainda não definiu uma senha no computador.":
        "The administrator hasn't set a password on the computer yet.",
    "Muitas tentativas erradas. Espere 10 minutos.": "Too many wrong attempts. Wait 10 minutes.",
    "A senha acabou de mudar. Tente de novo.": "The password just changed. Try again.",
    # services/providers.py
    "Não consegui concluir a consulta de ferramentas a tempo. Tente novamente com um pacote menor.":
        "I couldn't finish the tool lookups in time. Try again with a smaller package.",
    "Erro na API {provider}: {message}": "{provider} API error: {message}",
    "Erro ao gerar embeddings ({provider}): {error}":
        "Error generating embeddings ({provider}): {error}",
    "Modelo indisponível na API {provider}. Ele pode ter sido aposentado: atualize os modelos em services/providers.py. Detalhe: {message}":
        "Model unavailable on the {provider} API. It may have been retired: update the models in services/providers.py. Detail: {message}",
    "Cota de embeddings do Gemini esgotada mesmo após várias tentativas. Aguarde alguns minutos e recarregue a página para retomar a ingestão.":
        "Gemini's embedding quota is still exhausted after several tries. Wait a few minutes and reload the page to resume the ingestion.",
    "O Claude recusou esta pergunta. Tente reformulá-la.":
        "Claude declined this question. Try rephrasing it.",
    "sem detalhe": "no detail",
    # services/public_link.py
    "O link não abriu: {error}": "The link did not open: {error}",
    "O link público caiu.": "The public link dropped.",
    # services/research.py
    "Fontes da web:": "Web sources:",
    "Não consegui buscar a lista de cartas de {name}.":
        "I couldn't fetch the card list for {name}.",
    "Não consegui ver se a pergunta pedia pesquisa; respondi sem ela.":
        "I couldn't tell whether the question needed research; I answered without it.",
    "A pesquisa na web falhou; respondi sem ela.": "The web search failed; I answered without it.",
    # services/rules_setup.py
    "Nenhum link .txt das Comprehensive Rules encontrado na página oficial.":
        "No .txt link for the Comprehensive Rules found on the official page.",
    "O arquivo em {url} não parece ser o das regras.":
        "The file at {url} doesn't look like the rules file.",
    "Não foi possível acessar {url}: {error}": "Could not reach {url}: {error}",
    "Falha no download de {url}: {error}": "Download of {url} failed: {error}",
    # services/table_judge.py
    "{author} pergunta: {question}": "{author} asks: {question}",
    # services/table_room.py
    "Diga seu nome para entrar.": "Say your name to come in.",
    "Use um nome de até {count} letras.": "Use a name of up to {count} letters.",
    "Esse nome é reservado. Escolha outro.": "That name is reserved. Pick another.",
    "Escreva a pergunta.": "Write the question.",
    "Pergunta longa demais: o limite é {count} letras.":
        "Question too long: the limit is {count} letters.",
    "A entrada foi trancada por excesso de códigos errados.":
        "The door was locked after too many wrong codes.",
    "Muitas tentativas com código errado. Espere 10 minutos.":
        "Too many tries with a wrong code. Wait 10 minutes.",
    "Código errado, ou a sala já fechou.": "Wrong code, or the room has already closed.",
    "Já tem {name} na sala. Se for você voltando, espere {seconds} segundos; se não, use outro nome.":
        "{name} is already in the room. If that's you coming back, wait {seconds} seconds; if not, use another name.",
    "A sala está cheia.": "The room is full.",
    "A sala já fechou.": "The room has already closed.",
    "As perguntas desta sala acabaram.": "This room has run out of questions.",
    "Já há perguntas na fila. Espere o juiz responder e mande de novo.":
        "There are questions in the queue already. Wait for the judge to answer and send it again.",
    "O limite de perguntas de hoje acabou.": "Today's question limit has run out.",
    # services/vector_db.py
    "Nenhuma regra encontrada no arquivo: formato inesperado.":
        "No rules found in the file: unexpected format.",
    "Arquivo de regras não encontrado em {path} e o download automático falhou: {error}. Execute 'python scripts/setup_rules.py' ou baixe o .txt em https://magic.wizards.com/en/rules.":
        "Rules file not found at {path} and the automatic download failed: {error}. Run 'python scripts/setup_rules.py' or download the .txt from https://magic.wizards.com/en/rules.",
    "Falha na consulta ao banco vetorial: {error}": "The vector database query failed: {error}",
    "Falha ao gerar embeddings das regras: {error}":
        "Generating the rules embeddings failed: {error}",
    # ui/access_panel.py
    "Acesso externo": "Remote access",
    "Desconectar todos os aparelhos": "Sign out all devices",
    "Link público ligado": "Public link on",
    "Funciona enquanto este computador estiver ligado com o Azorius aberto, e volta sozinho quando você abrir o app de novo.":
        "It works while this computer is on with Azorius open, and comes back by itself when you open the app again.",
    "O link e a senha só mudam no computador onde o Azorius roda.":
        "The link and the password can only be changed on the computer where Azorius runs.",
    "Crie um login para usar o app inteiro pelo celular ou de outra rede. Convidados entram pelo mesmo link, só no juiz de mesa e com o código da sala.":
        "Create a login to use the whole app from your phone or from another network. Guests come in through the same link, only into the table judge and with the room code.",
    "Criar login": "Create login",
    "Pronto. Quem usava a senha terá de entrar de novo.":
        "Done. Anyone using the password will have to sign in again.",
    "Trocar login ou senha": "Change login or password",
    "A troca desconecta todos os aparelhos.": "Changing it signs out all devices.",
    "Trocar": "Change",
    "Login": "Login",
    "Senha nova": "New password",
    "Repita a senha": "Repeat the password",
    "As senhas estão diferentes.": "The passwords don't match.",
    "Pelo menos {count} caracteres": "At least {count} characters",
    "O Tailscale pede uma liberação antes de criar o link público.":
        "Tailscale asks for an approval before it creates the public link.",
    "Liberar no Tailscale": "Approve on Tailscale",
    "Sair deste aparelho": "Sign out of this device",
    "Criando o link público...": "Creating the public link...",
    # ui/app_page.py
    "A resposta parou no meio porque o Azorius foi fechado.":
        "The answer stopped halfway because Azorius was closed.",
    "Juiz": "Judge",
    "Mesa": "Table",
    "Decks": "Decks",
    "Ajustes": "Settings",
    "Criar do zero": "Build from scratch",
    "Melhorar lista": "Improve a list",
    "Mudar Bracket": "Change Bracket",
    "Geração rápida": "Quick build",
    "Quem responde": "Who answers",
    "Chave de API": "API key",
    "A chave vale só enquanto esta página estiver aberta e não é gravada. Para não digitar de novo, coloque-a no arquivo `.env`.":
        "The key is only kept while this page is open and is not saved. To avoid typing it again, put it in the `.env` file.",
    "Chave e provedor aplicados.": "Key and provider applied.",
    "Vale para as telas, o menu da bandeja e as respostas da IA. As conversas já salvas ficam no idioma em que foram escritas. Na Mesa, cada convidado escolhe o próprio idioma na entrada.":
        "Applies to the screens, the tray menu and the AI's answers. Conversations already saved stay in the language they were written in. At the Table, each guest picks their own language at the entrance.",
    "Visual": "Look",
    "Cores de {skin}": "{skin} colors",
    "Cada visual guarda a própria escolha de cores.": "Each look keeps its own color choice.",
    "Informe o comandante.": "Enter the commander.",
    "Cole uma lista primeiro.": "Paste a list first.",
    "Escolhe pela sinergia com o comandante e pela popularidade em Commander, dentro das regras do bracket. Pode levar alguns minutos por causa dos preços.":
        "Picks by synergy with the commander and by popularity in Commander, within the bracket's rules. It can take a few minutes because of the prices.",
    "Lendo o deck no Archidekt...": "Reading the deck on Archidekt...",
    "{deck} de {owner}": "{deck} by {owner}",
    "{count} cartas importadas de {title}: {url}. Confira abaixo e clique em {button}.":
        "{count} cards imported from {title}: {url}. Check below and click {button}.",
    "Importe do Archidekt ou cole a lista (Moxfield, Arena ou `1x Nome`) para receber sugestões de troca.":
        "Import from Archidekt or paste the list (Moxfield, Arena or `1x Name`) to get swap suggestions.",
    "Sugerir trocas": "Suggest swaps",
    "Como montar": "How to build",
    "Preparando as regras. A primeira vez leva alguns minutos...":
        "Getting the rules ready. The first time takes a few minutes...",
    "Aplicar": "Apply",
    "Para começar, escolha quem responde e informe a chave de API.":
        "To get started, choose who answers and enter the API key.",
    "Inteligência artificial": "Artificial intelligence",
    "Ditado": "Dictation",
    "Aparência": "Appearance",
    "Ir para": "Go to",
    "Esta conversa já espera uma resposta.": "This conversation is already waiting for an answer.",
    "Baixar lista": "Download list",
    "Reenviar última mensagem": "Resend last message",
    "Orçamento máximo (R$)": "Maximum budget (R$)",
    "Sem limite de orçamento": "No budget limit",
    "Gerar deck": "Build deck",
    "Link do Archidekt (opcional)": "Archidekt link (optional)",
    "Importar": "Import",
    "Comandante (opcional)": "Commander (optional)",
    "Bracket alvo": "Target bracket",
    "Orçamento em R$": "Budget in R$",
    "Lista do deck": "Deck list",
    "Vale para o deck desta conversa ({count} cartas). Para outro deck, abra uma conversa nova.":
        "Applies to this conversation's deck ({count} cards). For another deck, start a new conversation.",
    "Importe do Archidekt ou cole a lista. As trocas saem com o motivo de cada uma.":
        "Import from Archidekt or paste the list. Each swap comes with its reason.",
    "Ver trocas": "See swaps",
    "Bracket desejado": "Bracket you want",
    "Limite para as cartas novas (R$)": "Limit for the new cards (R$)",
    "Sem limite de preço": "No price limit",
    "Mostrar": "Show",
    "Buscando imagens e preços...": "Fetching images and prices...",
    "Falta a chave da IA": "The AI key is missing",
    "Ela é necessária para responder e montar decks.": "It is needed to answer and to build decks.",
    "Abrir Ajustes": "Open Settings",
    "Já configurada; deixe vazio para manter": "Already set; leave it empty to keep it",
    "Regras": "Rules",
    "Regras oficiais em vigor desde {date}.": "Official rules effective as of {date}.",
    "Copiar lista": "Copy list",
    "Levar ao Archidekt": "Take to Archidekt",
    "No Archidekt, abra ou crie um deck, clique em Import cards e cole. O site não aceita acentos nas categorias, por isso eles saem.":
        "On Archidekt, open or create a deck, click Import cards and paste. The site doesn't accept accents in category names, so they are removed.",
    "Pergunte ao juiz": "Ask the judge",
    "Fale sobre o deck": "Talk about the deck",
    "Tentar de novo": "Try again",
    "Qual é a dúvida?": "What's the question?",
    "Conte a jogada e cite as cartas pelo nome. A resposta vem das regras oficiais.":
        "Describe the play and name the cards. The answer comes from the official rules.",
    "R$ 800 / sem limite": "R$ 800 / no limit",
    "# Comandante\n1x Sol Ring\n...": "# Commander\n1x Sol Ring\n...",
    "Dispensável se a lista já o indica.": "Not needed if the list already says who it is.",
    "# Comandante\n1x Krenko, Mob Boss\n\n# Deck\n1x Sol Ring\n...":
        "# Commander\n1x Krenko, Mob Boss\n\n# Deck\n1x Sol Ring\n...",
    "Deck ({count})": "Deck ({count})",
    # ui/blocks.py
    "{count} preço(s) são estimativas, porque a LigaMagic não informou o valor real.":
        "{count} price(s) are estimates, because LigaMagic didn't give the real value.",
    "Total desta lista: {total}": "Total for this list: {total}",
    "{count} de 100 cartas": "{count} of 100 cards",
    "{total} no total": "{total} in total",
    "Listas e preços": "Lists and prices",
    "Seu deck": "Your deck",
    "Cartas ({count})": "Cards ({count})",
    "Cartas consultadas": "Cards looked up",
    "Mais {count} cartas": "{count} more cards",
    "Mais {count} trocas": "{count} more swaps",
    "Explicação": "Explanation",
    "{count} carta(s) sem preço, fora do total.":
        "{count} card(s) with no price, left out of the total.",
    "Curva de mana": "Mana curve",
    "Sai": "Out",
    "Entra": "In",
    "{count} sem preço": "{count} with no price",
    # ui/conversation_list.py
    "Gerando agora": "Generating now",
    "Renomear": "Rename",
    "Apagar": "Delete",
    "Conversas": "Conversations",
    "Opções": "Options",
    "Nome da conversa": "Conversation name",
    "Apagar “{title}”? Não dá para desfazer.": "Delete “{title}”? This can't be undone.",
    "Buscar": "Search",
    "Mais {count} na busca.": "{count} more in the search.",
    "Salvar": "Save",
    "Cancelar": "Cancel",
    "Buscar conversas": "Search conversations",
    "Nenhuma conversa encontrada.": "No conversation found.",
    "Suas conversas aparecem aqui.": "Your conversations show up here.",
    # ui/gate.py
    "Entre pelo endereço principal.": "Come in through the main address.",
    "Abrindo...": "Opening...",
    "Há uma sala aberta na Mesa.": "There is an open room at the Table.",
    "Há uma resposta sendo escrita.": "An answer is being written.",
    "Pedido vindo de outro site.": "Request coming from another site.",
    "Entrar como": "Enter as",
    "Convidado": "Guest",
    "Administrador": "Administrator",
    "Para o juiz de mesa, com o código da sala.": "For the table judge, with the room code.",
    "Código da sala": "Room code",
    "4 letras": "4 letters",
    "Seu nome": "Your name",
    "Entrar na mesa": "Join the table",
    "Para o app todo, com login e senha.": "For the whole app, with login and password.",
    "Senha": "Password",
    "Entrar no app": "Open the app",
    "Formulário grande demais.": "Form too large.",
    "Nenhuma sala aberta agora.": "No room is open right now.",
    # ui/skins.py
    "Claro": "Light",
    "Escuro": "Dark",
    "Igual ao aparelho": "Same as the device",
    "Coluna dos juízes. Barra azul e deck em lista com preços.":
        "The judges' column. Blue bar and the deck as a list with prices.",
    "Coluna da guarda. Azul na tela toda e deck em pilhas de cartas.":
        "The guard's column. Blue across the whole screen and the deck in piles of cards.",
    "Coluna dos legisladores. Resposta em moldura, arcos no topo e menu embaixo no celular.":
        "The lawmakers' column. Framed answer, arches at the top and the menu at the bottom on phones.",
    # ui/speech.py
    "Ouvir": "Listen",
    "Parar": "Stop",
    "Sem voz neste aparelho": "No voice on this device",
    # ui/table_panel.py
    "Juiz de mesa": "Table judge",
    "Um chat só para a mesa toda. Os convidados entram pelo link público com o código da sala, sem instalar nada, e não veem o resto do app. As perguntas de todos usam a sua chave: no máximo {limit} por dia, somando todas as salas. A conversa fica salva no histórico.":
        "One chat for the whole table. Guests come in through the public link with the room code, with nothing to install, and don't see the rest of the app. Everyone's questions use your key: at most {limit} a day, adding up all rooms. The conversation is saved in the history.",
    "Máximo de perguntas": "Maximum questions",
    "Fechar depois de (horas)": "Close after (hours)",
    "Abrir sala": "Open room",
    "Voltar à mesa": "Back to the table",
    "Sala encerrada. Só leitura.": "Room closed. Read only.",
    "Fecha sozinha às {time}, ou se o app for fechado no computador.":
        "It closes by itself at {time}, or if the app is closed on the computer.",
    "Encerrar sala": "Close room",
    "Abrindo a sala...": "Opening the room...",
    "Link para os convidados": "Link for the guests",
    "Os convidados só entram com o link público ligado.":
        "Guests can only come in with the public link turned on.",
    "Ligar em Ajustes": "Turn on in Settings",
    # ui/table_room.py
    "Sala <b>{code}</b>": "Room <b>{code}</b>",
    "Seu acesso terminou. Entre de novo para continuar.":
        "Your access has ended. Sign in again to continue.",
    "Na sala: {people} · Perguntas restantes: {left}":
        "In the room: {people} · Questions left: {left}",
    "A sala fechou.": "The room has closed.",
    "Alguém errou o código vezes demais e a entrada foi trancada. Quem já está dentro continua; para receber mais gente, encerre e abra outra sala.":
        "Someone got the code wrong too many times and the door was locked. Whoever is already in stays; to let more people in, close this room and open another.",
    "Na fila.": "In the queue.",
    "O juiz não conseguiu responder.": "The judge couldn't answer.",
    "O juiz teve dificuldade para achar cartas ou regras; confira a resposta.":
        "The judge had trouble finding cards or rules; double-check the answer.",
    "Voltar à entrada": "Back to the entrance",
    "Detalhe, só para você: {detail}": "Detail, for you only: {detail}",
    "Sair": "Leave",
    "O juiz está consultando as regras...": "The judge is checking the rules...",
    "Todos aqui veem as mesmas perguntas e respostas, e elas ficam salvas para quem abriu a sala. Cite as cartas pelo nome.":
        "Everyone here sees the same questions and answers, and they are saved for whoever opened the room. Name the cards.",
    "Escrevendo...": "Writing...",
    "Mande a pergunta de novo.": "Send the question again.",
    # ui/tray.py
    "fechando": "closing",
    "reiniciando": "restarting",
    "Fechar o Azorius agora interrompe isso. Continuar mesmo assim?":
        "Closing Azorius now interrupts that. Continue anyway?",
    "Reiniciar o servidor agora interrompe isso. Continuar mesmo assim?":
        "Restarting the server now interrupts that. Continue anyway?",
    "Azorius: abrindo...": "Azorius: opening...",
    "Azorius: parado": "Azorius: stopped",
    "Clique no ícone para abrir de novo. O motivo está em Ver registro de erros.":
        "Click the icon to open it again. The reason is under View error log.",
    "Abrir o Azorius": "Open Azorius",
    "Reiniciar o servidor": "Restart the server",
    "Ver registro de erros": "View error log",
    "Iniciar com o Windows": "Start with Windows",
    "Fechar o Azorius": "Close Azorius",
    "O Azorius não abriu: {error}": "Azorius did not open: {error}",
    "O Azorius parou.": "Azorius stopped.",
    "O Azorius não abriu.": "Azorius did not open.",
    "O Windows não deixou mudar isso.": "Windows did not allow this change.",
    "Reiniciando o servidor. As abas abertas voltam em alguns segundos.":
        "Restarting the server. Open tabs come back in a few seconds.",
    "Abrindo. O navegador aparece em alguns segundos.":
        "Opening. The browser shows up in a few seconds.",
    # ui/voice.py
    "O áudio vai para o Groq, que devolve o texto. Se ele falhar, este PC faz o ditado.":
        "The audio goes to Groq, which returns the text. If it fails, this PC does the dictation.",
    "O que você ditar vai para o Groq, um serviço externo, virar texto.":
        "What you dictate goes to Groq, an outside service, to be turned into text.",
    "O áudio vira texto neste PC e não sai dele. Para acertar mais, crie uma chave gratuita em https://console.groq.com/keys, coloque a linha `GROQ_API_KEY=...` no arquivo `.env`, feche o Azorius e abra de novo. O áudio passa a ir para o Groq, inclusive o dos convidados.":
        "The audio is turned into text on this PC and doesn't leave it. For better accuracy, create a free key at https://console.groq.com/keys, put the line `GROQ_API_KEY=...` in the `.env` file, close Azorius and open it again. The audio then goes to Groq, including the guests'.",
    "Preparando o ditado. Só na primeira vez, são 460 MB para baixar...":
        "Getting dictation ready. Only the first time, there are 460 MB to download...",
    "Escrevendo o que você ditou...": "Writing what you dictated...",
    "No último ditado: {problem}.": "In the last dictation: {problem}.",
}

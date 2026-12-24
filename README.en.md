<div align="center">

<img src="ui/mascot.svg" width="112" alt="Azorius mascot: three white points around an eye that blinks and looks around, on a blue background">

# Azorius

**Magic: The Gathering judge and deckbuilder, in Portuguese and English**

[Português](README.md) · **English**

</div>

I develop this Python prototype to look up Magic: The Gathering rules and cards and to build
Commander decks. It runs on your computer, with your own Gemini, OpenAI or Claude key.

- **⚖️ Judge:** answers questions from the Comprehensive Rules, the card text and the official notes. The verdict comes first.
- **🃏 Decks:** builds a deck from scratch, improves a list, changes the Bracket or generates a whole deck at once, with prices in **R$** (Brazilian reais).
- **👥 Table judge:** one chat for the whole table, opened on the phone with a 4-letter code.
- **🎙️ Voice:** dictate the question and listen to the answer.
- **🔗 Remote access:** the whole app on your phone, through a Tailscale link with login and password.
- **🌐 Language:** screens and answers in Portuguese or English, each person's choice.

## Getting started

You need Python 3.11 or newer (tested on 3.11 and 3.13) and an API key from Gemini, OpenAI or Claude.

1. Download the project and install the dependencies:

   ```bash
   git clone https://github.com/enzolfernandes/azorius
   cd azorius
   pip install -r requirements.txt
   ```

2. (Optional) Create a `.env` file in the project folder so you don't have to retype the key:

   ```
   LLM_PROVIDER=gemini        # or "openai" or "claude"
   GOOGLE_API_KEY=...         # if gemini
   OPENAI_API_KEY=...         # if openai
   ANTHROPIC_API_KEY=...      # if claude
   GROQ_API_KEY=...           # optional: more accurate dictation (see Voice)
   ```

3. Open the app. On Windows, create the shortcut and use it from then on (see [On Windows](#on-windows-without-a-terminal)):

   ```bash
   python scripts/create_shortcut.py
   ```

   On other systems:

   ```bash
   streamlit run app.py
   ```

4. The app opens in Portuguese. To switch, open **Ajustes** (the last item in the menu) and pick **English**
   under **Idioma / Language**.

5. With no key in `.env`, open **Settings**, choose the provider, paste the key and click **Apply**.
   That key is only valid for the open session and is not written to disk.

The first time, the app downloads the Comprehensive Rules and builds the search index, which takes a few
minutes per provider. After that it checks once a week for a new version and reindexes only what changed.
To check right away, run `python scripts/setup_rules.py`.

## On Windows, without a terminal

The **Azorius** shortcut on the Desktop opens the app in the browser and leaves an icon in the tray, next
to the clock. Windows usually hides new icons behind the **^** arrow; drag it to the bar if you want to
see it all the time.

- **Click the icon:** opens the app in the browser. Closing the browser tab does not close Azorius, and remote access stays up.
- **Restart the server** (right click): closes and reopens only the server, at the same address, and rereads `.env`. Open tabs reconnect. Rooms and answers in progress are lost, and it asks first.
- **View error log** (right click): what used to show in the terminal, in `data/logs/azorius.log`. The previous run's log sits beside it, in `azorius-anterior.log`.
- **Start with Windows** (right click): off by default. When on, Azorius starts with the computer, with only the icon and without opening the browser; the public link comes back with it if it was on.
- **Close Azorius** (right click): takes the link down and shuts everything. If a room is open or an answer is being written, it asks first.
- **If the app stops by itself,** a notice shows up and a click on the icon opens it again.
- **Shortcut clicked again:** goes back to the Azorius that is already open, without opening another.

If you move the project folder, run `python scripts/create_shortcut.py` again and turn
**Start with Windows** back on.

## Judge

Write the question naming the cards, naturally:

> If I control Doubling Season and use Vraska, Golgari Queen's -2 ability, how much loyalty does she lose?

- **Cards:** it accepts nicknames and Portuguese names. To force an exact English name, use `[[double brackets]]`.
- **Answer:** question and answer in bubbles. The cards from the question show on top and the verdict right below. The explanation starts closed and cites the rules used.
- **Cards looked up:** the cards from the whole conversation stay in a column on the left; on the phone, under the Cards button. The same goes for the Table and Decks.
- **Check it:** tap a card name to see the art and a rule number to read the official text.
- **Sets, releases and metagame:** questions like "what's the best card in the Dune Secret Lair?" use Scryfall's card list and up to 3 web searches, with the sources at the end of the explanation. With Gemini there is no web search, only the list.
- **Rules questions** are answered without the web.
- **No waiting on the screen:** the answer keeps going if you switch tabs, change the look or close the browser. It stays in the history (☰), under **Generating now**, from the start. Only closing Azorius interrupts it; the conversation then offers **Try again**. The ☰ shows on every tab: in Settings, with all conversations; on the others, with that tab's conversations and whatever is being generated. The Table conversation is saved too, read-only once the room closes.

**Accuracy:** on 23 December 2026, with Claude and in Portuguese, the judge got all 29 questions of the
evaluation right, and the search found the right rule in 27. It was a single run, with yes-or-no
questions; Gemini, OpenAI and answers in English were not measured.

**Cost:** on the same day, also with Claude, each rules question cost US$ 0.03 to 0.04 and each question
with web research, US$ 0.10 to 0.19.

## Decks

Open **Decks** and choose the flow:

| Flow | What you provide | What you get |
| --- | --- | --- |
| **Build from scratch** | What you want, in conversation | Card packages in steps: synergy, ramp, draw, removal, wipes and lands |
| **Improve a list** | A finished deck | What the deck is missing and suggested swaps; whatever comes under `# Cuts` leaves it |
| **Change Bracket** | A finished deck and the Bracket you want | The swaps to get there, each with its reason |
| **Quick build** | Commander, Bracket and budget | The complete list |

- **Finished deck:** paste the list (Archidekt, Moxfield, Arena or `Nx Name`) or use the link of a public Archidekt deck. **Change Bracket** also starts from the conversation's deck.
- **Card choice:** in the first two flows it is the AI's, which reads the official notes. In **Change Bracket** and **Quick build** it is a calculation in Python, with no AI and without those notes.
- **On screen:** the deck shows beside the conversation; on the phone, switch between **Conversation** and **Deck**.
- **Export:** use **Download list**, **Copy list** or **Take to Archidekt**, which you paste into *Import cards*.

Reference composition (~99 cards): lands 35–38, ramp 10–12, draw 10, removal 10–12, board wipes 3–4, synergy/theme 25–30.

### Prices

Prices are always in Brazilian reais (R$). The app looks the price up on LigaMagic, a Brazilian card
marketplace. Without it, it estimates from the day's dollar rate (PTAX, from Brazil's Central Bank) and
says on screen that it is an estimate. On 23 December 2026 LigaMagic was blocking the app with an
anti-bot check, so in practice the prices are estimates.

In a sample of 20 cards from the same day (`evals/ligamagic_sample.csv`), the estimate was off by 21% per
card at the median and added up to 10% more in total. Single cards can be much further off.

### How Quick build chooses

- **Card score:** popularity in Commander (Scryfall/EDHREC) plus synergy with the themes and tribes read from the commander's text.
- **Bracket:** limits Game Changers, fast mana, extra turns and land destruction, and sets the mana curve. It does not yet check two-card combos or the deck's pace, so a Bracket 1 request comes out at the pace of a 2. **Change Bracket** checks both.
- **Budget:** it is only a limit. If the sum goes over, the card that saves the most per point lost leaves.

### How Change Bracket decides

- **Today's bracket:** the higher of two floors, the cards' and the pace's. The cards' floor follows Wizards' announcement of 14 December 2026 (Game Changers, fast mana, extra turns, land locks and two-card combos). The pace floor is what separates 1 from 2, which have the same card limits.
- **Pace:** 300 simulated games with no opponent estimate on which turn the deck threatens to win. From turn 10 on it is Bracket 1; from 7.5 to 10, 2; from 6 to 7.5, 3; from 4.5 to 6, 4; before that, 5. The method and the ranges are the ones [CommanderBracket](https://commanderbracket.app) describes publicly; the simulation is ours, calibrated with 60 official preconstructed decks, and does not query their site.
- **Going down:** what the bracket doesn't accept leaves, and a card with the same role comes in. If the deck is still too fast, the cards that speed it up the most give way to slower on-theme cards, only until it reaches the bracket. In a combo, the piece that breaks the most combos leaves; the commander never leaves.
- **Going up:** first comes what makes the list belong to the requested bracket (for example, four Game Changers for 4), by whichever path fits the price limit; the rest of the money goes to stronger cards. If it doesn't fit, the app swaps nothing and says how much it would cost. The deck's combo pieces stay. Cards that lock lands or ask for a deck built around them (Thassa's Oracle, Underworld Breach) are not suggested.
- **Combos:** the list goes to [Commander Spellbook](https://commanderspellbook.com) before and after the swaps. If it doesn't answer, the app says it didn't check.
- **Limits of the estimate:** it ignores mana colors and opponents, and only the table knows the deck's intent. The answer warns when the pace lands near the line.

## Look and conversations

**Settings** has three looks, named after the columns of the Azorius Senate: **Sova** (blue bar),
**Lyev** (blue across the whole screen) and **Jelenn** (decree frame). Each has light colors, dark colors or
the same as the device, and remembers its own choice. The table judge's room and the entry screen follow the
chosen look.

Judge and Decks conversations are saved on your computer, in `data/conversations/`, and reopen from the ☰
menu in the corner. The list goes by date, with the current one highlighted; the ⋯ button renames or deletes,
and the search shows up when there are more than 8 conversations.

## Language

In **Settings → Idioma / Language**, choose **Português** or **English**. Portuguese is the default.

- **What changes:** the screens, the tray menu and the answers from the Judge and Decks. The **Listen** button uses the voice of the language the answer was written in, and dictation expects speech in the chosen language.
- **Saved conversations:** they stay in the language they were written in. Only the frame of the screen changes.
- **Guests and the entry screen:** each device picks its own, with the **English** / **Português** link at the entrance or at the top of the room, without changing the administrator's or anyone else's. In the room, the judge answers in the language of whoever asked.
- **What doesn't change:** prices stay in R$, and card names and the rules text stay in English, as they officially are.
- **Evaluation:** the judge was measured in Portuguese only. In English it uses the same instructions, with a request to answer in English, and has not been measured yet.

## Voice

It works in the Judge, in Decks and in the table judge's room, for guests too.

- **Dictate:** tap the microphone in the message field, speak (up to 90 seconds) and confirm. The text shows
  in the field for you to check before sending. Card names can come out wrong when you dictate in
  Portuguese, except for very common ones and those already named in the conversation. Transcription has two paths:
  - **On the Azorius computer (default):** no key, and the audio doesn't leave it. The first dictation
    downloads the model (460 MB); after that it is loaded when the app opens and takes about 400 MB of memory.
  - **On [Groq](https://console.groq.com/keys):** with `GROQ_API_KEY` in `.env`. It uses a larger model
    (Whisper large-v3), which made half as many errors in our tests with synthetic speech. The
    audio, including the guests', goes to Groq. With no internet or at the free limit, dictation falls back
    to the computer.
- **Listen:** reads the answer with the device's voice. In the Judge it reads the verdict and, if the
  explanation is open, that too. In Decks it skips the card lists.

The browser only allows the microphone on a secure address: the Tailscale link or the computer itself.

## Remote access

Once, on the computer where the app runs:

1. Open **Settings → Remote access** and create a login and a password (at least 10 characters).
2. Turn on **Public link on** and keep the address that shows up. It is the same every time the app opens.

On your phone or on another network, open the address and sign in: the whole app shows up, and the device
stays signed in for 30 days. The link works while the computer is on with Azorius open, drops when the app
closes and comes back by itself when it opens again.

What protects your key and your conversations:

- **A gate before the app:** with no password or code, the visitor gets only the entry screen. The app's
  pages, files and connections are refused.
- **Password:** only its cryptographic hash is kept, in `data/access.json`. It can only be created or
  changed on the computer itself, where the app opens without a password; if you forget it, just change it there.
- **Attempts:** 10 errors in 10 minutes block the address; 100 errors in total hold back new logins
  for 10 minutes, without dropping anyone who is already in.
- **Lost device:** **Sign out all devices**, or changing the password, ends every access.
- **Tailscale only:** the app does not serve the local network directly; at home, use the same link.

**Tailscale requirements (once):** it installed and connected on this computer, with HTTPS and
[Funnel](https://tailscale.com/docs/features/tailscale-funnel) enabled on the account. If the Funnel
permission is missing, the screen shows the address to enable it. The app uses port 8443 (or 10000, if
that one is taken) and does not touch whatever is already published on other ports.

## Table judge

1. With the public link on, open **Table**, say your name and click **Open room**.
2. Send the link and the code to the guests. They install nothing: they choose **Guest**,
   type the code and a name. Each one can switch the language with the link below the form.
3. Talk right there. At the end, click **Close room**.

A guest sees only the room's chat, with no Judge, Decks, Settings or saved conversations. They are out when
the room is closed or expires. 10 wrong codes in 10 minutes block the address, and 100 in total lock the
door. Spending is limited: one answer at a time, a cap of questions per room and 100 a day adding up all
rooms. The conversation is saved only on your computer, in the history (☰), and the screen tells the guests
so. For them, it is gone when the room closes.

## Development

### Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use no API key.

### Measuring the judge

With the key in `.env`:

```bash
python scripts/evaluate_judge.py --limite 5   # short test
python scripts/evaluate_judge.py              # all questions
python scripts/evaluate_judge.py --so-busca   # only the rules search
```

The evaluation always runs in Portuguese. It spends credits: two LLM calls per question, or one with
`--so-busca`. The script shows how often the right rule was found, the answer was right and the judge
cited a rule it was not given. The details go to `data/evals/`. Questions whose rule changed in the
official document are left out of the count and listed.

### Architecture

The judge uses RAG (Retrieval-Augmented Generation): it searches the rules in a ChromaDB index and hands
them to the model together with the cards. With Claude, the index embeddings are local (MiniLM).

The screens live in `ui/` and the logic in `services/`, with no Streamlit import at all. The tone of the
answers is in `RESPONSE_STYLE`, in `services/llm_engine.py`. What is left to do is in [ROADMAP.md](ROADMAP.md)
(in Portuguese). The code, its comments and the prompts are in Portuguese.

<details>
<summary>What each file does</summary>

- `app.py` — starts the server: brings together the gate, the screens and the public link.
- `azorius.pyw` — opens the app on Windows without a terminal, with a tray icon.
- `services/` — pure modules, with no Streamlit import:
  - `config.py` — provider/key validation (UI or `.env`).
  - `providers.py` — provider factory (LLM + embeddings), the single point of dependency injection.
  - `rules_setup.py` — Comprehensive Rules download and weekly check for a new version.
  - `scryfall_api.py` — card lookups and the Commander pool on the Scryfall API.
  - `deck_engine.py` — quick build (candidates, prices, final list) and price tools.
  - `deck_selection.py` — card scores, bracket curve and swaps to fit the budget.
  - `deck_themes.py` / `card_roles.py` / `deck_brackets.py` — commander themes, card role and bracket limits.
  - `decklist_parse.py` / `deck_upgrade.py` — list parsing and upgrade audit.
  - `deck_assembly.py` / `deck_composition.py` — the deck that builds up in the conversation and the reference composition.
  - `card_preview.py` — card names and rule numbers that open on tap.
  - `bracket_change.py` / `bracket_swaps.py` — raise or lower a finished deck's bracket, with the reason for each swap.
  - `deck_speed.py` — estimated turn on which the list threatens to win.
  - `spellbook.py` — two-card combos and restricted cards, through the Commander Spellbook API.
  - `archidekt.py` — imports a public deck by link and exports in Archidekt's format.
  - `ligamagic_prices.py` — BRL prices (disk cache) with graceful degradation.
  - `prices.py` — chooses between the real price and the estimate; day's dollar rate with cache and fallback.
  - `mana_symbols.py` — `{C}`, `{W/U}`, `{T}` etc. → Scryfall SVG icons in the UI.
  - `conversations.py` — local persistence of chats (Judge / Deckbuilder).
  - `generation.py` / `answers.py` — answers in the background, one per conversation, and the steps of the Judge and of each Decks flow.
  - `vector_db.py` — rules index in ChromaDB: searches by sub-rule and returns the whole rule.
  - `judge_eval.py` — judge evaluation with questions whose answer is known.
  - `llm_engine.py` — judge prompt, the Deckbuilder's agentic chat and streaming.
  - `research.py` — questions outside the rules: the set's card list and web research, with sources.
  - `table_room.py` — table judge room: code, names, question queue and limits.
  - `table_history.py` — keeps the room's conversation in the owner's history.
  - `table_judge.py` — the judge's answer for the room, with the same steps as the Judge tab.
  - `dictation.py` — dictation: microphone recording to text, on Groq or on the PC itself;
    `groq_speech.py` — the call to Groq.
  - `owner_login.py` — the owner's login and password, signed-in devices and attempt limit.
  - `desktop.py` — starts and stops the server for the tray, keeps the log and prevents opening twice.
  - `startup.py` — turns starting with Windows on and off.
  - `public_link.py` / `funnel.py` — open and close the Tailscale link together with the app.
  - `access.py` — tells who is on the PC itself from who arrives through the link.
  - `i18n.py` / `i18n_en.py` — each visitor's language and the English translations; texts are written in Portuguese in the code, inside `t()`.
- `ui/` — screens, with no business logic:
  - `gate.py` — the gate that runs before Streamlit: entry screen, password and room code.
  - `visitors.py` — who is using each tab: owner, guest or nobody.
  - `language.py` — the open tab's language and the link to switch it.
  - `app_page.py` — Judge, Decks and Settings; `access_panel.py` — remote access settings.
  - `table_panel.py` / `table_room.py` — the table panel and the shared chat.
  - `skins.py` / `blocks.py` — colors, fonts, logo and ornaments of the three looks and the screen blocks.
  - `background.py` — short waits (dictation, import) that survive a tab switch.
  - `rules.py` — official rules text for reading on screen.
  - `tray.py` — the Windows tray icon and its menu.
  - `voice.py` / `speech.py` — message field with microphone and the Listen button.
- `scripts/create_shortcut.py` — creates the Windows shortcut on the Desktop.
- `scripts/setup_rules.py` — automatic download of the official Comprehensive Rules file (.txt).
- `scripts/evaluate_judge.py` — runs that evaluation (questions in `evals/judge_questions.json`).
- `data/` — downloaded rules and persistent vector database (generated locally).

</details>

## My contribution and status

My history records the [separation of configuration and providers](https://github.com/enzolfernandes/azorius/commit/2c2d69c830689bec80dbc3a85196ac3fe167951f) and the [handling of card and query history](https://github.com/enzolfernandes/azorius/commit/f7b5f69a6665e9bb5e5d37f2921c58a9713a3cba). The SDKs, models, ChromaDB and data queried are external dependencies and services.

The project is a prototype. Context retrieval helps ground the answers, but does not guarantee they are correct: check the rule cited and its version when judging an answer.

Fan project, not affiliated with Wizards of the Coast.

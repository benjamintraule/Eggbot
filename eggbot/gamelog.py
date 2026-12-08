"""Journal du jeu Platinum Together : reconnaître le Pokémon rencontré SANS lire l'écran.

Le jeu écrit un journal dans %LOCALAPPDATA%\\PlatinumTogether\\Game\\logs\\session-AAAAMMJJ-HHMMSS.log (un fichier par lancement du jeu).
Lignes utilisées :
  « WILD     shiny chance 2 in 8192 for species 396 at level 4 »   -> rencontre : espèce n° 396, niveau 4 (écrite au début du combat)
  « FAINT    battler 1 state 0 »                                     -> le Pokémon adverse tombe K.O.
  « UI       Y wheel: used item 431 (1) »                            -> le Poké Radar vient d'être utilisé (objet 431)
  « DISPLAY  context battle » / « context field »                    -> entrée en combat / retour sur la carte
Le journal ne dit PAS si le Pokémon est shiny (seulement la chance) : l'étoile reste détectée à l'écran.

Numéros d'espèce : ce sont les numéros INTERNES du jeu.
  1 à 493   = Pokédex national (générations 1 à 4) ; noms lus dans le jeu : lang\\names\\<langue>.tsv (code 412), tels qu'affichés.
  512 à 630 = Pokémon « modernes » ajoutés par Platinum Together (le jeu les affiche en anglais) : table MODERN_NAMES ci-dessous,
              extraite de Platinum.exe (même ordre que dans le jeu ; vérifiée sur les rencontres des journaux : 539 FROAKIE,
              577 CHESPIN, 584 TEPIG, 594 TYNAMO, 618 DRAMPA, 624 GLIMMET, 628 FRIGIBAX...).
Ne dépend ni de Windows ni de tkinter : tests/test_gamelog.py.
"""
import glob
import os
import re

MODERN_NAMES = {
    512: 'VICTINI', 513: 'SNIVY', 514: 'SERVINE', 515: 'SERPERIOR', 516: 'OSHAWOTT', 517: 'DEWOTT', 518: 'SAMUROTT',
    519: 'COTTONEE', 520: 'WHIMSICOTT', 521: 'SANDILE', 522: 'KROKOROK', 523: 'KROOKODILE', 524: 'ZORUA', 525: 'ZOROARK',
    526: 'LITWICK', 527: 'LAMPENT', 528: 'CHANDELURE', 529: 'AXEW', 530: 'FRAXURE', 531: 'HAXORUS', 532: 'DEINO',
    533: 'ZWEILOUS', 534: 'HYDREIGON', 535: 'LARVESTA', 536: 'VOLCARONA', 537: 'RESHIRAM', 538: 'ZEKROM', 539: 'FROAKIE',
    540: 'FROGADIER', 541: 'GRENINJA', 542: 'FLETCHLING', 543: 'FLETCHINDER', 544: 'TALONFLAME', 545: 'HONEDGE', 546: 'DOUBLADE',
    547: 'AEGISLASH', 548: 'SWIRLIX', 549: 'SLURPUFF', 550: 'TYRUNT', 551: 'TYRANTRUM', 552: 'SYLVEON', 553: 'HAWLUCHA',
    554: 'GOOMY', 555: 'SLIGGOO', 556: 'GOODRA', 557: 'NOIBAT', 558: 'NOIVERN', 559: 'XERNEAS', 560: 'YVELTAL',
    561: 'WISHIWASHI', 562: 'MIMIKYU', 563: 'ROOKIDEE', 564: 'CORVISQUIRE', 565: 'CORVIKNIGHT', 566: 'HATENNA', 567: 'HATTREM',
    568: 'HATTERENE', 569: 'KUBFU', 570: 'URSHIFU', 571: 'SPRIGATITO', 572: 'FLORAGATO', 573: 'MEOWSCARADA', 574: 'TINKATINK',
    575: 'TINKATUFF', 576: 'TINKATON', 577: 'CHESPIN', 578: 'QUILLADIN', 579: 'CHESNAUGHT', 580: 'FENNEKIN', 581: 'BRAIXEN',
    582: 'DELPHOX', 583: 'AUDINO', 584: 'TEPIG', 585: 'PIGNITE', 586: 'EMBOAR', 587: 'DRILBUR', 588: 'EXCADRILL',
    589: 'VENIPEDE', 590: 'WHIRLIPEDE', 591: 'SCOLIPEDE', 592: 'SCRAGGY', 593: 'SCRAFTY', 594: 'TYNAMO', 595: 'EELEKTRIK',
    596: 'EELEKTROSS', 597: 'GOLETT', 598: 'GOLURK', 599: 'LITLEO', 600: 'PYROAR', 601: 'FLABEBE', 602: 'FLOETTE',
    603: 'FLORGES', 604: 'ESPURR', 605: 'MEOWSTIC', 606: 'INKAY', 607: 'MALAMAR', 608: 'BINACLE', 609: 'BARBARACLE',
    610: 'SKRELP', 611: 'DRAGALGE', 612: 'ZYGARDE', 613: 'DIANCIE', 614: 'CRABRAWLER', 615: 'CRABOMINABLE', 616: 'WIMPOD',
    617: 'GOLISOPOD', 618: 'DRAMPA', 619: 'MAGEARNA', 620: 'ZERAORA', 621: 'FALINKS', 622: 'CAPSAKID', 623: 'SCOVILLAIN',
    624: 'GLIMMET', 625: 'GLIMMORA', 626: 'TATSUGIRI', 627: 'DONDOZO', 628: 'FRIGIBAX', 629: 'ARCTIBAX', 630: 'BAXCALIBUR',
}

_WILD = re.compile(r"\bWILD\s+shiny chance (\d+) in (\d+) for species (\d+) at level (\d+)")
_FAINT = re.compile(r"\bFAINT\s+battler 1 state 0\b")
_RADAR = re.compile(r"\b(?:Y wheel: used item|bag page: use item) 431\b")      # Poké Radar : roue Y OU sac
_CONTEXT = re.compile(r"\bDISPLAY\s+context (battle|field)\b")
_CATCH = re.compile(r"\bCATCH\s+caught battler \d+ slot \d+ species (\d+)")
_RARE_AT = re.compile(r"\bRARE\s+rare grass at \d+,\d+: species (\d+) from")      # Doux Parfum sur une herbe rare : espèce de la case
_MENU = re.compile(r"\bUI\s+keys: a page\b")                                       # un menu s'ouvre (choix de l'action du tour...)
_ACTION = re.compile(r"\b(?:BATTLE\s+move \d+ stood still|CATCH\s+ball \d+ from battler)")   # une action du tour se joue
_EGG = re.compile(r"\bWISH\s+an Egg is waiting at the Day-Care")
_names_cache = {}


def game_dir() -> str:
    try:
        from . import config
        d = getattr(config, "GAME_DIR", "")
        if d:
            return d
    except Exception:
        pass
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), "PlatinumTogether", "Game")


def _names(lang: str = None) -> dict:
    """Noms des Pokémon n° 1 à 493, tels que le jeu les affiche dans sa langue (lang\\names\\fr.tsv)."""
    if lang is None:
        try:
            from . import config
            lang = getattr(config, "GAME_LANG", "fr") or "fr"
        except Exception:
            lang = "fr"
    key = (game_dir(), lang)
    if key not in _names_cache:
        out = {}
        try:
            with open(os.path.join(key[0], "lang", "names", f"{lang}.tsv"), encoding="utf-8") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) >= 3 and parts[0] == "412" and parts[1].isdigit():
                        out[int(parts[1])] = parts[2]
        except OSError:
            pass
        _names_cache[key] = out
    return _names_cache[key]


def species_name(n: int) -> str:
    """Nom affiché par le jeu pour l'espèce n° n (numéro interne), ou « n°N » si inconnu."""
    if n in MODERN_NAMES:
        return MODERN_NAMES[n]
    return _names().get(n, f"n°{n}")


def parse_line(line: str):
    """Événement d'une ligne du journal, ou None : ("rencontre", espèce, niveau) / ("ko",) / ("radar",) / ("combat",) / ("carte",) /
    ("capture", espèce) quand un Pokémon sauvage est attrapé / ("oeuf",) quand le monsieur de la Pension a un nouvel œuf /
    ("herbe_rare", espèce de la case) juste avant un combat sur herbe rare (l'espèce AVANT le tirage d'évolution)."""
    m = _WILD.search(line)
    if m:
        return ("rencontre", int(m.group(3)), int(m.group(4)))
    m = _CATCH.search(line)
    if m:
        return ("capture", int(m.group(1)))
    m = _RARE_AT.search(line)
    if m:
        return ("herbe_rare", int(m.group(1)))
    if _ACTION.search(line):
        return ("action",)
    if _MENU.search(line):
        return ("menu",)
    if _EGG.search(line):
        return ("oeuf",)
    if _FAINT.search(line):
        return ("ko",)
    if _RADAR.search(line):
        return ("radar",)
    m = _CONTEXT.search(line)
    if m:
        return ("combat",) if m.group(1) == "battle" else ("carte",)
    return None


def parse_chance(line: str):
    """Chance shiny écrite au début du combat : (a, b) pour « shiny chance a in b », ou None. Elle monte avec la chaîne du radar."""
    m = _WILD.search(line)
    return (int(m.group(1)), int(m.group(2))) if m else None


def latest_log(gdir: str = None):
    files = glob.glob(os.path.join(gdir or game_dir(), "logs", "session-*.log"))
    return max(files, key=os.path.getmtime) if files else None


class LogWatcher:
    """Suit le journal du jeu en direct : ne lit que les lignes ajoutées depuis sa création (ou depuis le dernier poll).
    Passe tout seul au nouveau fichier si le jeu est relancé."""

    def __init__(self, gdir: str = None):
        self.gdir = gdir or game_dir()
        self.path = latest_log(self.gdir)
        self.pos = os.path.getsize(self.path) if self.path else 0
        self._rest = ""
        self.last_encounter = None          # (espèce, niveau) de la dernière rencontre vue
        self.last_chance = None             # (a, b) : « shiny chance a in b » de la dernière rencontre
        if self.path:                       # dernière rencontre DÉJÀ écrite (mode lancé en plein combat) : on relit la fin du fichier
            try:
                with open(self.path, "rb") as f:
                    f.seek(max(0, self.pos - 400_000))
                    for line in f.read().decode("utf-8", "replace").split("\n"):
                        e = parse_line(line)
                        if e and e[0] == "rencontre":
                            self.last_encounter = (e[1], e[2])
            except OSError:
                pass

    @property
    def available(self) -> bool:
        return self.path is not None

    def poll(self) -> list:
        """Nouveaux événements depuis le dernier appel (liste, dans l'ordre)."""
        newest = latest_log(self.gdir)
        if newest and newest != self.path:
            self.path, self.pos, self._rest = newest, 0, ""
        if not self.path:
            return []
        try:
            size = os.path.getsize(self.path)
            if size < self.pos:
                self.pos = 0
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                data = f.read()
            self.pos += len(data)
        except OSError:
            return []
        text = self._rest + data.decode("utf-8", "replace")
        lines = text.split("\n")
        self._rest = lines.pop()                     # dernière ligne peut-être incomplète
        events = [e for e in (parse_line(l) for l in lines) if e]
        for l in lines:
            ch = parse_chance(l)
            if ch:
                self.last_chance = ch
        for e in events:
            if e[0] == "rencontre":
                self.last_encounter = (e[1], e[2])
        return events

    def wait_encounter(self, timeout: float = 3.0, poll: float = 0.05):
        """Attend la ligne de rencontre du combat qui commence. (espèce, niveau) ou None."""
        import time
        end = time.perf_counter() + timeout
        while True:
            for e in self.poll():
                if e[0] == "rencontre":
                    return (e[1], e[2])
            if time.perf_counter() >= end:
                return None
            time.sleep(poll)

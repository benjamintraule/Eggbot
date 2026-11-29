"""Réglages du bot. Tout se modifie ici, ou dans config.json (à côté du script / de l'exe) sans toucher au code :
    {"GAME_SPEED": 3, "EGGS_PER_BATCH": 10, "BACKGROUND_MODE": false}
Les valeurs de config.json écrasent celles de ce fichier."""
import os
import sys
import json
import shutil

# ----- Dossiers -----
# RESOURCE_DIR = ce qui est LIVRÉ avec le programme (images « templates », fichiers par défaut) : en lecture seule.
# DATA_DIR     = ce que le programme ÉCRIT (calibrations, réglages, journaux, captures de debug) : toujours inscriptible.
# Lancé depuis les sources, les deux sont le dossier du projet. Lancé depuis l'exe (PyInstaller), RESOURCE_DIR est le dossier
# d'extraction du programme et DATA_DIR est le dossier de l'exe (ou %APPDATA%\PokemonEggBot s'il n'est pas inscriptible).
FROZEN = bool(getattr(sys, "frozen", False))
_PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESOURCE_DIR = getattr(sys, "_MEIPASS", _PROJECT_DIR) if FROZEN else _PROJECT_DIR


def _writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".write_test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def _pick_data_dir() -> str:
    forced = os.environ.get("EGGBOT_DATA_DIR")           # pour les tests / une installation personnalisée
    if forced:
        os.makedirs(forced, exist_ok=True)
        return forced
    if not FROZEN:
        return _PROJECT_DIR
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    if _writable(exe_dir):
        return exe_dir
    fallback = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "PokemonEggBot")
    os.makedirs(fallback, exist_ok=True)
    return fallback


DATA_DIR = _pick_data_dir()
SCRIPT_DIR = DATA_DIR                                    # ancien nom, utilisé par tous les modules pour leurs fichiers JSON
TEMPLATES_DIR = os.path.join(RESOURCE_DIR, "templates")
LOG_DIR = os.path.join(DATA_DIR, "logs")
DEBUG_DIR = os.path.join(DATA_DIR, "debug")
# Code source de ce fichier : settings.py le relit pour recalculer les durées quand on change la vitesse du jeu dans le HUD.
SOURCE_FILE = os.path.join(RESOURCE_DIR, "eggbot", "config.py")
if not os.path.exists(SOURCE_FILE):
    SOURCE_FILE = os.path.abspath(__file__)


def _install_defaults() -> None:
    """Premier lancement : copie les fichiers par défaut livrés (calibrations, trajets, règles...) dans DATA_DIR, sans JAMAIS écraser les tiens."""
    src = os.path.join(RESOURCE_DIR, "defaults")
    if os.environ.get("EGGBOT_NO_DEFAULTS") or not os.path.isdir(src) or os.path.abspath(src) == os.path.abspath(DATA_DIR):
        return
    for name in os.listdir(src):
        dst = os.path.join(DATA_DIR, name)
        if not os.path.exists(dst):
            try:
                shutil.copyfile(os.path.join(src, name), dst)
            except OSError:
                pass


_install_defaults()


def _read_json(name: str) -> dict:
    path = os.path.join(SCRIPT_DIR, name)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception as e:                      # fichier mal formé : on l'ignore mais on le dit
        print(f"({name} ignoré : {e})")
        return {}


def _load_overrides() -> dict:
    """config.json (écrit à la main) puis live_settings.json (écrit par le HUD : il gagne en cas de doublon)."""
    data = _read_json("config.json")
    data.update({k: v for k, v in _read_json("live_settings.json").items() if not k.startswith(("rt:", "lc:"))})
    return data


_O = _load_overrides()

# ============================ RÉGLAGES ============================
# Mode arrière-plan : les touches sont envoyées directement à la fenêtre du jeu (PostMessage) et l'écran est lu
# directement dans la fenêtre (PrintWindow), donc le bot continue même si tu cliques ailleurs / si Chrome est devant.
# Limites : la fenêtre du jeu ne doit pas être réduite dans la barre des tâches, et le jeu doit accepter les touches
# envoyées par messages Windows. Si le perso ne bouge pas du tout, mets BACKGROUND_MODE = False (ancien comportement).
BACKGROUND_MODE = True
WINDOW_TITLE = "Platinum Together"

KEYS = {"up": "up", "down": "down", "left": "left", "right": "right",   # flèches
        "a": "e",        # Parler / Choisir
        "b": "x",        # Retour / Courir
        "inv": "i"}      # Inventaire (mode Chasse herbes miel)

# Vitesse du jeu. Toutes les durées de déplacement ci-dessous ont été réglées en x3 (BASE_SPEED).
# Mets GAME_SPEED = 3 pour revenir au réglage d'origine, 4 pour le x4.
GAME_SPEED = _O.get("GAME_SPEED", 4)
BASE_SPEED = _O.get("BASE_SPEED", 3)
TIME_K = BASE_SPEED / GAME_SPEED     # facteur appliqué aux durées de déplacement (x4 : 0.75, donc 25 % plus court)
REF_SPEED = 4                        # vitesse pour laquelle les PAUSES fixes de ce fichier (dialogues, menus, reset...) ont été réglées
SPEED_SCALE_PAUSES = True            # True = ces pauses sont multipliées par REF_SPEED / GAME_SPEED (x2 : deux fois plus longues ; x4 : inchangées).
                                     # Les déplacements, eux, suivent TIME_K. Se change aussi en direct depuis le HUD (sélecteur de vitesse).

RIDE_SECONDS = 2.0 * TIME_K       # durée d'un trajet (aller ou retour) sur ta ligne droite
RIDE_SETTLE_SECONDS = 0.6 * TIME_K   # après chaque aller-retour : laisse le personnage s'arrêter et l'écran
                            # se stabiliser AVANT de regarder si le monsieur a un oeuf
RIDE_UP_EXTRA_SECONDS = 0.0   # après chaque aller-retour : on remonte un peu plus haut (compense la dérive vers le sud
                            # pour que le monsieur reste visible). 0.0 = aucun ajout ; augmente si le monsieur sort encore du cadre.
RIDE_PAUSE_SECONDS = 0.1 * TIME_K    # pause à chaque bout du trajet (0.0 = aucune pause)
RIDE_DRIFT_UP_SECONDS = 0.5 * TIME_K   # si le monsieur est hors cadre au recalage : il est ~1/2 aller plus au nord,
                            # on remonte de cette durée avant de relancer la recherche (au lieu d'aller au mur, vers le sud)
EGG_CHECK_WINDOW = 2.0 * TIME_K      # le bot observe le monsieur pendant ce temps (s) au point de départ avant de conclure
                            # (le sprite du monsieur met un moment à se mettre à jour)
EGG_NORMAL_CONFIRM_SECONDS = 0.8 * TIME_K   # si le monsieur reste clairement "à sa place normale" pendant ce temps (s),
                            # on conclut "pas d'oeuf" sans attendre la fin de EGG_CHECK_WINDOW (pause plus courte)
EGG_SAMPLE_DELAY = 0.0      # pause entre deux captures pendant l'observation (0 = en rafale, le plus rapide possible)
EGG_VOTES_NEEDED = 2        # nombre de captures "de côté" nécessaires pour conclure que le monsieur a un oeuf
EGG_WATCH_WHILE_RIDING = True   # True = le monsieur est surveillé PENDANT les allers-retours (toute la hauteur du jeu) : le bot ne
                            # revient au point de départ que lorsqu'il le voit avec un oeuf. False = ancien comportement
                            # (arrêt au point de départ avant chaque aller-retour pour regarder le monsieur).
EGG_RIDE_HITS = 2           # nombre de captures « de côté » d'affilée pour déclencher en roulant (plus haut = moins de fausses alertes)
EGG_RIDE_STATE_MIN = 0.50   # score minimal du monsieur « de côté » en roulant (le décor change, donc un peu plus bas que EGG_STATE_MIN)
EGG_CHECK_AT_START = True       # True = au démarrage (et à la reprise), au point de départ, le bot regarde d'abord si le monsieur a un oeuf
                            # et le prend directement avant le premier aller-retour.
EGG_RIDE_AXIS_FIRST = "y"   # prise d'oeuf en pleine ligne : "y" = on se place d'abord le long de la ligne (vertical) puis on se décale vers le
                            # monsieur ; "x" = d'abord le décalage de côté ; None = l'axe le plus éloigné d'abord (ancien comportement, zigzags).
EGG_RIDE_LOCATE_ASIDE = True  # True = pour rejoindre le monsieur après l'avoir vu en roulant, on utilise la MÊME détection que la surveillance (templates
                            # « de côté », sans miroirs) : fiable à toutes les positions. False = reconnaissance classique (locate_man).
EGG_RIDE_FIND_CONF = 0.5     # seuil de reconnaissance du monsieur quand on va le rejoindre juste après l'avoir vu en roulant (plus souple que MAN_CONF :
                            # il peut être coupé par le bord de l'écran). Si le bot fonce sur un mauvais endroit, remonte à 0.55.
EGG_RIDE_STOP_SETTLE = 0.45  # après avoir repéré l'oeuf : pause (s) pour que le vélo s'arrête complètement avant de mesurer la position
EGG_TAKE_IMMEDIATELY = True   # True = dès que le monsieur est vu avec un oeuf en roulant, le bot s'arrête et va le prendre
                            # directement. False = ancien comportement (retour au point de départ + nouvelle observation avant).
EGG_FINISH_DOWN_LEG = True  # True = si le monsieur est vu avec un oeuf pendant le RETOUR vers le point de départ (encore avant sa place), le bot ne freine pas :
                            # il finit le retour, qui s'arrête de lui-même PILE au point de départ (le vélo glisse ~650 px après avoir lâché la touche, impossible
                            # de freiner pile). False = arrêt immédiat dans tous les cas.
EGG_STOP_TOL_PX = 20        # tolérance (px) : le monsieur doit être au moins aussi bas que ça sous sa place de départ pour compter comme « en approche »
EGG_RIDE_STRONG_MIN = 0.70  # en roulant : si le score « de côté » dépasse ça, le bot déclenche dès UNE capture (au lieu de EGG_RIDE_HITS). Réactivité maximale ;
                            # si tu as des fausses alertes, monte à 0.8 ou mets 1.0 (= désactivé).
EGG_RIDE_ROI_MARGIN = 120   # largeur de la zone surveillée de chaque côté du monsieur (px ; toute la hauteur du jeu est surveillée). Moins = plus rapide.
                            # Si le monsieur sort de la zone, remets 250.
EGG_RIDE_HATCH_EVERY = 3    # le texte « Oh ! » n'est cherché qu'une capture sur N (il reste affiché longtemps) : plus de temps pour le monsieur
EGG_RIDE_SCALE = 0.5        # surveillance du monsieur en roulant : l'image et les templates sont réduits à cette échelle (0.5 = environ 10 fois
                            # moins de calcul). 1.0 = pleine résolution (ancien comportement). Si le monsieur n'est plus reconnu, essaie 0.7.
EGG_RIDE_STATS = True       # affiche « [surveillance] N captures en X s » après chaque aller-retour (pour voir la vitesse de détection)
EGG_ARM_ON_NORMAL = True    # True = après un oeuf pris, plus d'allers-retours obligatoires : le bot surveille dès le 1er aller et déclenche
                            # dès qu'il a revu le monsieur « à sa place normale » (sprite rafraîchi) puis « de côté » (nouvel oeuf).
                            # False = ancien comportement (EGG_REFRESH_TRIPS allers-retours sans surveiller).
EGG_ARM_FALLBACK_TRIPS = 2  # sécurité : si le monsieur n'est jamais revu « normal » (il a déjà un nouvel oeuf), la détection est armée
                            # d'office après ce nombre d'allers-retours. 1 = plus réactif (risque de fausse alerte si le sprite
                            # est encore périmé) ; 2 = comme l'ancien comportement dans le pire des cas.
EGG_REFRESH_TRIPS = 2       # après un oeuf pris : nombre d'allers-retours à faire AVANT de re-regarder le monsieur.
                            # Le jeu ne met à jour son sprite qu'après que tu t'es éloigné ; tant que ce n'est pas
                            # fait, il reste "de côté" même sans oeuf. Mets 3 si ça re-déclenche encore.

# Point de départ : avant de chercher l'oeuf, le bot marche dans cette direction
# jusqu'à être bloqué contre un mur/obstacle, pour toujours partir du même endroit.
# Choisis la direction où il y a un mur au bout de ta ligne : "up", "down", "left" ou "right".
HOME_DIRECTION = _O.get("HOME_DIRECTION", "down")
HOME_SECONDS = 5.0 * TIME_K       # doit être plus long que ta ligne entière

# Si le monsieur est hors écran, après s'être collé au mur le bot avance dans la direction
# opposée au mur, par petits pas, jusqu'à le voir apparaître.
OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}
SEARCH_DIRECTION = OPPOSITE[HOME_DIRECTION]
SEARCH_STEP_SECONDS = 0.57 * TIME_K   # durée d'un pas de recherche
SEARCH_MAX_STEPS = 7       # nombre maximum de pas avant d'abandonner
# Fin de session (retour au point de départ) : le bot va au mur (HOME_DIRECTION) puis fait ce nombre de pas
# (de SEARCH_STEP_SECONDS) vers le haut. Il ne cherche PAS le monsieur (plus de recherche en 24 pas).
END_WALL_STEPS = 3
END_FINE_TUNE = True        # True = après les pas, ajuste avec le monsieur s'il est visible (sans jamais le chercher)

# Retour au point de départ des allers-retours après avoir pris l'oeuf :
#   "route"  = rejoue un trajet que tu enregistres une fois (devant le monsieur -> point de départ).
#              Enregistrement : python egg_bot.py --record-return
#   "wall"   = se colle au mur (HOME_DIRECTION), puis avance RIDE_START_OFFSET_SECONDS
#              dans la direction opposée (seulement si le mur est sur ta ligne de vélo).
#   "vision" = se repère avec le monsieur (visible depuis ton point de départ, sur sa ligne).
#              Si le monsieur n'est pas visible, avance dans RETURN_BLIND_DIRECTION (jamais de retour au mur).
RETURN_MODE = "vision"
# Distance entre le mur et ton point de départ, en secondes de marche/vélo.
# 0.0 = ton point de départ est collé au mur. Sinon, augmente jusqu'à retomber sur ton point.
RIDE_START_OFFSET_SECONDS = 0.0
# Après le trajet "route" : recale la position avec le monsieur (visible depuis ton point de départ),
# sans jamais partir à sa recherche. Nécessite : python egg_bot.py --calibrate ride
RETURN_FINE_TUNE = True
# Mode "vision" : direction dans laquelle avancer si le monsieur n'est pas visible = le côté opposé au monsieur
# (ton départ est à droite du monsieur, donc "right").
RETURN_BLIND_DIRECTION = "right"
# Retour au départ après avoir parlé au monsieur : on se recale d'abord HORIZONTALEMENT (tout droit vers la droite)
# jusqu'à la bonne colonne, puis seulement après en hauteur si nécessaire. None = ancien comportement (axe le plus éloigné d'abord).
RETURN_AXIS_FIRST = "x"
FETCH_EGG_AT_START = False  # True = va prendre un oeuf au monsieur dès le lancement (il faut qu'il en ait un)
EGGS_PER_BATCH = _O.get("EGGS_PER_BATCH", 5)       # nombre d'oeufs à faire éclore avant la pause
# Oeufs en passant : tant qu'il manque des oeufs dans l'équipe, le bot en prend un dès que le monsieur
# s'est mis de côté (il a un oeuf à donner). Nécessite : python egg_bot.py --calibrate ride_aside
EGGS_TARGET = 5          # nombre d'oeufs à garder dans l'équipe
# Places dans l'équipe : un Pokémon éclos RESTE dans l'équipe (il prend la place d'un oeuf) tant que tu ne l'as pas rangé. Le bot en tient compte
# pour savoir combien d'oeufs il peut vraiment avoir : EGGS_TARGET est plafonné à PARTY_SIZE - PARTY_OTHER_MONS - (Pokémon éclos pas encore rangés).
PARTY_COUNT_HATCHED = True       # False = ancien comportement (ne tient pas compte des Pokémon éclos)
PARTY_SIZE = 6                   # taille de l'équipe
PARTY_OTHER_MONS = 1             # Pokémon qui ne sont pas des oeufs et restent dans l'équipe en permanence (ton Pokémon avec Corps Ardent)
PARTY_HATCHED_AT_START = 0       # Pokémon éclos déjà dans l'équipe (non rangés) au lancement du bot
HATCH_PHASE_RESYNC_EVERY = 4      # équipe pleine (plus d'oeufs à prendre) : relire le cadre de l'équipe tous les N allers-retours seulement (0 = jamais, 1 = à chaque tour)
EGGS_IN_PARTY_AT_START = 0   # oeufs déjà dans l'équipe au lancement (le bot te le redemande)
ASK_EGGS = False            # False = ne pose plus la question "Combien d'oeufs dans l'équipe ?" (on part de
                            # EGGS_IN_PARTY_AT_START au lancement, et du compte du bot après chaque lot)
MAX_BATCHES = 20
CONFIDENCE = 0.85
# Après l'éclosion : on appuie sur Retour (X) en boucle. Cela passe les dialogues
# et répond "Non" à "Voulez-vous le renommer ?".
HATCH_BACK_PRESSES = 2       # nombre d'appuis sur Retour après "Oh !" (avant : ~6 en 5 s ; baisse-le si il y en a encore un de trop)
                            # (chronomètre ton éclosion à la main et ajoute 2-3 s de marge)
HATCH_BACK_DELAY = 0.5 * TIME_K      # pause entre deux appuis sur Retour (avant 0.8 ; plus grand = moins d'appuis)
HATCH_QUESTION_DELAY = 0.9           # (avant 2.0) pause SUPPLÉMENTAIRE après le 1er appui sur Retour (quand "Oh !" apparaît) :
                            # laisse le temps à la question "Voulez-vous le renommer ?" d'arriver avant les appuis suivants.
                            # Augmente si le bot appuie encore trop vite, baisse si c'est trop lent.
HATCH_END_DELAY = 0.4                # (avant 1.0) pause à la fin de la séquence de Retour, avant de repartir
HATCH_SMART = True                    # True = après chaque appui sur Retour, attendre aussi que l'écran ait fini de bouger (comme les attentes intelligentes du Breed 6IV)
HATCH_SMART_EXTRA_FACTOR = 1.5        # attente en plus au maximum = cette part de la pause prévue (l'écran bouge encore : animation longue, lag)
HATCH_STABLE_SECONDS = 0.3            # (avant 0.5) (s) l'écran doit être immobile aussi longtemps pour être considéré « prêt »
HATCH_STABLE_PX = 12                  # nombre de pixels (image réduite 4x) qui peuvent encore changer sans que l'écran compte comme « en mouvement »
HATCH_EXTRA_PRESSES_MAX = 4           # appuis supplémentaires sur Retour au maximum si le dialogue d'éclosion reste ouvert
HATCH_FIRST_GAP = 0.6                 # (avant 1.0) (s) écart MINIMUM entre le 1er et le 2e appui sur Retour (la question « renommer ? » arrive après le jingle). Si un appui est mangé : remonte à 0.8 puis 1.0
HATCH_PRESS_MIN_GAP = 0.3             # (avant 0.5) (s) écart minimum entre deux autres appuis sur Retour
HATCH_READY_MAX = 3.0                 # (s) attente maximale que la page de dialogue soit finie (flèche ▼ ou image immobile) avant d'appuyer
HATCH_READY_STILL = 0.2               # (avant 0.3) (s) d'immobilité qui valent « page finie » quand il n'y a pas de flèche ▼ (ex. la question Oui/Non)
HATCH_VERIFY_SECONDS = 0.8            # (s) après les appuis sur Retour : aucun dialogue ne doit réapparaître pendant ce temps avant de repartir (monte à 1.2 si ça bloque encore)
HATCH_QUESTION_WAIT = 3.0             # (s) après le 1er appui : temps d'attente maximal de la question « Voulez-vous le renommer ? » (pendant le jingle l'écran est sans boîte de dialogue)
HATCH_FINISH_MAX = 25.0               # (s) garde-fou : la validation des dialogues d'éclosion ne dure jamais plus longtemps
STOP_KEY = "f12"
RESTART_KEY = "f10"      # relance le bot (pause entre deux lots, ou après un arrêt) sans retourner dans la console
EGG_TURN_SECONDS = 0.25     # pause après s'être tourné vers le monsieur, avant de lui parler
EGG_TALK_DELAY = 0.4        # pause entre deux appuis sur E pendant la discussion (accéléré)
EGG_AFTER_TALK_SECONDS = 0.3   # après la discussion : attente avant de repartir vers le point de départ (accéléré)
RIDE_ARRIVAL_CHECK_SECONDS = 0.25   # au point de départ : pause avant la mesure de contrôle de position
RESTART_DELAY = 2.0      # secondes d'attente après F10 avant de reprendre

# Surcouche d'état (HUD) : petit panneau discret au-dessus du jeu. Il ne prend jamais le focus et laisse passer les clics.
OVERLAY_ENABLED = True
OVERLAY_ANCHOR_TO_GAME = True   # True = accrochée à la fenêtre du jeu ; False = position fixe OVERLAY_POS
OVERLAY_CORNER = "top-right"    # "top-right", "top-left", "bottom-right" ou "bottom-left" (si accrochée au jeu)
OVERLAY_Y_OFFSET = 14           # distance au bord (haut ou bas) de la ZONE D'AFFICHAGE du jeu (px, à 100 % : multipliée par l'échelle du HUD)
OVERLAY_MARGIN = 14             # distance au bord gauche/droit de la zone d'affichage (px, à 100 %)
OVERLAY_WIDTH = 360             # largeur du panneau (px)
OVERLAY_ALPHA = 0.94            # opacité (1.0 = opaque)
OVERLAY_POS = (10, 10)          # position sur l'écran si OVERLAY_ANCHOR_TO_GAME = False
RETURN_TO_START_AT_END = True   # à la fin : revient au point de départ des allers-retours (calibration 'ride')

# Menu cliquable : petite barre toujours au-dessus du jeu (sans lui prendre le focus) pour choisir quoi lancer.
UPDATE_CHECK = True              # au démarrage, cherche une nouvelle version sur GitHub et propose de l'installer (False = jamais ; aussi possible dans config.json)
UPDATE_REPO = "benjamintraule/Eggbot"   # dépôt GitHub (compte/dépôt) dont on lit la dernière « Release »
MENU_ENABLED = True
MENU_X_OFFSET = 16           # position initiale du menu : décalage depuis le bord gauche de la fenêtre du jeu (px)
MENU_Y_OFFSET = 44           # ... et depuis le bord haut (le menu se déplace ensuite à la souris, position mémorisée)
HATCH_ONLY_COUNT = EGGS_PER_BATCH   # mode "Éclore seulement" : nombre d'oeufs proposé dans le menu
HATCH_ONLY_START_DELAY = 3.0        # mode "Éclore seulement" : secondes d'attente avant de commencer


# ----- Contrôle des IV en fin de lot -----
# Séquence de touches qui ouvre la page Stats (IV ET EV) du premier Pokémon : menu (o), droite, E, E, droite.
# Noms de touches : "up"/"down"/"left"/"right" ou une lettre. Un nom comme "a" ou "b" N'est PAS converti : écris la vraie touche.
IV_CHECK_ENABLED = True
IV_HUD_ENABLED = True         # affiche le HUD des IV (fenêtre séparée, déplaçable) ; modifiable dans le menu > « Afficher le HUD IV »
IV_OPEN_SEQUENCE = ["o", "right", "e", "e"]    # s'arrête sur la 1re page du résumé (le sexe s'y lit) ; IV_STATS_KEY passe ensuite à la page Stats
IV_STATS_KEY = "right"        # page Stats (IV ET EV)
IV_BACK_KEY = "left"          # revient à la 1re page du résumé (pour lire le sexe des Pokémon suivants)
IV_READ_GENDER = True         # lit aussi le sexe (bleu = mâle, rouge = femelle)
IV_GENDER_ALL = True          # True = sexe de chaque Pokémon (Gauche avant de lire les IV, Droite pour revenir) ; False = seulement du 1er
IV_KEY_DELAY = 0.45           # pause (s) après chaque touche de la séquence d'ouverture (menus qui s'animent)
IV_CHECK_COUNT = 5            # nombre de Pokémon à contrôler (le bot appuie sur Bas entre chaque)
IV_FIRST_SLOT = 1             # emplacement du premier Pokémon contrôlé (juste pour l'affichage : « emplacement 1 »)
IV_NEXT_KEY = "down"          # touche pour passer au Pokémon suivant
IV_READ_DELAY = 0.9           # (secours) pause avant de relire une page non reconnue
# Lecture accélérée : après chaque touche, le bot ne attend plus un délai fixe mais que l'écran ait changé PUIS soit stable.
IV_MIN_WAIT = 0.10            # attente minimale (s) après une touche, avant de regarder l'écran
IV_NOCHANGE_WAIT = 0.45       # si l'écran ne change pas du tout (2 Pokémon identiques), on lit quand même après ce délai (s)
IV_MAX_WAIT = 1.2             # attente maximale (s) avant de lire de toute façon
IV_CHANGE_THRESH = 1.0        # différence moyenne (0-255) qui signifie « l'écran a changé »
IV_STABLE_THRESH = 0.35       # différence moyenne entre 2 captures qui signifie « l'écran ne bouge plus »
IV_STATS_WATCH = (0.26, 0.28, 0.55, 0.60)   # zone surveillée sur la page Stats pour savoir si elle a changé / est stable
IV_CLOSE_SEQUENCE = [KEYS["b"], KEYS["b"], KEYS["b"]]   # fermeture des menus : Retour x3 (le dernier Retour retirerait le sprint du vélo ; plus d'Échap)
IV_CLOSE_DELAY = 0.35         # pause (s) entre deux appuis de la séquence de fermeture
IV_PAGE_CONF = 0.70           # confiance minimale pour reconnaître le titre « IV ET EV »
IV_MATCH_CONF = 0.72          # confiance minimale pour reconnaître un « Parfait »
# Zones de la capture (fractions gauche, haut, droite, bas de la fenêtre) où chercher le titre et les « Parfait ».
# Si le bot ne reconnaît pas la page : lance --iv-now, ouvre ./debug/iv_page_*.png et ajuste ces zones.
IV_PAGE_REGION = (0.04, 0.10, 0.62, 0.42)
IV_PARFAIT_REGION = (0.44, 0.29, 0.64, 0.60)     # colonne des mots « Parfait » / « Correct »... (réglé sur ta capture)
# Zone verticale (fractions de la hauteur de la fenêtre) qui contient les 6 lignes PV / Attaque / Défense / Atq Spé / Déf Spé / Vitesse :
# elle est coupée en 6 bandes égales pour savoir quelle stat est « Parfait ».
IV_STAT_ROWS = (0.3074, 0.5842)     # mesuré sur la capture 1948x1127 : centre de la barre PV = 0.3305, de VITESSE = 0.5621 (pas de 0.0461)
# Zone (gauche, haut, droite, bas) de la 1re page du résumé où se trouve l'icône du sexe (♂ bleu / ♀ rouge).
IV_GENDER_REGION = (0.19, 0.10, 0.46, 0.18)     # bandeau violet du nom : l'icône ♂/♀ est juste à droite du nom (réglé sur ta capture)
# Barre de chaque IV (PV...Vitesse) : abscisses (fractions de la largeur) de son bord gauche et de son bord droit (= 31).
# La longueur du remplissage donne la valeur exacte (ex. 6/31). Réglé sur ta capture.
IV_BAR_X = (0.2916, 0.4687)       # mesuré : la barre pleine va de x=568 à x=913 sur 1948 px (avant : le cadre englobait le chiffre de la stat)
IV_GENDER_MIN_AREA = 12       # taille minimale (px) de l'icône reconnue


# ----- Détection (écran) -----
MAN_TEMPLATE = "daycare_man.png"
TARGETS_FILE = os.path.join(SCRIPT_DIR, "targets.json")
EGG_STATE_MIN = 0.55
EGG_STATE_MARGIN = 0.04
MAN_PARTIAL_MIN = 0.7
MAN_CONF = 0.62
TOLERANCE_PX = 75
RIDE_TOLERANCE_PX = 45
FINAL_TOLERANCE_PX = 20      # retour au point de départ en FIN de session : tolérance plus serrée (45 = pendant les allers-retours)
STEP_SECONDS = 0.05 * TIME_K
MIN_STEP_SECONDS = 0.03 * TIME_K
MOVE_SPEED_PX = 2800 / TIME_K
BLIND_STEP_SECONDS = 0.05 * TIME_K
# Marche à l'aveugle : la durée de l'appui GRANDIT à chaque pas (x1.35) pour prendre de l'élan et passer les
# montées (pentes de boue) qui bloquent si on n'a pas assez de vitesse. Plafonnée par BLIND_MAX_SECONDS.
# Mets BLIND_RAMP = 1.0 pour revenir à des pas constants.
BLIND_RAMP = 1.35
BLIND_MAX_SECONDS = 0.5 * TIME_K
BLIND_SETTLE_SECONDS = 0.4   # pause après chaque pas aveugle : laisse le perso s'arrêter et l'écran se stabiliser avant de relancer la détection
MAX_HOLD = 0.5 * TIME_K
EGG_TALK_PRESSES = 8
# Le monsieur de la Pension peut maintenant garder jusqu'à 3 oeufs. Nombre TOTAL d'appuis sur E selon le nombre d'oeufs donnés
# (le dialogue d'ouverture dit 1 / 2 / 3 oeufs : le bot le lit à l'écran). 1 oeuf = schéma classique.
EGG_TALK_PRESSES_BY_COUNT = {1: EGG_TALK_PRESSES, 2: 6, 3: 7}
EGG_TALK_WAIT_TEXT = True     # True = après chaque E du dialogue, attendre que le texte ait fini de s'écrire avant le suivant (sinon l'appui est mangé)
EGG_TALK_MIN_DELAY = 0.12   # (s) après chaque E : temps max laissé à l'ancienne page pour disparaître avant d'attendre la flèche ▼ de la nouvelle (dialogue plus rapide)
EGG_TALK_MAX_DELAY = 1.2      # (s) attente maximale de la fin du texte après un E (sécurité)
EGG_TALK_NOARROW_EXTRA = 0.25   # (s) pause FIXE en plus après un message du monsieur sans flèche ▼ (autre que « oeuf reçu »)
EGG_PC_MSG_PAUSE_BEFORE = 1.0   # (s) pause AVANT d'appuyer sur E pour le message « L'Oeuf a été envoyé au PC. » (équipe pleine)
EGG_PC_MSG_PAUSE_AFTER = 0.8    # (s) pause APRÈS cet appui
EGG_RECEIVED_EXTRA = 1.2        # (s) pause en plus après le message « ... received the Egg from the Day-Care Man. » (jingle) : à augmenter si un E est encore mangé
EGG_TALK_NOARROW_PAUSE = 0.3   # (s) page sans flèche ▼ reconnue : immobilité de l'écran exigée avant l'appui suivant (dialogue plus rapide)
EGG_PC_MSG_WAIT = 1.2        # (s) temps max pour voir apparaître le message « oeuf envoyé au PC » quand des oeufs en trop sont attendus
EGG_DIALOG_WAIT = 3.0        # (s) temps max pour lire le dialogue du monsieur après le 1er appui sur E (sinon : schéma classique, 1 oeuf)
EGG_DIALOG_FIRST_DELAY = 0.05   # (s) pause après le 1er E (ouverture du dialogue) avant de lire l'écran
EGG_DIALOG_POLL = 0.05        # (s) pause entre deux lectures du dialogue
EGG_DIALOG_MIN = 0.80        # score minimal de reconnaissance d'un gabarit du dialogue
EGG_DIALOG_THRESH = 150      # luminosité (0-255) au-dessus de laquelle un pixel compte comme « texte blanc »
COLLECT_MAX_TRIPS = 300     # mode "Prendre les oeufs" : nombre maximum d'allers-retours avant d'abandonner
ROUTE_FILE = os.path.join(SCRIPT_DIR, "route_fetch_egg.json")
RETURN_ROUTE_FILE = os.path.join(SCRIPT_DIR, "route_return.json")
SCAN_TO_NAME = {72: "up", 80: "down", 75: "left", 77: "right",
                18: "e", 45: "x", 46: "c", 25: "p",
                47: "v",      # V = roue des objets enregistrés
                23: "i"}      # I = inventaire (mode Chasse herbes miel)

# ----- Nouveautés : détection, journal, confort -----
HATCH_TEMPLATE = "hatch_oh.png"          # juste le mot « Oh ? » (l'ancienne image de TOUTE la boîte, hatch_text.png, ne passait plus le seuil sur certains PC : score ~0.83 pour 0.85 demandé)
TEMPLATE_CONF = {"hatch_oh.png": 0.80}   # seuil propre à un template (les autres utilisent CONFIDENCE). Mesuré sur le nouveau PC : « Oh ? » ~0.93, sans « Oh ? » ~0.4
HATCH_CONFIRM_HITS = 2       # nombre de détections consécutives de "Oh !" avant d'arrêter le vélo (évite les faux positifs)
SEE_ROI_PAD = 60             # marge (px) autour de la zone apprise où le template a été vu
SEE_FULL_SCAN_EVERY = 20     # une recherche sur toute la fenêtre tous les N appels (filet de sécurité)
STARTUP_SELFTEST = True      # vérifie au lancement que la capture de la fenêtre n'est pas noire
LOG_ENABLED = True           # écrit un journal dans ./logs/ (une ligne horodatée par message)
LOG_KEEP_FILES = 20          # nombre de journaux conservés
SAVE_DEBUG_ON_ERROR = True   # capture d'écran dans ./debug/ quand une erreur arrête le bot
SOUND_ENABLED = True         # bips (peut être coupé depuis le menu)
HIDE_CONSOLE = True          # cache la console (cmd) après le lancement ; la rouvrir : menu > « Afficher la console »

# Réglages modifiables pendant l'exécution (boutons du menu)
RUNTIME = {"sound": SOUND_ENABLED, "hud": OVERLAY_ENABLED, "console": True, "quit": False, "iv_hud": IV_HUD_ENABLED, "targets": False,
           "auto_iv": True, "egg_screen": True}

EXPRESS_EXTRA_BACK = 1         # Breed express : Retour supplémentaire après IV_CLOSE_SEQUENCE (le contrôle finit sur la page Stats du dernier Pokémon : Stats>Résumé>Équipe>Menu>Jeu = 4 Retour avant Ctrl+R)
EXPRESS_MAX_LOTS = 200        # garde-fou : arrêt après ce nombre de lots sans résultat (Breed express)

# ----- Attente intelligente après une touche (eggbot/movement.py) -----
# Le bot regarde l'écran : dès qu'il a changé puis s'est stabilisé, il enchaîne.
SMART_WAIT = True               # False = retour aux attentes fixes d'avant
SMART_WAIT_MIN_PAUSE = 0.25     # seules les pauses d'au moins ça (s) sont intelligentes ; les pauses courtes (curseur) restent fixes
SMART_WAIT_CEIL_FACTOR = 2.0    # plafond d'attente = pause x ce facteur quand l'écran bouge encore
SMART_WAIT_FIRST = 0.08         # (s) avant le premier coup d'oeil à l'écran
SMART_WAIT_POLL = 0.03          # (s) entre deux coups d'oeil
SMART_WAIT_PAD = 0.05           # (s) de marge une fois l'écran stable
SMART_WAIT_CHANGE_PX = 40       # pixels qui doivent changer pour dire « l'écran a réagi » (capture réduite 4x)
SMART_WAIT_STABLE_PX = 12       # en dessous de ça entre deux captures : « l'écran est stable »
SMART_WAIT_STABLE_N = 2         # nombre de captures stables d'affilée

# ----- Cibles IV (Breed express) : règles « sexe + nombre d'IV à 31 » modifiables dans la fenêtre « Cibles IV » du menu -----
IV_RULES_FILE = os.path.join(SCRIPT_DIR, "iv_rules.json")     # enregistrées ici ; sans règle, le Breed 6IV ne cherche que le 6 IV

# ----- Shiny -----
IV_CHECK_SHINY = True                    # False = ne pas lire l'étoile shiny pendant le contrôle des IV

# ----- Oeufs de l'équipe lus à l'écran (cadre « équipe » en haut à gauche du jeu : eggbot/party.py) -----
# Le bot compare son compteur d'oeufs à ce que montre le cadre (1 icône par Pokémon / oeuf) : au démarrage, au début de chaque lot et à la fin de chaque
# aller-retour. S'ils diffèrent (oeuf raté, déjà éclos, envoyé au PC...), il CORRIGE son compteur au lieu de rouler dans le vide en croyant avoir un oeuf.
# Si l'écran n'est pas lisible (menu, fondu), il ne touche à rien. Se coupe aussi depuis le HUD : onglet OPTIONS > « Compter les oeufs à l'écran ».
# Test sans le jeu :  python -m eggbot.party capture.png   (écrit debug_party.png avec les oeufs encadrés)
EGG_COUNT_SCREEN = True
PARTY_REGION = (0.0, 0.02, 0.34, 0.20)    # zone de la fenêtre (gauche, haut, droite, bas) où chercher le cadre de l'équipe
PARTY_EGG_SCALE_RANGE = (0.5, 2.2)        # taille acceptée d'un oeuf (x ref.) ; la référence est la fenêtre de 1343 px de haut de ta capture

# ----- Reset légendaire (eggbot/legend.py) -----
# Boucle : séquence de touches devant le légendaire -> ouverture du résumé -> contrôle shiny / IV -> si rien d'intéressant : Retour x4,
# RESET_KEY (reset du jeu), « y », pause, et on recommence. On s'arrête (sans fermer les menus) dès qu'un shiny / les IV voulus sont trouvés.
RESET_KEY = "ctrl+r"                 # combinaison de reset, touches pressées SIMULTANÉMENT (séparées par « + »)
RESET_INPUT = "attach"                 # comment envoyer Ctrl+R :
                                     #   "real"   = vraie saisie clavier : le jeu passe au premier plan le temps du reset (fiable, c'est ce qui marche) ;
                                     #   "attach" = SANS toucher au focus : l'état de la touche Ctrl est injecté dans le thread du jeu puis « r » lui est posté (expérimental) ;
                                     #   "post"   = messages seuls, sans focus (Ctrl n'est souvent pas vu par le jeu).
RESET_PRESS_HOLD = 0.06              # durée (s) de l'appui Ctrl+R en mode "real" (plus court = le jeu garde le focus moins longtemps ; monte à 0.12 si le reset est raté)
RESET_FOCUS_SETTLE = 0.05            # pause (s) entre « le jeu a le focus » et l'appui (monte à 0.15 si Ctrl+R part à côté ou est raté)
RESET_RESTORE_FOCUS = True           # avec "real" : rend le focus à la fenêtre qui l'avait avant le reset (le jeu ne te « vole » plus la main)
RESET_CONFIRM_KEY = "y"              # touche appuyée juste après le reset
RESET_CONFIRM_DELAY = 1.0            # pause (s) entre le reset et « y »
LEGEND_AFTER_RESET_WAIT = 4.0        # pause (s) après « y » : le temps que le jeu redémarre et que le perso soit jouable (à ajuster)
LEGEND_START_DELAY = 3.0             # attente (s) avant la 1re tentative
LEGEND_MAX_RESETS = 5000             # garde-fou : arrêt après ce nombre de tentatives
LEGEND_QUESTION_WAIT = 4.0           # (s) avant le 1er Retour, le bot attend que la question « Give a nickname to the caught ... ? » soit affichée ; 0 = désactivé.
                                     # Tant qu'elle est visible il n'appuie plus sur E (E = « Oui » = écran de renommage). Test : --legend-question-now
LEGEND_QUESTION_TEMPLATE = "legend_nickname.png"   # texte « Give a nickname to the » (dans ./templates, fourni)
LEGEND_QUESTION_REGION = (0.0, 0.74, 0.60, 0.98)   # zone de la boîte de dialogue (gauche, haut, droite, bas)
LEGEND_QUESTION_CONF = 0.80          # confiance minimale pour reconnaître le texte
LEGEND_BACK_KEY = "x"                # touche « Retour » utilisée par ce mode (indépendante de KEYS)
LEGEND_BACK_RETRIES = 1              # si l'écran ne réagit pas à un Retour (appui mangé), nombre de nouveaux essais (0 = jamais)
LEGEND_BACK_CHANGE_WAIT = 0.9        # temps (s) laissé à l'écran pour réagir à un Retour avant de le considérer comme mangé
LEGEND_BACK_HOLD = 0.15              # durée (s) pendant laquelle « x » est MAINTENUE à chaque Retour (le jeu ignore un appui trop bref). 0 = simple appui. Monte à 0.25 si des Retour sont encore ratés
# (touche, pause en secondes APRÈS l'appui). « e » = KEYS["a"] (Parler), « x » = LEGEND_BACK_KEY (Retour).
LEGEND_SEQUENCE = [
    (KEYS["a"], 0.4), (KEYS["a"], 4.0),                      # E, E, puis temps d'attente
    ("down", 0.4), (KEYS["a"], 0.4),                         # Bas, E
    ("right", 0.4), (KEYS["a"], 0.4),                        # Droite, E
    ("down", 0.4), ("down", 0.4),                            # Bas, Bas
    (KEYS["a"], 0.4), (KEYS["a"], 0.5),                      # E, E, puis petite pause
    (LEGEND_BACK_KEY, 0.8), (LEGEND_BACK_KEY, 0.6),                      # Retour, (pause : sinon le 2e Retour est mangé), Retour
]
LEGEND_OPEN_SEQUENCE = ["o", "right", "e", "e"]   # menu, Droite, E, E : 1re page du résumé du Pokémon (là où on cherche le shiny)
LEGEND_CLOSE_SEQUENCE = [LEGEND_BACK_KEY] * 4            # Retour x4 si le Pokémon ne convient pas
LEGEND_CLOSE_DELAY = 0.2                           # pause (s) entre deux Retour
# Critères d'arrêt (l'un OU l'autre suffit) :
LEGEND_STOP_ON_SHINY = True          # s'arrête si le Pokémon est shiny (image templates/iv_shiny.png nécessaire)
LEGEND_IV_CHECK = True               # lit aussi les IV (touche Droite -> page Stats)
# CHOISIR LES IV : mets ici les stats voulues à 31, ex. LEGEND_IV_STATS = ["PV", "Atq", "Vit"]  (il faut ALORS que ces 3 soient à 31).
# Sans stats imposées, LEGEND_IV_MIN_PERFECT donne le nombre minimal de stats à 31 (6 = 6 IV parfaits, 5 = au moins 5, ...).
# Aussi possible sans toucher au code : config.json -> {"LEGEND_IV_STATS": ["PV", "Atq", "Vit"]}
LEGEND_IV_STATS = []                 # stats qui DOIVENT être à 31, parmi "PV", "Atq", "Déf", "A.Sp", "D.Sp", "Vit". Ex. ["PV", "Atq", "Vit"]. [] = pas de stats imposées
LEGEND_IV_MIN_PERFECT = 6            # si LEGEND_IV_STATS est vide : nombre minimal de stats à 31 pour s'arrêter (6 = 6 IV, 0 = critère IV désactivé)
LEGEND_SHINY_TEMPLATE = "iv_shiny.png"      # forme de l'étoile shiny (blanc sur noir), dans ./templates
LEGEND_SHINY_REGION = (0.04, 0.10, 0.62, 0.42)   # zone (gauche, haut, droite, bas) de la 1re page du résumé où chercher l'icône. Voir : python egg_bot.py --legend-shiny-now
LEGEND_SHINY_CONF = 0.72                    # confiance minimale pour reconnaître l'icône shiny

# ----- Chasse shiny légendaire (eggbot/shinyhunt.py) -----
# Boucle : E, E (combat) -> recherche de l'étoile jaune à côté du nom adverse -> si shiny : arrêt ; sinon RESET_KEY, « y », pause, on recommence.
# La touche de reset, l'attente après reset et la vitesse des pauses sont ceux du mode Reset légendaire (onglet LÉGENDAIRE du menu).
SHUNT_SEQUENCE = [(KEYS["a"], 1.0), (KEYS["a"], 0.3)]   # (touche, pause en secondes APRÈS l'appui) pour lancer le combat
SHUNT_STAR_TEMPLATE = "legend_star.png"   # forme de l'étoile de combat (blanc sur noir), dans ./templates (fournie)
SHUNT_STAR_REGION = (0.0, 0.03, 0.46, 0.32)   # GRANDE zone (gauche, haut, droite, bas) où chercher l'étoile : tout le haut gauche (nom + niveau)
SHUNT_STAR_CONF = 0.72               # confiance minimale pour valider l'étoile (un combat sans étoile donne ~0.5, avec étoile ~0.9)
SHUNT_MENU_REGION = (0.45, 0.77, 0.88, 0.83)  # zone du gros bouton rouge ATTAQUE / FIGHT (sert à savoir que l'intro du combat est finie)
SHUNT_MENU_MIN = 0.35                # part minimale de rouge dans cette zone (réel : ~0.8)
SHUNT_BATTLE_TIMEOUT = 15.0          # (s) temps max pour voir le menu de combat après E, E ; sinon le bot s'arrête (jamais de reset dans le doute)
SHUNT_POLL = 0.15                    # (s) intervalle entre deux contrôles de l'écran
SHUNT_MAX_RESETS = 20000             # garde-fou : arrêt après ce nombre de rencontres

# ----- Chasse shiny herbes (eggbot/grasshunt.py) -----
# Le bot marche UNIQUEMENT dans les herbes à étincelles (petites croix jaune pâle), et à chaque rencontre : étoile jaune à côté du nom adverse = arrêt ; sinon clic sur FUITE.
# Les zones de combat (SHUNT_STAR_REGION, SHUNT_MENU_REGION, SHUNT_MENU_MIN, SHUNT_BATTLE_TIMEOUT, SHUNT_POLL) sont celles de la Chasse shiny légendaire.
GRASS_TAP = 0.06                 # durée (s) de l'appui pour faire UN pas (test : python egg_bot.py --grass-step-test)
GRASS_STEP_WAIT = 0.18           # pause (s) de DÉPART après chaque pas ; en mode rapide (GRASS_ADAPT_WAIT) le bot l'ajuste tout seul entre GRASS_STEP_WAIT_MIN et _MAX
GRASS_START_DELAY = 3.0          # délai (s) avant le départ
GRASS_MAX_ENCOUNTERS = 20000     # garde-fou : arrêt après ce nombre de rencontres
GRASS_TILE_W = 112.0             # largeur d'une case à l'écran (px, pour une fenêtre de HAPPINESS_TILE_REF_H px de haut) : MESURÉE sur tes captures (pas 95 !)
GRASS_TILE_H = 89.0              # hauteur d'une case au niveau du perso (la case est plus haute vers le bas de l'écran, voir GRASS_PERSPECTIVE)
GRASS_PERSPECTIVE = 0.0003       # variation relative de la hauteur de case par pixel vertical (81 px en haut de l'écran -> 100 px en bas)
GRASS_CELL_MIN_CROSSES = 2       # croix distinctes minimum pour qu'une case soit « étincelante » (une case en a ~4). 3 = plus strict, 1 = plus permissif
GRASS_CROSS_OFFSET = (0.0, 0.10) # décalage des croix par rapport au centre de leur case, en cases (x, y) : mesuré, ne pas toucher sauf si --grass-now range les croix dans la mauvaise case
GRASS_BURST = 1                  # captures successives à chaque décision (les croix ne clignotent pas : 1 suffit ; monte à 2-3 si certaines croix manquent)
GRASS_BURST_GAP = 0.08           # (s) pause entre ces captures
GRASS_MASK_WATER = True          # ignore l'eau (bleu dominant, animée en permanence) quand on compare deux captures pour savoir si le perso a avancé
GRASS_SETTLE_MAX = 0.20          # (s) temps max pour que le pas se termine (image immobile) quand la 1re lecture tombe en plein défilement ; recapture toutes les ~30 ms (avant : attente fixe de 0,25 s)
GRASS_POLL = 0.05                # (s) intervalle de contrôle pendant l'intro du combat, la fuite et le retour sur la carte (0.15 avant : on perdait ~0,1 s à chaque étape)
GRASS_STAR_WINDOW = 0.60         # (s) durée MINIMALE de recherche de l'étoile après l'apparition du menu de combat (en plus des GRASS_STAR_SAMPLES captures). Ne la baisse pas : un shiny raté est perdu
GRASS_STAR_GAP = 0.10            # (s) entre deux captures pour chercher l'étoile (0.15 avant)
GRASS_PROFILE = True             # affiche un chrono toutes les 25 rencontres : où passe le temps (marche / combat / fuite). False pour le masquer
GRASS_FORGET_AFTER = 4          # une case bien visible SANS croix pendant ce nombre d'observations de suite est oubliée (le nuage d'étincelles s'est déplacé)
GRASS_APPROACH_DIST = 5          # distance max (en cases) du nuage le plus proche pour aller le rejoindre quand il s'est déplacé ; plus loin = le bot s'arrête
GRASS_APPROACH_MAX = 6           # pas AUTORISÉS dans l'herbe normale pour rejoindre le nuage (au début, ou quand il s'est déplacé en cours de chasse). 0 = jamais : le bot s'arrête s'il n'est pas sur les étincelles
GRASS_PLAYER_POS = (0.50, 0.51)  # position du perso à l'écran (centre de la caméra), en fraction de la fenêtre
GRASS_ROI = (0.04, 0.10, 0.83, 0.97)   # zone de jeu où chercher les croix (descend jusqu'en bas : le nuage dépasse souvent sous le perso ; exclut le HUD de droite)
GRASS_IGNORE_BOXES = ((0.0, 0.0, 0.10, 0.20), (0.58, 0.93, 1.0, 1.0))   # zones d'interface ignorées (équipe en haut à gauche, boutons SAC/POKÉMON/MENU/AMIS en bas à droite)
GRASS_HUE_MIN = 18               # teinte des croix d'étincelles (OpenCV 0-179) : jaune pâle ~ 28. L'éclairage change surtout la luminosité, peu la teinte
GRASS_HUE_MAX = 38               # (la nuit la teinte peut dériver : élargis la plage si le test --grass-now ne voit rien)
GRASS_SAT_MIN = 30               # saturation des croix (0-255) : exclut le blanc / beige (routes, murs)
GRASS_SAT_MAX = 150              # ... et le jaune vif (étoile shiny, textes)
GRASS_SPARKLE_RG_MAX = 30        # écart max rouge/vert d'une croix : ~5 le jour, ~15 au crépuscule (bras jaune-orangé) ; 14 faisait rater les croix du soir
GRASS_SPARKLE_SAT_MAX = 45        # % : une croix est PÂLE (max-min <= 45 % du max) ; jour ~30 %, soir ~37 %, nuit ~7 % (herbe, perso, route colorée : > 60 %)
GRASS_SPARKLE_BLUE_MAX = 85      # bleu - rouge max : la nuit les croix sont blanc-bleuté (jusqu'à ~ +80 quand elles s'estompent)
GRASS_SPARKLE_VMIN = 130         # clarté minimale (rouge ET vert, 0-255) d'une croix : mesuré jour 236/231, nuit 220/218 ; baisse-la seulement si les croix de l'aube/crépuscule manquent
GRASS_SPARKLE_CONTRAST = 50      # une croix doit dépasser son voisinage d'au moins cette valeur (les croix sont fines et brillantes sur du vert)
GRASS_SPARKLE_MIN_COUNT = 3      # nombre minimal de croix (environ) pour reconnaître un nuage d'étincelles
GRASS_TILE_CORE = 0.30           # (mesuré sur ta capture : case à étincelles = 10-22 %, herbe normale = 0 %, case de bord = 3-8 %)
                                 # le bot mesure les étincelles dans un carré de ±GRASS_TILE_CORE case autour du CENTRE de la case de destination
GRASS_TILE_MIN_PCT = 8.0         # % minimal de ce carré couvert d'étincelles pour autoriser le pas (monte si le bot entre dans les herbes d'à côté ; baisse s'il hésite trop)
GRASS_MEMORY = 0.95               # mémoire des étincelles d'une capture à l'autre (0 = aucune ; 0.6 = ~2 captures) : les croix clignotent
GRASS_SPARKLE_RGB = (255, 242, 158)   # (plus utilisé : remplacé par la teinte / saturation / contraste ci-dessus)
GRASS_SPARKLE_TOL = 12                # (plus utilisé)
GRASS_PATCH_MAX_TILES = 5.0           # (plus utilisé : plus de rectangle mémorisé)
GRASS_FAST_STEPS = True          # pas rapides : vérifiés avec les croix d'étincelles (pas avec la comparaison d'images, trompée par le filtre brumeux fixe). False = ancien mode
GRASS_ADAPT_WAIT = True          # l'attente après chaque pas se règle toute seule (monte si la lecture tombe en plein défilement, descend si ce n'est jamais le cas)
GRASS_STEP_WAIT_MIN = 0.10       # (s) attente minimale que l'ajustement automatique peut atteindre
GRASS_STEP_WAIT_MAX = 0.40       # (s) attente maximale
GRASS_OVERWORLD_EVERY = 3        # vérifie que la carte est affichée (équipe en haut à gauche) tous les N pas seulement (le combat est, lui, vérifié à chaque pas)
GRASS_VERTICAL_BIAS = 0.45       # chance de tenter une case DÉDUITE (haut / bas, cachée par le sprite) quand une case vue est aussi possible ; 0 = jamais, 1 = toujours
GRASS_KEEP_DIRECTION = 0.45      # chance de continuer dans la même direction (plus bas = plus de zigzags, donc plus de haut / bas)
GRASS_LOST_LIMIT = 12            # nombre de contrôles sans aucune étincelle en vue avant l'arrêt
GRASS_MOVE_THRESH = 2.0          # variation d'image minimale pour considérer que le perso a bougé (détection d'obstacle)
GRASS_FLEE_BUTTON = (0.696, 0.92)      # centre du bouton FUITE (fraction de la fenêtre)
GRASS_FLEE_METHODS = ("post", "real")  # "post" = clic par messages Windows (sans focus), "real" = vrai clic souris (jeu mis au premier plan un instant)
GRASS_FLEE_KEYS = []             # alternative au clic : [(touche, pause), ...] pour atteindre FUITE au clavier, ex. [("down", 0.2), ("e", 0.5)]
GRASS_FLEE_TIMEOUT = 15.0        # (s) temps max pour revenir sur la carte après la fuite
GRASS_DISMISS_EVERY = 1.0        # (s) appui sur E toutes les N secondes pendant le retour (messages « Vous prenez la fuite »)
GRASS_STAR_SAMPLES = 3           # captures successives pour chercher l'étoile (le 2e Pokémon d'un double peut arriver un peu après)

# ----- Chasse herbes miel (eggbot/honeyhunt.py) -----
# Le perso reste IMMOBILE. Chaque rencontre : I (inventaire), E (choisir le miel), E (confirmer) -> le combat démarre -> étoile jaune à côté du nom adverse = arrêt ;
# sinon clic sur FUITE (mêmes réglages que la Chasse shiny herbes : GRASS_FLEE_BUTTON, GRASS_FLEE_METHODS, GRASS_FLEE_KEYS...) puis on recommence I, E, E.
# Les zones de combat (SHUNT_STAR_REGION, SHUNT_MENU_REGION, SHUNT_MENU_MIN, SHUNT_POLL) sont celles de la Chasse shiny légendaire.
HONEY_START_DELAY = 3.0          # délai (s) avant le départ
HONEY_MAX_ENCOUNTERS = 20000     # garde-fou : arrêt après ce nombre de rencontres
HONEY_PAUSE_I = 0.50             # (s) pause après I : le temps que l'inventaire s'ouvre
HONEY_PAUSE_E1 = 0.40            # (s) pause après le 1er E (choix du miel)
HONEY_PAUSE_E2 = 0.30            # (s) pause après le 2e E (confirmation)
HONEY_BATTLE_WAIT = 12.0         # (s) temps max pour voir le combat après I, E, E ; sinon on recommence la séquence
HONEY_RESET_EVERY = 100          # reset du jeu (RESET_KEY = Ctrl+R, puis « y ») tous les N essais : le jeu recharge la dernière sauvegarde, donc le miel utilisé est rendu. 0 = jamais
HONEY_AFTER_RESET_MAX = 20.0     # (s) temps max pour revoir la carte après le reset ; sinon arrêt de sécurité (l'attente de base est « Attente après le reset », onglet Reset)
HONEY_MAX_MISSES = 4             # séquences de suite SANS combat avant l'arrêt de sécurité (plus de miel ? mauvais objet ? mauvais endroit ?)
HONEY_STAR_SAMPLES = 3           # captures minimum pour chercher l'étoile (le 2e Pokémon d'un double peut arriver un peu après)
HONEY_STAR_WINDOW = 0.60         # (s) durée MINIMALE de recherche de l'étoile après l'apparition du menu de combat. Ne la baisse pas : un shiny raté est perdu
HONEY_STAR_GAP = 0.10            # (s) entre deux captures pour chercher l'étoile

# ----- Achat miel (eggbot/buyhoney.py) -----
# Le perso reste IMMOBILE devant le vendeur. En boucle : E, Bas, E, E (une pause réglable après chaque touche). Aucune lecture d'écran.
BUYHONEY_START_DELAY = 3.0      # délai (s) avant le départ
BUYHONEY_PAUSE_E1 = 0.40        # (s) pause après le 1er E
BUYHONEY_PAUSE_DOWN = 0.30      # (s) pause après Bas
BUYHONEY_PAUSE_E2 = 0.40        # (s) pause après le 2e E
BUYHONEY_PAUSE_E3 = 0.60        # (s) pause après le 3e E (dernière touche de la séquence)
BUYHONEY_PAUSE_LOOP = 1.00      # (s) pause ENTRE deux séquences : une fois E, Bas, E, E terminé, on attend ce temps avant de recommencer (s'ajoute à la pause du 3e E)
BUYHONEY_MAX_CYCLES = 0         # arrêt après N séquences (0 = jamais : tu arrêtes toi-même avec Stop / F12)

# ---- Mode « Bonheur » (allers-retours seuls pour faire monter le bonheur des Pokémon) ----
HAPPINESS_START = 120               # bonheur de départ (un Pokémon qui vient d'éclore : 120)
HAPPINESS_TARGET = None             # ex. 220 (évolution) : le bot calcule alors TARGET - START points ; None = nombre du menu x HAPPINESS_POINTS_PER_COUNT
HAPPINESS_POINTS_PER_COUNT = 10     # le nombre du menu = dizaines de points à gagner (10 -> +100 points)
HAPPINESS_SAFE = True               # True = marge pour 95 % de réussite (gain aléatoire : 1 point 1 fois sur 2 tous les 128 pas) ; False = durée moyenne
HAPPINESS_TILE_PX = 95.0            # taille d'une case à l'écran (px) pour une fenêtre de HAPPINESS_TILE_REF_H px de haut (mesuré sur tes captures)
HAPPINESS_TILE_REF_H = 1343.0
HAPPINESS_RECAL_EVERY = 50          # remesure la distance d'un aller-retour tous les N allers-retours (0 = seulement au début)
HAPPINESS_REALIGN_EVERY = 0         # se replace sur le monsieur tous les N allers-retours (0 = jamais, recommandé : les allers-retours sont symétriques ; ne marche que si le monsieur est reconnu, pas de jour si les images sont de nuit)
HAPPINESS_STEPS_PER_TRIP = 143      # pas par aller-retour mesurés avec l'odomètre (jeu en x4) ; 0 = mesure automatique
HAPPINESS_MAX_TRIPS = 0             # > 0 : s'arrête après N allers-retours (pour calibrer : efface l'odomètre, lance, lis le compteur à la fin)
HAPPINESS_PROBE_RESP = 0.3          # confiance minimale d'une mesure de défilement

# --- Breed shiny express : détection du shiny par les étoiles du HUD de l'équipe (haut à gauche), sans ouvrir de menu ---
HUD_SHINY_SKIP_SLOTS = 0       # emplacements ignorés en partant de la gauche (mets 1 si ton Pokémon de tête est déjà shiny)
HUD_SHINY_SAMPLES = 4          # nombre de captures avant de conclure « pas de shiny » (le HUD peut être masqué un instant)
HUD_SHINY_INTERVAL = 0.25      # pause (s) entre deux captures
# réglages fins (rarement utiles) : HUD_SHINY_STAR_REGION, HUD_SHINY_BAR_REGION, HUD_SHINY_STAR_RGB, HUD_SHINY_COLOR_TOL
SPEED_AUTO_READ = _O.get("SPEED_AUTO_READ", True)   # True = au lancement d'un mode, le bot lit la vitesse du jeu à l'écran et règle le sélecteur x1..x4 dessus (bouton « LIRE » du HUD pour le faire à la main)
SPEED_WATCH = _O.get("SPEED_WATCH", True)            # True = PENDANT un mode, le bot relit le badge de temps en temps : si tu changes la vitesse dans le jeu, le réglage suit (x1 au démarrage du jeu)
SPEED_WATCH_INTERVAL = _O.get("SPEED_WATCH_INTERVAL", 4.0)   # secondes entre deux lectures (un changement est pris en compte après 2 lectures identiques : ~8 s ; ~12 s pour un retour en x1)
# Lecture de la vitesse du jeu (badge bleu « >> 4x » sous l'équipe, eggbot/speedread.py ; test : onglet TEST/OUTILS ou --speed-now).
# réglages fins (rarement utiles) : SPEED_READ_ZONE (gauche, haut, droite, bas en fractions ; ancre gauche), SPEED_READ_BADGE_RGB, SPEED_READ_COLOR_TOL


# ----- Résolution de l'écran / taille de la fenêtre du jeu (eggbot/framing.py) -----
# Toutes les durées « en pixels » de ce fichier (tolérances, taille d'une case, images « templates », positions calibrées) ont été mesurées sur
# une fenêtre de jeu dont la zone d'affichage faisait 2356 x 1311 px. Pour que le bot marche sur N'IMPORTE QUEL écran (1280x720, 1920x1080,
# 2560x1440, 4K, plein écran ou fenêtré, écran mis à l'échelle 125 % / 150 %...), chaque capture est d'abord RAMENÉE à cette taille de référence
# (mise à l'échelle uniforme d'après la HAUTEUR de la zone d'affichage), sans la barre de titre ni les bordures de Windows. Tout le reste du bot
# travaille ensuite comme avant, dans le repère de référence.
FRAME_NORMALIZE = True        # False = pas de mise à l'échelle (capture brute, réservé aux tests ; ne marche qu'à la taille de référence)
NATIVE_READ = True            # True = IV, étoile en combat, HUD shiny, page Résumé : lus sur la capture NATIVE (aucun redimensionnement, plus rapide et plus net). False = ancien comportement (tout ramené au repère de référence)
FRAME_SCALE_FIX = 1.0         # correction manuelle : multiplie l'échelle calculée (utile seulement si « --scale-check » propose une autre valeur)
FRAME_AUTO_BARS = True        # True = retire les bandes noires SYMÉTRIQUES et STABLES (jeu 16:9 dans une fenêtre d'un autre format). False = zone d'affichage de Windows telle quelle (à essayer si les captures sont recadrées)
FRAME_BARS_CONFIRM_S = 25.0   # (s) une bande noire doit être mesurée identique aussi longtemps avant d'être adoptée (un décor sombre ne compte jamais)
UI_BATTLE_ANCHOR = None       # bord auquel est collé le menu de combat (ATTAQUE / FUITE) : None = le bot le reconnaît tout seul au premier combat ; sinon "left", "center" ou "right" (eggbot/layout.py)
FRAME_MIN_HEIGHT = 540        # en dessous de cette hauteur (px) de zone d'affichage, le bot prévient que les détections seront peu fiables
FRAME_ASPECT_WARN = 0.10      # prévient si le format de la zone d'affichage s'écarte de plus de 10 % du 16:9 de référence
AUTO_SCALE = True             # True = le bot mesure TOUT SEUL l'échelle réelle du jeu (Centre Pokémon, texte « Oh ? »...) et corrige les 1 à 3 % d'écart qui restent après la mise à la hauteur de référence (eggbot/autoscale.py). Plus besoin de FRAME_SCALE_FIX à la main
AUTO_SCALE_MIN_SCORE = 0.90   # confiance minimale d'un élément reconnu pour qu'on s'y fie
AUTO_SCALE_RANGE = (0.80, 1.25)   # correction automatique maximale acceptée (plus loin = mesure jugée absurde)
AUTO_SCALE_EVERY_S = 45.0     # (s) délai entre 2 vérifications quand tout est bon
AUTO_SCALE_RETRY_S = 6.0      # (s) délai avant de réessayer quand aucun élément connu n'est visible

# ----- HUD (panneau de contrôle) : où et quand il apparaît (eggbot/ui/hub.py, eggbot/ui/placement.py) -----
HUD_ALWAYS_SHOW = True        # True = le HUD s'affiche dès le lancement, MÊME si le jeu n'est pas (encore) trouvé ; il se rattache au jeu dès qu'il apparaît
HUD_SCALE = 0.0               # taille du HUD : 0 = automatique (suit la mise à l'échelle de Windows : 125 %, 150 %...), sinon 0.75 .. 3.0
HUD_TOGGLE_KEY = "f8"         # touche globale : afficher / masquer le HUD
HUD_HOME_KEY = "f9"           # touche globale : ramener le HUD à sa place d'origine (coin du jeu) s'il est perdu hors de l'écran
HUD_TASKBAR_BUTTON = True     # True = un bouton « EggBot » dans la barre des tâches : un clic ramène le HUD au premier plan (s'il est passé derrière une fenêtre, par ex. l'explorateur)
HUD_KEEP_ON_SCREEN = True     # True = le HUD est toujours replacé dans l'écran visible (jamais hors écran, même après un changement de résolution)

# ----- Surcharges de config.json / live_settings.json (À LA FIN : tous les réglages ci-dessus, y compris Bonheur et HUD shiny, sont ainsi surchargeables) -----
_RECOMPUTE_OK = {k for k in list(globals()) if k.isupper()}
DEFAULTS = {k: globals()[k] for k in _RECOMPUTE_OK}      # valeurs d'origine (avant surcharges) : sert au bouton « défaut » du HUD
for _k, _v in _O.items():
    if _k in _RECOMPUTE_OK:
        globals()[_k] = _v
    else:
        print(f"(config.json : réglage inconnu '{_k}')")
SEARCH_DIRECTION = OPPOSITE[HOME_DIRECTION]
HATCH_ONLY_COUNT = EGGS_PER_BATCH
RUNTIME["sound"], RUNTIME["hud"], RUNTIME["iv_hud"] = SOUND_ENABLED, OVERLAY_ENABLED, IV_HUD_ENABLED

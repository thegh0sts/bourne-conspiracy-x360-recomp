# tbc launcher text in German, French, Spanish and Italian, keyed by the English (the code's own).
#
# Translated by AI (Claude) and not yet checked by native speakers: the launcher says so beside its
# language selector. The source is the "Launcher Text" sheet (installer text, all 281 strings of
# 0.3.0), plus the strings added since. A string missing here shows in English, so a new English
# string never breaks a translated launcher; add its four translations here when there's time.
#
# Placeholders in {braces} stay as they are: tr() fills them in after translating.

import ctypes
import re

LANGUAGE_CODES = ("en", "de", "fr", "es", "it")
NATIVE_NAMES = {"en": "English", "de": "Deutsch", "fr": "Français", "es": "Español", "it": "Italiano"}
# The game's language setting (the launcher's Game files tab) -> a launcher language.
GAME_LANGUAGE_CODE = {"English": "en", "German": "de", "French": "fr", "Spanish": "es", "Italian": "it"}
_COLUMN = {"de": 0, "fr": 1, "es": 2, "it": 3}
_language = "en"


def set_language(code):
    global _language
    _language = code if code in LANGUAGE_CODES else "en"


def language():
    return _language


def system_language():
    """Windows' display language, if the launcher has it; else English."""
    try:
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    except (AttributeError, OSError):
        return "en"
    return {0x07: "de", 0x0C: "fr", 0x0A: "es", 0x10: "it"}.get(primary, "en")


def resolve(choice, game_language=None):
    """The launcher language for the setting: a code, or "same" (as the game; Windows' language
    when there's no game setting yet)."""
    if choice in LANGUAGE_CODES:
        return choice
    if game_language in GAME_LANGUAGE_CODE:
        return GAME_LANGUAGE_CODE[game_language]
    return system_language()


def tr(text, context=None, **values):
    """The text in the launcher's language, with {placeholders} filled in from values."""
    if _language != "en":
        row = CONTEXT.get((context, text)) or TEXT.get(text)
        if row:
            text = row[_COLUMN[_language]]
    return text.format(**values) if values else text


_PARTS = re.compile(r"^(.*?)( \([^()]*\))$")


def tr_label(label):
    """A setting's choice: the whole label if it's known, else its words in brackets at the end
    (render resolutions are built from numbers and such a part: "1680×720 (original height)")."""
    if _language == "en" or label in TEXT:
        return tr(label)
    m = _PARTS.match(label)
    if m and m.group(2) in TEXT:
        return m.group(1) + tr(m.group(2))
    return label


# The same English with another meaning: (context, English).
CONTEXT = {
    ("column", "Save"): ("Spielstand", "Sauvegarde", "Partida", "Salvataggio"),
}

TEXT = {
    'The Bourne Conspiracy': (
        'The Bourne Conspiracy',
        'The Bourne Conspiracy',
        'The Bourne Conspiracy',
        'The Bourne Conspiracy'),
    'THE BOURNE CONSPIRACY': (
        'THE BOURNE CONSPIRACY',
        'THE BOURNE CONSPIRACY',
        'THE BOURNE CONSPIRACY',
        'THE BOURNE CONSPIRACY'),
    'Launcher {version}': (
        'Launcher {version}',
        'Lanceur {version}',
        'Lanzador {version}',
        'Launcher {version}'),
    "Your game was built with {built}; this launcher is {version}. Reinstall to rebuild the game with this version's changes.": (
        'Dein Spiel wurde mit {built} erstellt, dieser Launcher ist {version}. Installiere neu, um das Spiel mit den Änderungen dieser Version neu zu erstellen.',
        'Votre jeu a été compilé avec la version {built} ; ce lanceur est la version {version}. Réinstallez pour recompiler le jeu avec les changements de cette version.',
        'Tu juego se compiló con la versión {built}; este lanzador es la {version}. Reinstala para recompilar el juego con los cambios de esta versión.',
        'Il gioco è stato compilato con la versione {built}; questo launcher è la {version}. Reinstalla per ricompilare il gioco con le modifiche di questa versione.'),
    'Reinstall now': (
        'Jetzt neu installieren',
        'Réinstaller maintenant',
        'Reinstalar ahora',
        'Reinstalla ora'),
    'Update available: {version} (you have {current}).': (
        'Update verfügbar: {version} (du hast {current}).',
        'Mise à jour disponible : {version} (vous avez la {current}).',
        'Actualización disponible: {version} (tienes la {current}).',
        'Aggiornamento disponibile: {version} (hai la {current}).'),
    'Download and update': (
        'Herunterladen und aktualisieren',
        'Télécharger et mettre à jour',
        'Descargar y actualizar',
        'Scarica e aggiorna'),
    "What's new": (
        'Was ist neu',
        'Nouveautés',
        'Novedades',
        'Novità'),
    'Game files': (
        'Spieldateien',
        'Fichiers du jeu',
        'Archivos del juego',
        'File di gioco'),
    'Display': (
        'Anzeige',
        'Affichage',
        'Pantalla',
        'Schermo'),
    'Graphics': (
        'Grafik',
        'Graphismes',
        'Gráficos',
        'Grafica'),
    'Camera': (
        'Kamera',
        'Caméra',
        'Cámara',
        'Telecamera'),
    'Controls': (
        'Steuerung',
        'Commandes',
        'Controles',
        'Comandi'),
    'Saves': (
        'Spielstände',
        'Sauvegardes',
        'Partidas guardadas',
        'Salvataggi'),
    'Achievements': (
        'Erfolge',
        'Succès',
        'Logros',
        'Obiettivi'),
    'Installed in {folder}': (
        'Installiert in {folder}',
        'Installé dans {folder}',
        'Instalado en {folder}',
        'Installato in {folder}'),
    'Reinstall from a disc image...': (
        'Von einem Disc-Abbild neu installieren...',
        'Réinstaller depuis une image disque...',
        'Reinstalar desde una imagen de disco...',
        "Reinstalla da un'immagine disco..."),
    'Use a different install...': (
        'Andere Installation verwenden...',
        'Utiliser une autre installation...',
        'Usar otra instalación...',
        "Usa un'altra installazione..."),
    'Help': (
        'Hilfe',
        'Aide',
        'Ayuda',
        'Aiuto'),
    'Open logs': (
        'Logs öffnen',
        'Ouvrir les journaux',
        'Abrir registros',
        'Apri i log'),
    'Save crash report': (
        'Absturzbericht speichern',
        'Enregistrer un rapport de plantage',
        'Guardar informe de error',
        'Salva rapporto di arresto anomalo'),
    'Check for updates': (
        'Nach Updates suchen',
        'Rechercher des mises à jour',
        'Buscar actualizaciones',
        'Cerca aggiornamenti'),
    'Game': (
        'Spiel',
        'Jeu',
        'Juego',
        'Gioco'),
    'Language': (
        'Sprache',
        'Langue',
        'Idioma',
        'Lingua'),
    'English': (
        'Englisch',
        'Anglais',
        'Inglés',
        'Inglese'),
    'German': (
        'Deutsch',
        'Allemand',
        'Alemán',
        'Tedesco'),
    'French': (
        'Französisch',
        'Français',
        'Francés',
        'Francese'),
    'Spanish': (
        'Spanisch',
        'Espagnol',
        'Español',
        'Spagnolo'),
    'Italian': (
        'Italienisch',
        'Italien',
        'Italiano',
        'Italiano'),
    "The game's voices, subtitles and text, all in this language (each language has only its own voices and subtitles). The achievement names follow it too.": (
        'Stimmen, Untertitel und Texte des Spiels, alle in dieser Sprache (jede Sprache hat nur ihre eigenen Stimmen und Untertitel). Auch die Namen der Erfolge folgen ihr.',
        "Les voix, sous-titres et textes du jeu, tous dans cette langue (chaque langue n'a que ses propres voix et sous-titres). Les noms des succès la suivent aussi.",
        'Las voces, subtítulos y textos del juego, todo en este idioma (cada idioma solo tiene sus propias voces y subtítulos). Los nombres de los logros también lo siguen.',
        'Voci, sottotitoli e testi del gioco, tutti in questa lingua (ogni lingua ha solo le proprie voci e i propri sottotitoli). Anche i nomi degli obiettivi la seguono.'),
    'Renderer': (
        'Renderer',
        'Moteur de rendu',
        'Renderizador',
        'Renderer'),
    'Native (Vulkan, recommended)': (
        'Nativ (Vulkan, empfohlen)',
        'Natif (Vulkan, recommandé)',
        'Nativo (Vulkan, recomendado)',
        'Nativo (Vulkan, consigliato)'),
    'Xenos (Direct3D 12)': (
        'Xenos (Direct3D 12)',
        'Xenos (Direct3D 12)',
        'Xenos (Direct3D 12)',
        'Xenos (Direct3D 12)'),
    'Fullscreen': (
        'Vollbild',
        'Plein écran',
        'Pantalla completa',
        'Schermo intero'),
    'Output resolution': (
        'Ausgabeauflösung',
        'Résolution de sortie',
        'Resolución de salida',
        'Risoluzione di uscita'),
    'Original (720p)': (
        'Original (720p)',
        'Originale (720p)',
        'Original (720p)',
        'Originale (720p)'),
    '1080p': (
        '1080p',
        '1080p',
        '1080p',
        '1080p'),
    '1440p': (
        '1440p',
        '1440p',
        '1440p',
        '1440p'),
    '4K': (
        '4K',
        '4K',
        '4K',
        '4K'),
    '2560×1080 ultrawide (experimental)': (
        '2560×1080 Ultrawide (experimentell)',
        '2560×1080 ultra-large (expérimental)',
        '2560×1080 ultrapanorámico (experimental)',
        '2560×1080 ultrawide (sperimentale)'),
    '3440×1440 ultrawide (experimental)': (
        '3440×1440 Ultrawide (experimentell)',
        '3440×1440 ultra-large (expérimental)',
        '3440×1440 ultrapanorámico (experimental)',
        '3440×1440 ultrawide (sperimentale)'),
    '3840×1600 ultrawide (experimental)': (
        '3840×1600 Ultrawide (experimentell)',
        '3840×1600 ultra-large (expérimental)',
        '3840×1600 ultrapanorámico (experimental)',
        '3840×1600 ultrawide (sperimentale)'),
    'Ultrawide outputs are experimental and need the native renderer.': (
        'Ultrawide-Ausgaben sind experimentell und benötigen den nativen Renderer.',
        'Les sorties ultra-larges sont expérimentales et nécessitent le moteur de rendu natif.',
        'Las salidas ultrapanorámicas son experimentales y necesitan el renderizador nativo.',
        'Le uscite ultrawide sono sperimentali e richiedono il renderer nativo.'),
    'Render resolution (sharper, slower)': (
        'Renderauflösung (schärfer, langsamer)',
        'Résolution de rendu (plus nette, plus lente)',
        'Resolución de renderizado (más nítida, más lenta)',
        'Risoluzione di rendering (più nitida, più lenta)'),
    '1280×720 (original)': (
        '1280×720 (original)',
        '1280×720 (originale)',
        '1280×720 (original)',
        '1280×720 (originale)'),
    '1920×1080 (Xenos: 1440p)': (
        '1920×1080 (Xenos: 1440p)',
        '1920×1080 (Xenos : 1440p)',
        '1920×1080 (Xenos: 1440p)',
        '1920×1080 (Xenos: 1440p)'),
    '2560×1440 (demanding)': (
        '2560×1440 (anspruchsvoll)',
        '2560×1440 (exigeant)',
        '2560×1440 (exigente)',
        '2560×1440 (impegnativo)'),
    '3840×2160 (very demanding)': (
        '3840×2160 (sehr anspruchsvoll)',
        '3840×2160 (très exigeant)',
        '3840×2160 (muy exigente)',
        '3840×2160 (molto impegnativo)'),
    ' (original height)': (
        ' (Originalhöhe)',
        " (hauteur d'origine)",
        ' (altura original)',
        ' (altezza originale)'),
    ' (your screen)': (
        ' (dein Bildschirm)',
        ' (votre écran)',
        ' (tu pantalla)',
        ' (il tuo schermo)'),
    ' (very demanding)': (
        ' (sehr anspruchsvoll)',
        ' (très exigeant)',
        ' (muy exigente)',
        ' (molto impegnativo)'),
    'Graphics path': (
        'Grafikpfad',
        'Chemin graphique',
        'Ruta gráfica',
        'Percorso grafico'),
    'Auto (ROV above 720p)': (
        'Automatisch (ROV über 720p)',
        'Auto (ROV au-dessus de 720p)',
        'Automático (ROV por encima de 720p)',
        'Automatico (ROV sopra 720p)'),
    'Render targets (RTV)': (
        'Render-Targets (RTV)',
        'Cibles de rendu (RTV)',
        'Destinos de renderizado (RTV)',
        'Render target (RTV)'),
    'Shader EDRAM (ROV)': (
        'Shader-EDRAM (ROV)',
        'EDRAM par shader (ROV)',
        'EDRAM por shader (ROV)',
        'EDRAM via shader (ROV)'),
    'Upscaling filter': (
        'Skalierungsfilter',
        "Filtre de mise à l'échelle",
        'Filtro de escalado',
        'Filtro di upscaling'),
    'Bilinear (original)': (
        'Bilinear (original)',
        "Bilinéaire (d'origine)",
        'Bilineal (original)',
        'Bilineare (originale)'),
    'FSR (sharper 3D, softer text)': (
        'FSR (schärferes 3D, weicherer Text)',
        'FSR (3D plus net, texte plus doux)',
        'FSR (3D más nítido, texto más suave)',
        'FSR (3D più nitido, testo più morbido)'),
    'CAS (sharpen only)': (
        'CAS (nur Schärfen)',
        'CAS (netteté uniquement)',
        'CAS (solo nitidez)',
        'CAS (solo nitidezza)'),
    'Anti-aliasing': (
        'Kantenglättung',
        'Anticrénelage',
        'Antialiasing',
        'Antialiasing'),
    'On': (
        'An',
        'Activé',
        'Activado',
        'Attivato'),
    'Off': (
        'Aus',
        'Désactivé',
        'Desactivado',
        'Disattivato'),
    'FXAA': (
        'FXAA',
        'FXAA',
        'FXAA',
        'FXAA'),
    'FXAA (strong)': (
        'FXAA (stark)',
        'FXAA (fort)',
        'FXAA (fuerte)',
        'FXAA (forte)'),
    'Frame rate': (
        'Bildrate',
        "Fréquence d'images",
        'Velocidad de fotogramas',
        'Frequenza fotogrammi'),
    '30 (original)': (
        '30 (original)',
        "30 (d'origine)",
        '30 (original)',
        '30 (originale)'),
    '120 (experimental)': (
        '120 (experimentell)',
        '120 (expérimental)',
        '120 (experimental)',
        '120 (sperimentale)'),
    '144 (experimental)': (
        '144 (experimentell)',
        '144 (expérimental)',
        '144 (experimental)',
        '144 (sperimentale)'),
    'Unlimited (experimental)': (
        'Unbegrenzt (experimentell)',
        'Illimitée (expérimental)',
        'Ilimitada (experimental)',
        'Illimitata (sperimentale)'),
    'FPS counter': (
        'FPS-Anzeige',
        "Compteur d'IPS",
        'Contador de FPS',
        'Contatore FPS'),
    'FPS': (
        'FPS',
        'IPS',
        'FPS',
        'FPS'),
    'Detailed (GPU, CPU, memory)': (
        'Detailliert (GPU, CPU, Speicher)',
        'Détaillé (GPU, CPU, mémoire)',
        'Detallado (GPU, CPU, memoria)',
        'Dettagliato (GPU, CPU, memoria)'),
    'VSync (off: may tear, can be faster)': (
        'VSync (aus: kann reißen, kann schneller sein)',
        'VSync (désactivée : déchirures possibles, peut être plus rapide)',
        'VSync (desactivada: puede haber tearing, puede ir más rápido)',
        'VSync (disattivata: possibile tearing, può essere più veloce)'),
    'Original Xbox 360 frame pacing (slower)': (
        'Original-Xbox-360-Bildtakt (langsamer)',
        "Cadence d'images de la Xbox 360 d'origine (plus lente)",
        'Ritmo de fotogramas original de Xbox 360 (más lento)',
        'Cadenza fotogrammi originale Xbox 360 (più lenta)'),
    'Achievement pop-ups': (
        'Erfolgs-Pop-ups',
        'Notifications de succès',
        'Avisos de logros',
        'Popup degli obiettivi'),
    'Native renderer by the Skullburglar project (github.com/nlwstein/skullburglar, BSD 3-Clause).': (
        'Nativer Renderer vom Skullburglar-Projekt (github.com/nlwstein/skullburglar, BSD 3-Clause).',
        'Moteur de rendu natif par le projet Skullburglar (github.com/nlwstein/skullburglar, BSD 3-Clause).',
        'Renderizador nativo del proyecto Skullburglar (github.com/nlwstein/skullburglar, BSD 3-Clause).',
        'Renderer nativo del progetto Skullburglar (github.com/nlwstein/skullburglar, BSD 3-Clause).'),
    'Motion blur': (
        'Bewegungsunschärfe',
        'Flou de mouvement',
        'Desenfoque de movimiento',
        'Sfocatura di movimento'),
    'Depth of field': (
        'Tiefenschärfe',
        'Profondeur de champ',
        'Profundidad de campo',
        'Profondità di campo'),
    'Bloom': (
        'Bloom',
        'Bloom',
        'Bloom',
        'Bloom'),
    'Lens flares': (
        'Linsenreflexe',
        "Reflets d'objectif",
        'Destellos de lente',
        'Riflessi lente'),
    'Heat haze / distortion': (
        'Hitzeflimmern / Verzerrung',
        'Brume de chaleur / distorsion',
        'Calima / distorsión',
        'Foschia di calore / distorsione'),
    'Brightness (%)': (
        'Helligkeit (%)',
        'Luminosité (%)',
        'Brillo (%)',
        'Luminosità (%)'),
    'Brightness is for the native renderer (Xenos ignores it); black and white stay as they are.': (
        'Helligkeit gilt für den nativen Renderer (Xenos ignoriert sie); Schwarz und Weiß bleiben unverändert.',
        "La luminosité s'applique au moteur de rendu natif (Xenos l'ignore) ; le noir et le blanc restent inchangés.",
        'El brillo es para el renderizador nativo (Xenos lo ignora); el negro y el blanco no cambian.',
        'La luminosità vale per il renderer nativo (Xenos la ignora); nero e bianco restano invariati.'),
    'Field of view (%)': (
        'Sichtfeld (%)',
        'Champ de vision (%)',
        'Campo de visión (%)',
        'Campo visivo (%)'),
    'Look further up and down': (
        'Weiter nach oben und unten schauen',
        'Regarder plus loin en haut et en bas',
        'Mirar más arriba y abajo',
        'Guarda più in alto e in basso'),
    'No camera auto-recentre': (
        'Keine automatische Kamera-Zentrierung',
        'Pas de recentrage automatique de la caméra',
        'Sin recentrado automático de la cámara',
        'Nessun ricentramento automatico della telecamera'),
    'Linear stick turning (no turn acceleration, controller)': (
        'Lineares Stick-Drehen (keine Dreh-Beschleunigung, Controller)',
        'Rotation linéaire au stick (sans accélération, manette)',
        'Giro lineal con el stick (sin aceleración de giro, mando)',
        'Rotazione lineare con lo stick (senza accelerazione, controller)'),
    'Fight attacks on the triggers (RT light, LT heavy; controller)': (
        'Kampfangriffe auf den Triggern (RT leicht, LT schwer; Controller)',
        'Attaques au corps à corps sur les gâchettes (RT légère, LT lourde ; manette)',
        'Ataques cuerpo a cuerpo en los gatillos (RT ligero, LT fuerte; mando)',
        'Attacchi corpo a corpo sui grilletti (RT leggero, LT pesante; controller)'),
    'Second render thread': (
        'Zweiter Render-Thread',
        'Second thread de rendu',
        'Segundo hilo de renderizado',
        'Secondo thread di rendering'),
    'Second render thread is for the native renderer: it records the GPU\'s work on another CPU thread, for a higher frame rate in busy scenes. Turn it off if the picture shows glitches.': (
        'Der zweite Render-Thread ist für den nativen Renderer: Er zeichnet die Arbeit der GPU auf einem anderen CPU-Thread auf, für eine höhere Bildrate in aufwendigen Szenen. Deaktiviere ihn, wenn das Bild Fehler zeigt.',
        'Le second thread de rendu concerne le moteur de rendu natif : il enregistre le travail du GPU sur un autre thread du processeur, pour une fréquence d\'images plus élevée dans les scènes chargées. Désactivez-le si l\'image présente des défauts.',
        'El segundo hilo de renderizado es para el renderizador nativo: graba el trabajo de la GPU en otro hilo de la CPU, para una mayor tasa de fotogramas en escenas exigentes. Desactívalo si la imagen muestra fallos.',
        'Il secondo thread di rendering è per il renderer nativo: registra il lavoro della GPU su un altro thread della CPU, per un frame rate più alto nelle scene complesse. Disattivalo se l\'immagine mostra difetti.'),
    'Looking for Podman or Docker (the build runs in a container)...': (
        'Suche nach Podman oder Docker (der Build läuft in einem Container)...',
        'Recherche de Podman ou Docker (la compilation se fait dans un conteneur)...',
        'Buscando Podman o Docker (la compilación se hace en un contenedor)...',
        'Ricerca di Podman o Docker (la compilazione avviene in un container)...'),
    'Downloading the build container (about 2 GB, first install only)...': (
        'Build-Container wird heruntergeladen (etwa 2 GB, nur bei der ersten Installation)...',
        'Téléchargement du conteneur de compilation (environ 2 Go, première installation seulement)...',
        'Descargando el contenedor de compilación (unos 2 GB, solo la primera instalación)...',
        'Download del container di compilazione (circa 2 GB, solo alla prima installazione)...'),
    'Podman wasn\'t found. SteamOS 3.5 and newer include it: update SteamOS (Settings, System), then run the installer again.': (
        'Podman wurde nicht gefunden. SteamOS 3.5 und neuer enthalten es: Aktualisiere SteamOS (Einstellungen, System) und starte den Installer dann erneut.',
        'Podman est introuvable. SteamOS 3.5 et plus récent l\'incluent : mettez SteamOS à jour (Paramètres, Système), puis relancez l\'installateur.',
        'No se encontró Podman. SteamOS 3.5 y posteriores lo incluyen: actualiza SteamOS (Ajustes, Sistema) y vuelve a ejecutar el instalador.',
        'Podman non trovato. SteamOS 3.5 e successivi lo includono: aggiorna SteamOS (Impostazioni, Sistema), poi riavvia il programma di installazione.'),
    'The game is built in a container, and neither Podman nor Docker was found.\nInstall Podman with your package manager{command}, then run the installer again.': (
        'Das Spiel wird in einem Container gebaut, aber weder Podman noch Docker wurde gefunden.\nInstalliere Podman mit deinem Paketmanager{command} und starte den Installer dann erneut.',
        'Le jeu est compilé dans un conteneur, et ni Podman ni Docker n\'a été trouvé.\nInstallez Podman avec votre gestionnaire de paquets{command}, puis relancez l\'installateur.',
        'El juego se compila en un contenedor y no se encontró ni Podman ni Docker.\nInstala Podman con tu gestor de paquetes{command} y vuelve a ejecutar el instalador.',
        'Il gioco viene compilato in un container, ma non sono stati trovati né Podman né Docker.\nInstalla Podman con il tuo gestore di pacchetti{command}, poi riavvia il programma di installazione.'),
    'The installer reads your ISO and builds the game on this PC, inside a container (Podman or Docker), so nothing else needs installing. The first install downloads the build container (about 2 GB) and can take a while. The Linux version is an experimental beta.': (
        'Der Installer liest deine ISO und baut das Spiel auf diesem PC in einem Container (Podman oder Docker), sodass sonst nichts installiert werden muss. Die erste Installation lädt den Build-Container herunter (etwa 2 GB) und kann eine Weile dauern. Die Linux-Version ist eine experimentelle Beta.',
        'L\'installateur lit votre ISO et compile le jeu sur ce PC, dans un conteneur (Podman ou Docker) : rien d\'autre à installer. La première installation télécharge le conteneur de compilation (environ 2 Go) et peut prendre un moment. La version Linux est une bêta expérimentale.',
        'El instalador lee tu ISO y compila el juego en este PC, dentro de un contenedor (Podman o Docker), así que no hace falta instalar nada más. La primera instalación descarga el contenedor de compilación (unos 2 GB) y puede tardar un rato. La versión para Linux es una beta experimental.',
        'Il programma di installazione legge la tua ISO e compila il gioco su questo PC, dentro un container (Podman o Docker), quindi non serve installare altro. La prima installazione scarica il container di compilazione (circa 2 GB) e può richiedere un po\' di tempo. La versione Linux è una beta sperimentale.'),
    'Keyboard and mouse': (
        'Tastatur und Maus',
        'Clavier et souris',
        'Teclado y ratón',
        'Tastiera e mouse'),
    'Key binds': (
        'Tastenbelegung',
        'Touches',
        'Asignación de teclas',
        'Tasti'),
    'Stick dead zone (%)': (
        'Stick-Totzone (%)',
        'Zone morte du stick (%)',
        'Zona muerta del stick (%)',
        'Zona morta dello stick (%)'),
    'Stick turn speed (%)': (
        'Stick-Drehgeschwindigkeit (%)',
        'Vitesse de rotation du stick (%)',
        'Velocidad de giro del stick (%)',
        'Velocità di rotazione dello stick (%)'),
    'Controller vibration (%, 0 = off)': (
        'Controller-Vibration (%, 0 = aus)',
        'Vibrations de la manette (%, 0 = désactivées)',
        'Vibración del mando (%, 0 = desactivada)',
        'Vibrazione del controller (%, 0 = disattivata)'),
    'Mouse': (
        'Maus',
        'Souris',
        'Ratón',
        'Mouse'),
    'Mouse turns the camera directly (mouse look)': (
        'Maus dreht die Kamera direkt (Maussteuerung)',
        'La souris tourne directement la caméra (visée souris)',
        'El ratón gira la cámara directamente (vista con ratón)',
        'Il mouse ruota direttamente la telecamera (mouse look)'),
    'Direct (1:1)': (
        'Direkt (1:1)',
        'Direct (1:1)',
        'Directo (1:1)',
        'Diretto (1:1)'),
    'Mouse sensitivity (%)': (
        'Mausempfindlichkeit (%)',
        'Sensibilité de la souris (%)',
        'Sensibilidad del ratón (%)',
        'Sensibilità del mouse (%)'),
    'Aiming sensitivity (% of mouse)': (
        'Zielempfindlichkeit (% der Maus)',
        'Sensibilité de visée (% de la souris)',
        'Sensibilidad al apuntar (% del ratón)',
        'Sensibilità di mira (% del mouse)'),
    'Stick camera smoothing (%)': (
        'Kameraglättung des Sticks (%)',
        'Lissage de la caméra au stick (%)',
        'Suavizado de cámara con stick (%)',
        'Smussamento della telecamera con lo stick (%)'),
    "Stick turn speed now also raises the camera's top turn rate (full stick). Smoothing: how much of the game's camera easing stays (lower is more responsive). No turn acceleration: Camera tab, Linear stick turning.": (
        'Die Stick-Drehgeschwindigkeit erhöht jetzt auch die höchste Drehrate der Kamera (Stick ganz ausgelenkt). Glättung: wie viel der Kameraverzögerung des Spiels bleibt (weniger reagiert direkter). Ohne Drehbeschleunigung: Reiter Kamera, Lineares Stick-Drehen.',
        "La vitesse de rotation du stick augmente désormais aussi la vitesse maximale de la caméra (stick à fond). Lissage : la part de l'amortissement de caméra du jeu conservée (moins = plus réactif). Sans accélération de rotation : onglet Caméra, Rotation linéaire au stick.",
        'La velocidad de giro del stick ahora también sube la velocidad máxima de la cámara (stick a fondo). Suavizado: cuánto del suavizado de cámara del juego se mantiene (menos es más directo). Sin aceleración de giro: pestaña Cámara, Giro lineal con el stick.',
        'La velocità di rotazione dello stick ora aumenta anche la velocità massima della telecamera (stick al massimo). Smussamento: quanto dello smussamento della telecamera del gioco resta (meno è più reattivo). Senza accelerazione di rotazione: scheda Telecamera, Rotazione lineare con lo stick.'),
    'Custom aiming reticle size': (
        'Eigene Fadenkreuzgröße',
        'Taille du réticule personnalisée',
        'Tamaño de retícula personalizado',
        'Dimensione del reticolo personalizzata'),
    'Aiming reticle size (%)': (
        'Größe des Fadenkreuzes (%)',
        'Taille du réticule (%)',
        'Tamaño de la retícula (%)',
        'Dimensione del reticolo (%)'),
    'reticle size not changed: {error}': (
        'Fadenkreuzgröße nicht geändert: {error}',
        'taille du réticule inchangée : {error}',
        'tamaño de la retícula sin cambiar: {error}',
        'dimensione del reticolo non cambiata: {error}'),
    'Enabled': (
        'Aktiviert',
        'Activé',
        'Activado',
        'Attivato'),
    'Disabled': (
        'Deaktiviert',
        'Désactivé',
        'Desactivado',
        'Disattivato'),
    'Credits': (
        'Mitwirkende',
        'Crédits',
        'Créditos',
        'Riconoscimenti'),
    'Website': (
        'Website',
        'Site web',
        'Sitio web',
        'Sito web'),
    'Original': (
        'Original',
        'Original',
        'Original',
        'Originale'),
    'FXAA strong': (
        'FXAA stark',
        'FXAA fort',
        'FXAA fuerte',
        'FXAA forte'),
    'Detailed': (
        'Detailliert',
        'Détaillé',
        'Detallado',
        'Dettagliato'),
    'Keyboard and mouse map': (
        'Tastatur- und Mausbelegung',
        'Commandes clavier et souris',
        'Controles de teclado y ratón',
        'Comandi tastiera e mouse'),
    'Controller': (
        'Controller',
        'Manette',
        'Mando',
        'Controller'),
    'Auto': (
        'Automatisch',
        'Auto',
        'Automático',
        'Automatico'),
    'Bilinear': (
        'Bilinear',
        'Bilinéaire',
        'Bilineal',
        'Bilineare'),
    'FSR 1 upscaling and CAS sharpening.': (
        'FSR-1-Hochskalierung und CAS-Schärfung.',
        "Mise à l'échelle FSR 1 et netteté CAS.",
        'Escalado FSR 1 y nitidez CAS.',
        'Upscaling FSR 1 e nitidezza CAS.'),
    'If the game crashes or misbehaves: the logs show what happened, and a crash report gathers them into one file to send with a bug report.': (
        'Wenn das Spiel abstürzt oder Fehler macht: Die Protokolle zeigen, was passiert ist, und ein Absturzbericht fasst sie in einer Datei zusammen, die du einer Fehlermeldung beilegen kannst.',
        "Si le jeu plante ou se comporte mal : les journaux montrent ce qui s'est passé, et un rapport de plantage les rassemble dans un seul fichier à joindre à un signalement de bug.",
        'Si el juego se cuelga o falla: los registros muestran qué pasó, y un informe de fallo los reúne en un solo archivo para enviar con un informe de error.',
        'Se il gioco si blocca o non funziona bene: i log mostrano cosa è successo, e un rapporto di crash li riunisce in un unico file da allegare a una segnalazione di bug.'),
    'The recompiler and runtime that turn the Xbox 360 game into a PC program, built from the Xenia emulator.': (
        'Der Recompiler und die Laufzeitumgebung, die das Xbox-360-Spiel zu einem PC-Programm machen, entstanden aus dem Xenia-Emulator.',
        "Le recompilateur et l'environnement d'exécution qui font du jeu Xbox 360 un programme PC, issus de l'émulateur Xenia.",
        'El recompilador y el entorno de ejecución que convierten el juego de Xbox 360 en un programa de PC, derivados del emulador Xenia.',
        "Il ricompilatore e il runtime che trasformano il gioco Xbox 360 in un programma per PC, derivati dall'emulatore Xenia."),
    'Save settings': (
        'Einstellungen speichern',
        'Enregistrer les réglages',
        'Guardar ajustes',
        'Salva impostazioni'),
    'Native': (
        'Nativ',
        'Natif',
        'Nativo',
        'Nativo'),
    'Fight attacks on the triggers': (
        'Kampfangriffe auf den Triggern',
        'Attaques de combat sur les gâchettes',
        'Ataques de combate en los gatillos',
        'Attacchi in combattimento sui grilletti'),
    'Linear stick turning': (
        'Lineares Stick-Drehen',
        'Rotation linéaire au stick',
        'Giro lineal con el stick',
        'Rotazione lineare con lo stick'),
    'Original Xbox 360 frame pacing': (
        'Originales Xbox-360-Frame-Pacing',
        "Cadence d'images Xbox 360 d'origine",
        'Ritmo de fotogramas original de Xbox 360',
        'Cadenza dei fotogrammi originale Xbox 360'),
    "Also raises the camera's top turn rate (full stick).": (
        'Erhöht auch die höchste Drehrate der Kamera (Stick ganz ausgelenkt).',
        'Augmente aussi la vitesse maximale de la caméra (stick à fond).',
        'También sube la velocidad máxima de giro de la cámara (stick a fondo).',
        'Aumenta anche la velocità massima di rotazione della telecamera (stick al massimo).'),
    'Controller: no turn acceleration, the stick turns at its top rate straight away.': (
        'Controller: keine Drehbeschleunigung, der Stick dreht sofort mit voller Geschwindigkeit.',
        "Manette : pas d'accélération, le stick tourne tout de suite à sa vitesse maximale.",
        'Mando: sin aceleración de giro, el stick gira a su velocidad máxima desde el principio.',
        'Controller: nessuna accelerazione, lo stick ruota subito alla velocità massima.'),
    "How much of the game's camera easing stays with mouse look: lower is more responsive.": (
        'Wie viel der Kameraverzögerung des Spiels beim Mausblick bleibt: weniger reagiert direkter.',
        "La part de l'amortissement de caméra du jeu conservée avec la visée à la souris : moins = plus réactif.",
        'Cuánto del suavizado de cámara del juego se mantiene con la vista con ratón: menos es más directo.',
        'Quanto dello smussamento della telecamera del gioco resta con la visuale col mouse: meno è più reattivo.'),
    "How much of the game's camera easing stays: lower is more responsive.": (
        'Wie viel der Kameraverzögerung des Spiels bleibt: weniger reagiert direkter.',
        "La part de l'amortissement de caméra du jeu conservée : moins = plus réactif.",
        'Cuánto del suavizado de cámara del juego se mantiene: menos es más directo.',
        'Quanto dello smussamento della telecamera del gioco resta: meno è più reattivo.'),
    'How the picture is scaled to your screen. FSR gives sharper 3D but softer text; CAS only sharpens.': (
        'Wie das Bild auf deinen Bildschirm skaliert wird. FSR macht 3D schärfer, aber Text weicher; CAS schärft nur.',
        "Comment l'image est mise à l'échelle de votre écran. FSR rend la 3D plus nette mais le texte plus doux ; CAS ne fait qu'accentuer.",
        'Cómo se escala la imagen a tu pantalla. FSR da un 3D más nítido pero texto más suave; CAS solo enfoca.',
        "Come l'immagine viene adattata al tuo schermo. FSR rende il 3D più nitido ma il testo più morbido; CAS aumenta solo la nitidezza."),
    'Native (Vulkan) is recommended. Xenos (Direct3D 12) is the fallback if the native renderer has trouble on your PC.': (
        'Nativ (Vulkan) wird empfohlen. Xenos (Direct3D 12) ist die Ausweichlösung, falls der native Renderer auf deinem PC Probleme macht.',
        'Natif (Vulkan) est recommandé. Xenos (Direct3D 12) est la solution de repli si le rendu natif pose problème sur votre PC.',
        'Se recomienda Nativo (Vulkan). Xenos (Direct3D 12) es la alternativa si el renderizador nativo da problemas en tu PC.',
        "Si consiglia Nativo (Vulkan). Xenos (Direct3D 12) è l'alternativa se il renderer nativo dà problemi sul tuo PC."),
    'Native renderer only (Xenos ignores it). Black and white stay as they are.': (
        'Nur nativer Renderer (Xenos ignoriert es). Schwarz und Weiß bleiben, wie sie sind.',
        "Rendu natif uniquement (Xenos l'ignore). Le noir et le blanc restent tels quels.",
        'Solo renderizador nativo (Xenos lo ignora). El negro y el blanco no cambian.',
        'Solo renderer nativo (Xenos lo ignora). Il nero e il bianco restano invariati.'),
    "Native renderer only: keeps floors, roads and walls sharp at an angle. The HUD and text keep the game's own filtering.": (
        'Nur nativer Renderer: hält Böden, Straßen und Wände auch schräg betrachtet scharf. HUD und Text behalten die Filterung des Spiels.',
        'Rendu natif uniquement : garde les sols, routes et murs nets vus de biais. Le HUD et le texte gardent le filtrage du jeu.',
        'Solo renderizador nativo: mantiene nítidos suelos, carreteras y paredes en ángulo. El HUD y el texto conservan el filtrado del juego.',
        'Solo renderer nativo: mantiene nitidi pavimenti, strade e muri visti di sbieco. HUD e testo mantengono il filtraggio del gioco.'),
    'Shader cache': (
        'Shader-Cache',
        'Cache des shaders',
        'Caché de shaders',
        'Cache degli shader'),
    "The renderers keep the shaders they build, so they aren't built again. If the picture shows glitches after an update, clearing makes the game build them again as it meets them (some stutter at first).": (
        'Die Renderer speichern die Shader, die sie erstellen, damit sie nicht erneut erstellt werden. Zeigt das Bild nach einem Update Fehler, lässt Leeren das Spiel sie neu erstellen, sobald es auf sie trifft (anfangs etwas Ruckeln).',
        "Les moteurs de rendu conservent les shaders qu'ils créent, pour ne pas les recréer. Si l'image présente des défauts après une mise à jour, vider le cache fait que le jeu les recrée au fur et à mesure (quelques saccades au début).",
        'Los renderizadores guardan los shaders que crean para no crearlos de nuevo. Si la imagen muestra fallos tras una actualización, vaciarla hace que el juego los vuelva a crear según los encuentra (algunos tirones al principio).',
        "I renderer conservano gli shader che creano, così non vengono ricreati. Se l'immagine mostra difetti dopo un aggiornamento, svuotarla fa sì che il gioco li ricrei man mano che li incontra (qualche scatto all'inizio)."),
    'Clear shader cache': (
        'Shader-Cache leeren',
        'Vider le cache des shaders',
        'Vaciar la caché de shaders',
        'Svuota la cache degli shader'),
    'The shader cache is already empty: the game builds it as it goes.': (
        'Der Shader-Cache ist bereits leer: Das Spiel erstellt ihn nach und nach.',
        'Le cache des shaders est déjà vide : le jeu le crée au fur et à mesure.',
        'La caché de shaders ya está vacía: el juego la crea sobre la marcha.',
        'La cache degli shader è già vuota: il gioco la crea man mano.'),
    'Delete the shader cache? The game builds it again as it meets the shaders (some stutter at first).': (
        'Shader-Cache löschen? Das Spiel erstellt ihn neu, sobald es auf die Shader trifft (anfangs etwas Ruckeln).',
        "Supprimer le cache des shaders ? Le jeu le recrée au fur et à mesure qu'il rencontre les shaders (quelques saccades au début).",
        '¿Borrar la caché de shaders? El juego la vuelve a crear según encuentra los shaders (algunos tirones al principio).',
        "Eliminare la cache degli shader? Il gioco la ricrea man mano che incontra gli shader (qualche scatto all'inizio)."),
    "Couldn't delete {folder}: {error}\nIs the game still running?": (
        '{folder} konnte nicht gelöscht werden: {error}\nLäuft das Spiel noch?',
        'Impossible de supprimer {folder} : {error}\nLe jeu est-il encore lancé ?',
        'No se pudo borrar {folder}: {error}\n¿Sigue abierto el juego?',
        'Impossibile eliminare {folder}: {error}\nIl gioco è ancora in esecuzione?'),
    'Shader cache cleared: the game builds it again as it goes.': (
        'Shader-Cache geleert: Das Spiel erstellt ihn nach und nach neu.',
        'Cache des shaders vidé : le jeu le recrée au fur et à mesure.',
        'Caché de shaders vaciada: el juego la vuelve a crear sobre la marcha.',
        'Cache degli shader svuotata: il gioco la ricrea man mano.'),
    "2 records the drawing on a second thread: faster in busy scenes. 3 also copies textures on a third thread, for fewer hitches when areas load. 4 also copies the game's changing data on a fourth. Auto picks {n} on this PC. Go back to 1 if the picture flickers or objects go missing.": (
        '2 zeichnet die Befehle in einem zweiten Thread auf: schneller in vollen Szenen. 3 kopiert zusätzlich Texturen in einem dritten Thread, für weniger Ruckler beim Laden von Bereichen. 4 kopiert außerdem die sich ändernden Daten des Spiels in einem vierten. Auto wählt auf diesem PC {n}. Zurück auf 1, wenn das Bild flackert oder Objekte fehlen.',
        "2 enregistre le rendu sur un deuxième thread : plus rapide dans les scènes chargées. 3 copie aussi les textures sur un troisième thread, pour moins d'à-coups au chargement des zones. 4 copie en plus les données changeantes du jeu sur un quatrième. Auto choisit {n} sur ce PC. Revenez à 1 si l'image scintille ou si des objets disparaissent.",
        '2 graba el dibujado en un segundo hilo: más rápido en escenas cargadas. 3 también copia las texturas en un tercer hilo, para menos tirones al cargar zonas. 4 copia además los datos cambiantes del juego en un cuarto. Automático elige {n} en este PC. Vuelve a 1 si la imagen parpadea o faltan objetos.',
        "2 registra il disegno su un secondo thread: più veloce nelle scene affollate. 3 copia anche le texture su un terzo thread, per meno scatti quando si caricano le zone. 4 copia inoltre i dati che cambiano del gioco su un quarto. Automatico sceglie {n} su questo PC. Torna a 1 se l'immagine sfarfalla o mancano oggetti."),
    'Black and white stay as they are.': (
        'Schwarz und Weiß bleiben, wie sie sind.',
        'Le noir et le blanc restent tels quels.',
        'El negro y el blanco no cambian.',
        'Il nero e il bianco restano invariati.'),
    "Keeps floors, roads and walls sharp at an angle. The HUD and text keep the game's own filtering.": (
        'Hält Böden, Straßen und Wände auch schräg betrachtet scharf. HUD und Text behalten die Filterung des Spiels.',
        "Garde les sols, routes et murs nets vus de biais. L'interface et le texte gardent le filtrage du jeu.",
        'Mantiene nítidos suelos, carreteras y paredes vistos en ángulo. El HUD y el texto conservan el filtrado del juego.',
        "Mantiene nitidi pavimenti, strade e muri visti di sbieco. L'HUD e il testo mantengono il filtro del gioco."),
    "The renderer isn't installed next to the game (rexgpu-native is missing). Repair the install from the Game files tab.": (
        'Der Renderer ist nicht beim Spiel installiert (rexgpu-native fehlt). Repariere die Installation im Tab „Spieldateien“.',
        "Le moteur de rendu n'est pas installé à côté du jeu (rexgpu-native est absent). Réparez l'installation depuis l'onglet Fichiers du jeu.",
        'El renderizador no está instalado junto al juego (falta rexgpu-native). Repara la instalación desde la pestaña Archivos del juego.',
        "Il renderer non è installato accanto al gioco (manca rexgpu-native). Ripara l'installazione dalla scheda File di gioco."),
    "The renderer keeps the shaders it builds, so they aren't built again. If the picture shows glitches after an update, clearing makes the game build them again as it meets them (some stutter at first).": (
        'Der Renderer speichert die Shader, die er erstellt, damit sie nicht erneut erstellt werden. Zeigt das Bild nach einem Update Fehler, lässt Leeren das Spiel sie neu erstellen, sobald es auf sie trifft (anfangs etwas Ruckeln).',
        "Le moteur de rendu conserve les shaders qu'il crée, pour ne pas les recréer. Si l'image présente des défauts après une mise à jour, vider le cache fait que le jeu les recrée au fur et à mesure (quelques saccades au début).",
        'El renderizador guarda los shaders que crea para no crearlos de nuevo. Si la imagen muestra fallos tras una actualización, vaciarla hace que el juego los vuelva a crear según los encuentra (algunos tirones al principio).',
        "Il renderer conserva gli shader che crea, così non vengono ricreati. Se l'immagine mostra difetti dopo un aggiornamento, svuotarla fa sì che il gioco li ricrei man mano che li incontra (qualche scatto all'inizio)."),
    "Your screen's shape. 21:9 (ultrawide) is experimental.": (
        'Die Form deines Bildschirms. 21:9 (Ultrawide) ist experimentell.',
        'La forme de votre écran. Le 21:9 (ultralarge) est expérimental.',
        'La forma de tu pantalla. 21:9 (ultrapanorámico) es experimental.',
        'La forma del tuo schermo. Il 21:9 (ultrawide) è sperimentale.'),
    'Depth of field / Bloom': (
        'Tiefenschärfe / Bloom',
        'Profondeur de champ / Bloom',
        'Profundidad de campo / Bloom',
        'Profondità di campo / Bloom'),
    'Smooths jagged edges. SMAA keeps textures and text sharper and handles thin lines better; FXAA is softer. Matters most at 720p and 1080p render resolution.': (
        'Glättet gezackte Kanten. SMAA hält Texturen und Text schärfer und kommt besser mit dünnen Linien zurecht; FXAA ist weicher. Am wichtigsten bei 720p und 1080p Renderauflösung.',
        'Lisse les bords crénelés. SMAA garde les textures et le texte plus nets et gère mieux les lignes fines ; FXAA est plus doux. Surtout utile en résolution de rendu 720p et 1080p.',
        'Suaviza los bordes dentados. SMAA mantiene las texturas y el texto más nítidos y maneja mejor las líneas finas; FXAA es más suave. Importa sobre todo a 720p y 1080p de resolución de renderizado.',
        'Ammorbidisce i bordi seghettati. SMAA mantiene texture e testo più nitidi e gestisce meglio le linee sottili; FXAA è più morbido. Conta soprattutto a 720p e 1080p di risoluzione di rendering.'),
    'By Jorge Jimenez, Jose I. Echevarria, Belen Masia, Fernando Navarro and Diego Gutierrez: the SMAA anti-aliasing. MIT licence.': (
        'Von Jorge Jimenez, Jose I. Echevarria, Belen Masia, Fernando Navarro und Diego Gutierrez: die SMAA-Kantenglättung. MIT-Lizenz.',
        "Par Jorge Jimenez, Jose I. Echevarria, Belen Masia, Fernando Navarro et Diego Gutierrez : l'anticrénelage SMAA. Licence MIT.",
        'De Jorge Jimenez, Jose I. Echevarria, Belen Masia, Fernando Navarro y Diego Gutierrez: el antialiasing SMAA. Licencia MIT.',
        "Di Jorge Jimenez, Jose I. Echevarria, Belen Masia, Fernando Navarro e Diego Gutierrez: l'antialiasing SMAA. Licenza MIT."),
    'Render threads': (
        'Render-Threads',
        'Threads de rendu',
        'Hilos de renderizado',
        'Thread di rendering'),
    "Native renderer only. 2 records the drawing on a second thread: faster in busy scenes. 3 also copies textures on a third thread, for fewer hitches when areas load. 4 also copies the game's changing data on a fourth. Auto picks {n} on this PC. Go back to 1 if the picture flickers or objects go missing.": (
        'Nur nativer Renderer. 2 zeichnet die Befehle in einem zweiten Thread auf: schneller in vollen Szenen. 3 kopiert zusätzlich Texturen in einem dritten Thread, für weniger Ruckler beim Laden von Bereichen. 4 kopiert außerdem die sich ändernden Daten des Spiels in einem vierten. Auto wählt auf diesem PC {n}. Zurück auf 1, wenn das Bild flackert oder Objekte fehlen.',
        "Rendu natif uniquement. 2 enregistre le rendu sur un deuxième thread : plus rapide dans les scènes chargées. 3 copie aussi les textures sur un troisième thread, pour moins d'à-coups au chargement des zones. 4 copie en plus les données changeantes du jeu sur un quatrième. Auto choisit {n} sur ce PC. Revenez à 1 si l'image scintille ou si des objets disparaissent.",
        'Solo renderizador nativo. 2 graba el dibujado en un segundo hilo: más rápido en escenas cargadas. 3 también copia las texturas en un tercer hilo, para menos tirones al cargar zonas. 4 copia además los datos cambiantes del juego en un cuarto. Automático elige {n} en este PC. Vuelve a 1 si la imagen parpadea o faltan objetos.',
        "Solo renderer nativo. 2 registra il disegno su un secondo thread: più veloce nelle scene affollate. 3 copia anche le texture su un terzo thread, per meno scatti quando si caricano le zone. 4 copia inoltre i dati che cambiano del gioco su un quarto. Automatico sceglie {n} su questo PC. Torna a 1 se l'immagine sfarfalla o mancano oggetti."),
    "Native renderer only: records the GPU's work on another CPU thread, for a higher frame rate in busy scenes. Turn it off if the picture shows glitches.": (
        'Nur nativer Renderer: zeichnet die Arbeit der GPU in einem weiteren CPU-Thread auf, für mehr Bilder pro Sekunde in vollen Szenen. Schalte es aus, wenn das Bild Fehler zeigt.',
        "Rendu natif uniquement : enregistre le travail du GPU sur un autre thread CPU, pour plus d'images par seconde dans les scènes chargées. Désactivez-le si l'image présente des défauts.",
        'Solo renderizador nativo: graba el trabajo de la GPU en otro hilo de CPU, para más fotogramas por segundo en escenas cargadas. Desactívalo si la imagen muestra fallos.',
        "Solo renderer nativo: registra il lavoro della GPU su un altro thread della CPU, per più fotogrammi al secondo nelle scene affollate. Disattivalo se l'immagine mostra difetti."),
    "Off keeps the game's own size.": (
        'Aus behält die Größe des Spiels.',
        'Désactivé garde la taille du jeu.',
        'Desactivado mantiene el tamaño del juego.',
        'Disattivato mantiene la dimensione del gioco.'),
    'Off may tear, but can be faster.': (
        'Aus kann zu Tearing führen, kann aber schneller sein.',
        'Désactivé peut provoquer du tearing, mais peut être plus rapide.',
        'Desactivado puede causar tearing, pero puede ser más rápido.',
        'Disattivato può causare tearing, ma può essere più veloce.'),
    'Over the shoulder and when shooting from cover.': (
        'Über die Schulter und beim Schießen aus der Deckung.',
        "Par-dessus l'épaule et en tirant à couvert.",
        'Sobre el hombro y al disparar desde cobertura.',
        'Sopra la spalla e quando si spara dalla copertura.'),
    'Paces frames as the console did: slower.': (
        'Taktet die Bilder wie die Konsole: langsamer.',
        'Cadence les images comme la console : plus lent.',
        'Marca el ritmo de los fotogramas como la consola: más lento.',
        'Scandisce i fotogrammi come la console: più lento.'),
    'RT light, LT heavy, instead of X and Y; the prompts follow.': (
        'RT leicht, LT schwer statt X und Y; die Tastenhinweise passen sich an.',
        'RT léger, LT lourd, au lieu de X et Y ; les indications suivent.',
        'RT ligero, LT fuerte, en lugar de X e Y; los avisos de botones se adaptan.',
        'RT leggero, LT pesante, invece di X e Y; i suggerimenti si adeguano.'),
    'The Bourne Conspiracy is a trademark of its owners. This project is not affiliated with or endorsed by Microsoft, Activision, High Moon Studios or the Ludlum estate.': (
        'The Bourne Conspiracy ist eine Marke ihrer Inhaber. Dieses Projekt steht in keiner Verbindung zu Microsoft, Activision, High Moon Studios oder dem Ludlum-Nachlass und wird von ihnen nicht unterstützt.',
        "The Bourne Conspiracy est une marque de ses propriétaires. Ce projet n'est ni affilié ni approuvé par Microsoft, Activision, High Moon Studios ou la succession Ludlum.",
        'The Bourne Conspiracy es una marca de sus propietarios. Este proyecto no está afiliado ni respaldado por Microsoft, Activision, High Moon Studios ni el patrimonio de Ludlum.',
        'The Bourne Conspiracy è un marchio dei rispettivi proprietari. Questo progetto non è affiliato né approvato da Microsoft, Activision, High Moon Studios o dagli eredi Ludlum.'),
    "The Xbox 360 emulator the SDK's runtime comes from.": (
        'Der Xbox-360-Emulator, aus dem die Laufzeitumgebung des SDK stammt.',
        "L'émulateur Xbox 360 dont provient l'environnement d'exécution du SDK.",
        'El emulador de Xbox 360 del que procede el entorno de ejecución del SDK.',
        "L'emulatore Xbox 360 da cui deriva l'ambiente di esecuzione dell'SDK."),
    'The frame pacing approach. MIT licence.': (
        'Der Ansatz für das Frame-Pacing. MIT-Lizenz.',
        "L'approche de la cadence d'images. Licence MIT.",
        'El enfoque del ritmo de fotogramas. Licencia MIT.',
        "L'approccio alla cadenza dei fotogrammi. Licenza MIT."),
    'The game draws at 720p; this is the resolution the renderer draws it at. Higher is sharper and slower.': (
        'Das Spiel zeichnet in 720p; dies ist die Auflösung, in der der Renderer es zeichnet. Höher ist schärfer und langsamer.',
        "Le jeu dessine en 720p ; c'est la résolution à laquelle le rendu le dessine. Plus haut = plus net et plus lent.",
        'El juego dibuja a 720p; esta es la resolución a la que lo dibuja el renderizador. Más alta es más nítida y más lenta.',
        'Il gioco disegna a 720p; questa è la risoluzione a cui lo disegna il renderer. Più alta è più nitida e più lenta.'),
    "The game's sticky aim, made for a controller; off by default with keyboard and mouse (for a controller used alongside too).": (
        'Die Zielhilfe des Spiels, gemacht für den Controller; mit Tastatur und Maus standardmäßig aus (auch für einen gleichzeitig genutzten Controller).',
        'La visée assistée du jeu, conçue pour la manette ; désactivée par défaut au clavier et à la souris (aussi pour une manette utilisée en parallèle).',
        'La asistencia de puntería del juego, pensada para mando; desactivada por defecto con teclado y ratón (también para un mando usado a la vez).',
        'La mira assistita del gioco, pensata per il controller; disattivata per impostazione predefinita con tastiera e mouse (anche per un controller usato insieme).'),
    'The native Vulkan renderer, the crash reports and the leak scanner. BSD 3-Clause licence.': (
        'Der native Vulkan-Renderer, die Absturzberichte und der Leak-Scanner. BSD-3-Clause-Lizenz.',
        "Le rendu Vulkan natif, les rapports de plantage et l'analyseur de fuites. Licence BSD 3-Clause.",
        'El renderizador Vulkan nativo, los informes de fallos y el escáner de filtraciones. Licencia BSD 3-Clause.',
        'Il renderer Vulkan nativo, i rapporti di crash e lo scanner di fughe. Licenza BSD 3-Clause.'),
    'Screen ratio': (
        'Bildseitenverhältnis',
        "Format d'écran",
        'Relación de pantalla',
        'Rapporto dello schermo'),
    "Your screen's shape. 21:9 (ultrawide) is experimental and needs the native renderer.": (
        'Die Form deines Bildschirms. 21:9 (Ultrawide) ist experimentell und braucht den nativen Renderer.',
        "La forme de votre écran. Le 21:9 (ultralarge) est expérimental et nécessite le rendu natif.",
        'La forma de tu pantalla. 21:9 (ultrapanorámico) es experimental y necesita el renderizador nativo.',
        "La forma del tuo schermo. Il 21:9 (ultrawide) è sperimentale e richiede il renderer nativo."),
    'The size of the picture on your screen.': (
        'Die Größe des Bildes auf deinem Bildschirm.',
        "La taille de l'image sur votre écran.",
        'El tamaño de la imagen en tu pantalla.',
        "La dimensione dell'immagine sul tuo schermo."),
    'By nikolaygorb: the GPU-wait hook, display refresh matching and the XMA audio decoder fixes. MIT licence.': (
        'Von nikolaygorb: der GPU-Warte-Hook, die Anpassung an die Bildwiederholrate und die Korrekturen am XMA-Audiodecoder. MIT-Lizenz.',
        "Par nikolaygorb : le hook d'attente GPU, l'adaptation au taux de rafraîchissement et les correctifs du décodeur audio XMA. Licence MIT.",
        'De nikolaygorb: el hook de espera de la GPU, el ajuste a la frecuencia de la pantalla y las correcciones del decodificador de audio XMA. Licencia MIT.',
        "Di nikolaygorb: l'hook di attesa della GPU, l'adattamento alla frequenza dello schermo e le correzioni al decodificatore audio XMA. Licenza MIT."),
    "30 is the original. Above 60 is experimental: some scripted scenes can stall. For smoother motion, keep 60 and turn on your graphics driver's frame generation (NVIDIA Smooth Motion, AMD Fluid Motion Frames).": (
        '30 ist das Original. Über 60 ist experimentell: Manche geskripteten Szenen können hängen bleiben. Für flüssigere Bewegung bleib bei 60 und schalte die Frame-Generierung deines Grafiktreibers ein (NVIDIA Smooth Motion, AMD Fluid Motion Frames).',
        "30 est l'original. Au-delà de 60, c'est expérimental : certaines scènes scriptées peuvent bloquer. Pour un mouvement plus fluide, restez à 60 et activez la génération d'images de votre pilote graphique (NVIDIA Smooth Motion, AMD Fluid Motion Frames).",
        '30 es el original. Por encima de 60 es experimental: algunas escenas con guion pueden atascarse. Para un movimiento más fluido, mantén 60 y activa la generación de fotogramas de tu controlador gráfico (NVIDIA Smooth Motion, AMD Fluid Motion Frames).',
        "30 è l'originale. Sopra i 60 è sperimentale: alcune scene scriptate possono bloccarsi. Per un movimento più fluido, resta a 60 e attiva la generazione di fotogrammi del driver grafico (NVIDIA Smooth Motion, AMD Fluid Motion Frames)."),
    'Input device': (
        'Eingabegerät',
        "Périphérique d'entrée",
        'Dispositivo de entrada',
        'Dispositivo di input'),
    'Controller works with Xbox and PlayStation controllers, with the buttons shown to match. KBM (keyboard and mouse) turns controllers off.': (
        'Controller funktioniert mit Xbox- und PlayStation-Controllern, die passenden Tasten werden angezeigt. KBM (Tastatur und Maus) schaltet Controller aus.',
        'Manette fonctionne avec les manettes Xbox et PlayStation, avec les boutons affichés en conséquence. KBM (clavier et souris) désactive les manettes.',
        'Mando funciona con mandos de Xbox y PlayStation, mostrando los botones que corresponden. KBM (teclado y ratón) desactiva los mandos.',
        'Controller funziona con i controller Xbox e PlayStation, mostrando i tasti corrispondenti. KBM (tastiera e mouse) disattiva i controller.'),
    "The mouse's movement goes straight into the camera's angles. Disabled: it's turned into a right-stick push.": (
        'Die Mausbewegung geht direkt in die Kamerawinkel. Deaktiviert: Sie wird in einen Druck auf den rechten Stick umgewandelt.',
        'Le mouvement de la souris va directement dans les angles de la caméra. Désactivé : il est converti en poussée du stick droit.',
        'El movimiento del ratón va directamente a los ángulos de la cámara. Desactivado: se convierte en un empuje del stick derecho.',
        'Il movimento del mouse va direttamente negli angoli della telecamera. Disattivato: viene convertito in una spinta dello stick destro.'),
    "The game's sticky aim, made for a controller; off by default with keyboard and mouse.": (
        'Die Zielhilfe des Spiels, gemacht für den Controller; mit Tastatur und Maus standardmäßig aus.',
        'La visée assistée du jeu, conçue pour la manette ; désactivée par défaut au clavier et à la souris.',
        'La asistencia de puntería del juego, pensada para mando; desactivada por defecto con teclado y ratón.',
        'La mira assistita del gioco, pensata per il controller; disattivata per impostazione predefinita con tastiera e mouse.'),
    'Mouse camera smoothing (%)': (
        'Kameraglättung der Maus (%)',
        'Lissage de la caméra à la souris (%)',
        'Suavizado de cámara con ratón (%)',
        'Smussamento della telecamera col mouse (%)'),
    "Smoothing: how much of the game's camera easing stays with mouse look (lower is more responsive). Aiming sensitivity applies over the shoulder and when shooting from cover.": (
        'Glättung: wie viel der Kameraverzögerung des Spiels bei Maussteuerung bleibt (weniger reagiert direkter). Die Zielempfindlichkeit gilt beim Zielen über die Schulter und beim Schießen aus der Deckung.',
        "Lissage : la part de l'amortissement de caméra du jeu conservée avec la souris (moins = plus réactif). La sensibilité de visée s'applique en visée par-dessus l'épaule et en tirant depuis un abri.",
        'Suavizado: cuánto del suavizado de cámara del juego se mantiene con el ratón (menos es más directo). La sensibilidad al apuntar se aplica al apuntar sobre el hombro y al disparar desde cobertura.',
        "Smussamento: quanta parte dell'ammorbidimento della telecamera del gioco resta con il mouse (meno è più reattivo). La sensibilità di mira vale mirando sopra la spalla e sparando dalla copertura."),
    'Open saves folder': (
        'Spielstand-Ordner öffnen',
        'Ouvrir le dossier des sauvegardes',
        'Abrir carpeta de partidas',
        'Apri la cartella dei salvataggi'),
    'Back up saves': (
        'Spielstände sichern',
        'Sauvegarder les parties',
        'Copia de seguridad de partidas',
        'Esegui backup dei salvataggi'),
    'Refresh': (
        'Aktualisieren',
        'Actualiser',
        'Actualizar',
        'Aggiorna'),
    'Save': (
        'Speichern',
        'Enregistrer',
        'Guardar',
        'Salva'),
    'Last saved': (
        'Zuletzt gespeichert',
        'Dernier enregistrement',
        'Guardada por última vez',
        'Ultimo salvataggio'),
    'Size': (
        'Größe',
        'Taille',
        'Tamaño',
        'Dimensione'),
    'Folder': (
        'Ordner',
        'Dossier',
        'Carpeta',
        'Cartella'),
    '{n} KB': (
        '{n} KB',
        '{n} Ko',
        '{n} KB',
        '{n} KB'),
    '{n} saved game. ': (
        '{n} Spielstand. ',
        '{n} sauvegarde. ',
        '{n} partida guardada. ',
        '{n} salvataggio. '),
    '{n} saved games. ': (
        '{n} Spielstände. ',
        '{n} sauvegardes. ',
        '{n} partidas guardadas. ',
        '{n} salvataggi. '),
    'No saved games yet. ': (
        'Noch keine Spielstände. ',
        "Aucune sauvegarde pour l'instant. ",
        'Aún no hay partidas guardadas. ',
        'Ancora nessun salvataggio. '),
    'Saves folder: {folder}': (
        'Spielstand-Ordner: {folder}',
        'Dossier des sauvegardes : {folder}',
        'Carpeta de partidas: {folder}',
        'Cartella dei salvataggi: {folder}'),
    'Double-click a save to open its folder.': (
        'Doppelklicke auf einen Spielstand, um seinen Ordner zu öffnen.',
        'Double-cliquez sur une sauvegarde pour ouvrir son dossier.',
        'Haz doble clic en una partida para abrir su carpeta.',
        'Fai doppio clic su un salvataggio per aprirne la cartella.'),
    '{got} of {total} unlocked    {score} of {max} G': (
        '{got} von {total} freigeschaltet    {score} von {max} G',
        '{got} sur {total} débloqués    {score} sur {max} G',
        '{got} de {total} desbloqueados    {score} de {max} G',
        '{got} di {total} sbloccati    {score} di {max} G'),
    'Unlocked {date}': (
        'Freigeschaltet am {date}',
        'Débloqué le {date}',
        'Desbloqueado el {date}',
        'Sbloccato il {date}'),
    'Locked': (
        'Gesperrt',
        'Verrouillé',
        'Bloqueado',
        'Bloccato'),
    'Start the game once (to the title screen) and its achievements appear here.': (
        'Starte das Spiel einmal (bis zum Titelbildschirm), dann erscheinen hier seine Erfolge.',
        "Lancez le jeu une fois (jusqu'à l'écran titre) et ses succès apparaîtront ici.",
        'Inicia el juego una vez (hasta la pantalla de título) y sus logros aparecerán aquí.',
        'Avvia il gioco una volta (fino alla schermata del titolo) e i suoi obiettivi appariranno qui.'),
    'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec': (
        'Jan. Feb. März Apr. Mai Juni Juli Aug. Sep. Okt. Nov. Dez.',
        'janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.',
        'ene. feb. mar. abr. may. jun. jul. ago. sept. oct. nov. dic.',
        'gen feb mar apr mag giu lug ago set ott nov dic'),
    '{n} G': (
        '{n} G',
        '{n} G',
        '{n} G',
        '{n} G'),
    "Couldn't read the achievements: {error}": (
        'Die Erfolge konnten nicht gelesen werden: {error}',
        'Impossible de lire les succès : {error}',
        'No se pudieron leer los logros: {error}',
        'Impossibile leggere gli obiettivi: {error}'),
    'Play': (
        'Spielen',
        'Jouer',
        'Jugar',
        'Gioca'),
    'Quit': (
        'Beenden',
        'Quitter',
        'Salir',
        'Esci'),
    'Defaults': (
        'Standard',
        'Par défaut',
        'Predeterminado',
        'Predefiniti'),
    'Close launcher when the game starts': (
        'Launcher beim Spielstart schließen',
        'Fermer le lanceur au lancement du jeu',
        'Cerrar el lanzador al iniciar el juego',
        "Chiudi il launcher all'avvio del gioco"),
    'Experimental options may cause glitches. Set them back to default to restore the original game.': (
        'Experimentelle Optionen können Fehler verursachen. Setze sie auf Standard zurück, um das Originalspiel wiederherzustellen.',
        "Les options expérimentales peuvent causer des problèmes. Remettez-les par défaut pour retrouver le jeu d'origine.",
        'Las opciones experimentales pueden causar fallos. Devuélvelas a sus valores predeterminados para recuperar el juego original.',
        'Le opzioni sperimentali possono causare problemi. Riportale ai valori predefiniti per ripristinare il gioco originale.'),
    'Settings saved.': (
        'Einstellungen gespeichert.',
        'Paramètres enregistrés.',
        'Ajustes guardados.',
        'Impostazioni salvate.'),
    'Started with {summary}.': (
        'Gestartet mit {summary}.',
        'Lancé avec {summary}.',
        'Iniciado con {summary}.',
        'Avviato con {summary}.'),
    'original game config': (
        'Original-Spielkonfiguration',
        "configuration d'origine du jeu",
        'configuración original del juego',
        'configurazione originale del gioco'),
    '{n} config change(s)': (
        '{n} Konfigurationsänderung(en)',
        '{n} modification(s) de configuration',
        '{n} cambio(s) de configuración',
        '{n} modifica/e alla configurazione'),
    'Checking for updates...': (
        'Suche nach Updates...',
        'Recherche de mises à jour...',
        'Buscando actualizaciones...',
        'Ricerca aggiornamenti...'),
    "Couldn't reach GitHub to check for updates.": (
        'GitHub war nicht erreichbar, um nach Updates zu suchen.',
        'Impossible de joindre GitHub pour rechercher des mises à jour.',
        'No se pudo conectar con GitHub para buscar actualizaciones.',
        'Impossibile raggiungere GitHub per cercare aggiornamenti.'),
    'Version {version} is out: "Download and update" above.': (
        'Version {version} ist erschienen: oben "Herunterladen und aktualisieren".',
        'La version {version} est disponible : « Télécharger et mettre à jour » ci-dessus.',
        'Ya está la versión {version}: "Descargar y actualizar" arriba.',
        'È uscita la versione {version}: "Scarica e aggiorna" qui sopra.'),
    'You have the latest version ({version}).': (
        'Du hast die neueste Version ({version}).',
        'Vous avez la dernière version ({version}).',
        'Tienes la versión más reciente ({version}).',
        "Hai l'ultima versione ({version})."),
    'Downloading {version}...': (
        'Lade {version} herunter...',
        'Téléchargement de la {version}...',
        'Descargando {version}...',
        'Download di {version}...'),
    'Download failed ({error}). Use "What\'s new" to download it yourself.': (
        'Download fehlgeschlagen ({error}). Lade es über "Was ist neu" selbst herunter.',
        'Échec du téléchargement ({error}). Utilisez « Nouveautés » pour le télécharger vous-même.',
        'La descarga falló ({error}). Usa "Novedades" para descargarlo tú mismo.',
        'Download non riuscito ({error}). Usa "Novità" per scaricarlo tu.'),
    'Downloaded {version} to {folder}.': (
        '{version} nach {folder} heruntergeladen.',
        '{version} téléchargée dans {folder}.',
        '{version} descargada en {folder}.',
        '{version} scaricata in {folder}.'),
    'On foot': (
        'Zu Fuß',
        'À pied',
        'A pie',
        'A piedi'),
    'Move': (
        'Bewegen',
        'Se déplacer',
        'Moverse',
        'Muoversi'),
    'Look around': (
        'Umsehen',
        'Regarder autour',
        'Mirar alrededor',
        'Guardarsi intorno'),
    'Left mouse': (
        'Linke Maustaste',
        'Clic gauche',
        'Botón izquierdo',
        'Tasto sinistro'),
    'Fire': (
        'Schießen',
        'Tirer',
        'Disparar',
        'Spara'),
    'Right mouse': (
        'Rechte Maustaste',
        'Clic droit',
        'Botón derecho',
        'Tasto destro'),
    'Aim; in cover with a gun, pop out': (
        'Zielen; in Deckung mit Waffe: hervorkommen',
        'Viser ; à couvert avec une arme, sortir',
        'Apuntar; a cubierto con un arma, asomarse',
        "Mira; in copertura con un'arma, sporgiti"),
    'Shift': (
        'Umschalt',
        'Maj',
        'Mayús',
        'Maiusc'),
    'Sprint': (
        'Sprinten',
        'Sprinter',
        'Esprintar',
        'Scatto'),
    'Ctrl': (
        'Strg',
        'Ctrl',
        'Ctrl',
        'Ctrl'),
    'Crouch': (
        'Ducken',
        "S'accroupir",
        'Agacharse',
        'Accovacciarsi'),
    'Space or Enter': (
        'Leertaste oder Eingabe',
        'Espace ou Entrée',
        'Espacio o Intro',
        'Spazio o Invio'),
    'Action: doors, climb, vault, cover; block': (
        'Aktion: Türen, klettern, springen, Deckung; blocken',
        'Action : portes, escalader, sauter, se mettre à couvert ; bloquer',
        'Acción: puertas, trepar, saltar, cobertura; bloquear',
        'Azione: porte, arrampicarsi, scavalcare, copertura; parata'),
    'F or Backspace': (
        'F oder Rücktaste',
        'F ou Retour arrière',
        'F o Retroceso',
        'F o Backspace'),
    'Takedown; skip cutscenes': (
        'Takedown; Zwischensequenzen überspringen',
        'Neutralisation ; passer les cinématiques',
        'Derribo; saltar escenas',
        'Atterramento; salta i filmati'),
    'E or R': (
        'E oder R',
        'E ou R',
        'E o R',
        'E o R'),
    'Reload': (
        'Nachladen',
        'Recharger',
        'Recargar',
        'Ricarica'),
    'Bourne Instinct': (
        'Bourne-Instinkt',
        'Instinct de Bourne',
        'Instinto Bourne',
        'Istinto di Bourne'),
    'Draw / holster the gun': (
        'Waffe ziehen / wegstecken',
        "Dégainer / ranger l'arme",
        'Sacar / guardar el arma',
        "Estrai / riponi l'arma"),
    'Middle mouse': (
        'Mittlere Maustaste',
        'Clic du milieu',
        'Botón central',
        'Tasto centrale'),
    'Recentre the camera; switch shoulder when aiming': (
        'Kamera zentrieren; beim Zielen Schulter wechseln',
        "Recentrer la caméra ; changer d'épaule en visant",
        'Recentrar la cámara; cambiar de hombro al apuntar',
        'Ricentra la telecamera; cambia spalla mirando'),
    'D-pad up / down / left / right': (
        'Steuerkreuz hoch / runter / links / rechts',
        'Croix directionnelle haut / bas / gauche / droite',
        'Cruceta arriba / abajo / izquierda / derecha',
        'Croce direzionale su / giù / sinistra / destra'),
    'Esc': (
        'Esc',
        'Échap',
        'Esc',
        'Esc'),
    'Pause': (
        'Pause',
        'Pause',
        'Pausa',
        'Pausa'),
    'Tab': (
        'Tab',
        'Tab',
        'Tab',
        'Tab'),
    'Back': (
        'Zurück',
        'Retour',
        'Atrás',
        'Indietro'),
    'Fights': (
        'Kämpfe',
        'Combats',
        'Peleas',
        'Combattimenti'),
    'Light attack': (
        'Leichter Angriff',
        'Attaque légère',
        'Ataque ligero',
        'Attacco leggero'),
    'Heavy attack': (
        'Schwerer Angriff',
        'Attaque lourde',
        'Ataque fuerte',
        'Attacco pesante'),
    'Space': (
        'Leertaste',
        'Espace',
        'Espacio',
        'Spazio'),
    'Block': (
        'Blocken',
        'Bloquer',
        'Bloquear',
        'Parata'),
    'Takedown, once a tier of the adrenaline meter is full': (
        'Takedown, sobald eine Stufe der Adrenalinanzeige voll ist',
        "Neutralisation, dès qu'un niveau de la jauge d'adrénaline est plein",
        'Derribo, cuando un nivel del medidor de adrenalina está lleno',
        "Atterramento, quando un livello dell'indicatore di adrenalina è pieno"),
    "Quick-time events: the button's place on the diamond": (
        'Quick-Time-Events: Position der Taste auf der Raute',
        'Actions contextuelles : position du bouton sur le losange',
        'Eventos rápidos: posición del botón en el rombo',
        'Quick time event: posizione del tasto sul rombo'),
    'Top (Y)': (
        'Oben (Y)',
        'Haut (Y)',
        'Arriba (Y)',
        'Sopra (Y)'),
    'Left (X)': (
        'Links (X)',
        'Gauche (X)',
        'Izquierda (X)',
        'Sinistra (X)'),
    'Bottom (A)': (
        'Unten (A)',
        'Bas (A)',
        'Abajo (A)',
        'Sotto (A)'),
    'Right (B)': (
        'Rechts (B)',
        'Droite (B)',
        'Derecha (B)',
        'Destra (B)'),
    'Menus': (
        'Menüs',
        'Menus',
        'Menús',
        'Menu'),
    'Enter or Space': (
        'Eingabe oder Leertaste',
        'Entrée ou Espace',
        'Intro o Espacio',
        'Invio o Spazio'),
    'Accept; start on the title screen': (
        'Bestätigen; auf dem Titelbildschirm starten',
        "Valider ; démarrer sur l'écran titre",
        'Aceptar; empezar en la pantalla de título',
        'Conferma; avvia nella schermata del titolo'),
    'Backspace or F': (
        'Rücktaste oder F',
        'Retour arrière ou F',
        'Retroceso o F',
        'Backspace o F'),
    'W / S or arrow keys': (
        'W / S oder Pfeiltasten',
        'W / S ou flèches',
        'W / S o flechas',
        'W / S o frecce'),
    'Move up and down': (
        'Hoch und runter bewegen',
        'Monter et descendre',
        'Mover arriba y abajo',
        'Muovi su e giù'),
    'The layout is fixed: the prompts and the key images in the game are drawn for it.': (
        'Die Belegung ist fest: Die Hinweise und Tastenbilder im Spiel sind dafür gezeichnet.',
        'La disposition est fixe : les indications et les images de touches du jeu sont dessinées pour elle.',
        'La distribución es fija: los avisos y las imágenes de teclas del juego están hechos para ella.',
        'La disposizione è fissa: i suggerimenti e le immagini dei tasti nel gioco sono disegnati per essa.'),
    'Close': (
        'Schließen',
        'Fermer',
        'Cerrar',
        'Chiudi'),
    'Full page with notes': (
        'Ganze Seite mit Hinweisen',
        'Page complète avec notes',
        'Página completa con notas',
        'Pagina completa con note'),
    'Update': (
        'Update',
        'Mise à jour',
        'Actualización',
        'Aggiornamento'),
    'Crash report': (
        'Absturzbericht',
        'Rapport de plantage',
        'Informe de error',
        'Rapporto di arresto anomalo'),
    'Locate': (
        'Suchen',
        'Localiser',
        'Localizar',
        'Individua'),
    'Install running': (
        'Installation läuft',
        'Installation en cours',
        'Instalación en curso',
        'Installazione in corso'),
    '{version} is downloaded.\n\nStart it now? This launcher closes, and the new one asks you to reinstall the game (pick your disc image) so the game is rebuilt with the update.': (
        '{version} ist heruntergeladen.\n\nJetzt starten? Dieser Launcher wird geschlossen, und der neue bittet dich, das Spiel neu zu installieren (wähle dein Disc-Abbild), damit es mit dem Update neu erstellt wird.',
        'La {version} est téléchargée.\n\nLa lancer maintenant ? Ce lanceur se ferme, et le nouveau vous demande de réinstaller le jeu (choisissez votre image disque) pour le recompiler avec la mise à jour.',
        'La {version} está descargada.\n\n¿Iniciarla ahora? Este lanzador se cierra y el nuevo te pedirá reinstalar el juego (elige tu imagen de disco) para recompilarlo con la actualización.',
        "La {version} è stata scaricata.\n\nAvviarla ora? Questo launcher si chiude e il nuovo ti chiederà di reinstallare il gioco (scegli la tua immagine disco) per ricompilarlo con l'aggiornamento."),
    "Couldn't start {file}: {error}": (
        '{file} konnte nicht gestartet werden: {error}',
        'Impossible de lancer {file} : {error}',
        'No se pudo iniciar {file}: {error}',
        'Impossibile avviare {file}: {error}'),
    "Couldn't open {folder}: {error}": (
        '{folder} konnte nicht geöffnet werden: {error}',
        "Impossible d'ouvrir {folder} : {error}",
        'No se pudo abrir {folder}: {error}',
        'Impossibile aprire {folder}: {error}'),
    "Couldn't back up the saves: {error}": (
        'Die Spielstände konnten nicht gesichert werden: {error}',
        'Impossible de sauvegarder les parties : {error}',
        'No se pudo hacer la copia de seguridad de las partidas: {error}',
        'Impossibile eseguire il backup dei salvataggi: {error}'),
    'Saved {file} to {folder}.\n\nTo restore it, close the game and unzip it into {saves folder}, replacing the files there.': (
        '{file} wurde in {folder} gespeichert.\n\nZum Wiederherstellen schließe das Spiel und entpacke die Datei nach {saves folder}, wobei die vorhandenen Dateien ersetzt werden.',
        '{file} enregistré dans {folder}.\n\nPour le restaurer, fermez le jeu et décompressez-le dans {saves folder} en remplaçant les fichiers existants.',
        '{file} guardado en {folder}.\n\nPara restaurarlo, cierra el juego y descomprímelo en {saves folder}, reemplazando los archivos que haya.',
        '{file} salvato in {folder}.\n\nPer ripristinarlo, chiudi il gioco ed estrailo in {saves folder}, sostituendo i file presenti.'),
    "Couldn't open the folder: {error}": (
        'Der Ordner konnte nicht geöffnet werden: {error}',
        "Impossible d'ouvrir le dossier : {error}",
        'No se pudo abrir la carpeta: {error}',
        'Impossibile aprire la cartella: {error}'),
    "Couldn't save the report: {error}": (
        'Der Bericht konnte nicht gespeichert werden: {error}',
        "Impossible d'enregistrer le rapport : {error}",
        'No se pudo guardar el informe: {error}',
        'Impossibile salvare il rapporto: {error}'),
    'Saved {file} to {folder}.\n\nAttach it when you report a problem. It contains the game log, your launcher settings and any crash dump (no game files).': (
        '{file} wurde in {folder} gespeichert.\n\nHänge die Datei an, wenn du ein Problem meldest. Sie enthält das Spiel-Log, deine Launcher-Einstellungen und ggf. einen Absturz-Dump (keine Spieldateien).',
        '{file} enregistré dans {folder}.\n\nJoignez-le quand vous signalez un problème. Il contient le journal du jeu, vos paramètres du lanceur et un éventuel vidage de plantage (aucun fichier du jeu).',
        '{file} guardado en {folder}.\n\nAdjúntalo cuando informes de un problema. Contiene el registro del juego, tus ajustes del lanzador y cualquier volcado de error (ningún archivo del juego).',
        '{file} salvato in {folder}.\n\nAllegalo quando segnali un problema. Contiene il log del gioco, le impostazioni del launcher ed eventuali dump di arresto anomalo (nessun file del gioco).'),
    'Save your changed settings before quitting?': (
        'Geänderte Einstellungen vor dem Beenden speichern?',
        'Enregistrer les paramètres modifiés avant de quitter ?',
        '¿Guardar los ajustes cambiados antes de salir?',
        'Salvare le impostazioni modificate prima di uscire?'),
    "The game hasn't been rebuilt for {version} yet, so this version's changes aren't in it, and its new settings may not work.\n\nPlay anyway? (Reinstall now to rebuild it.)": (
        'Das Spiel wurde noch nicht für {version} neu erstellt, daher fehlen die Änderungen dieser Version und neue Einstellungen funktionieren eventuell nicht.\n\nTrotzdem spielen? (Installiere jetzt neu, um es neu zu erstellen.)',
        "Le jeu n'a pas encore été recompilé pour la {version} : les changements de cette version n'y sont pas, et ses nouveaux paramètres risquent de ne pas fonctionner.\n\nJouer quand même ? (Réinstallez maintenant pour le recompiler.)",
        'El juego aún no se ha recompilado para la {version}, así que los cambios de esta versión no están y sus nuevos ajustes pueden no funcionar.\n\n¿Jugar de todos modos? (Reinstala ahora para recompilarlo.)',
        'Il gioco non è ancora stato ricompilato per la {version}, quindi le modifiche di questa versione mancano e le nuove impostazioni potrebbero non funzionare.\n\nGiocare comunque? (Reinstalla ora per ricompilarlo.)'),
    "Couldn't write the game's settings file, tbc.toml ({error}). Is the game already running?": (
        'Die Einstellungsdatei des Spiels, tbc.toml, konnte nicht geschrieben werden ({error}). Läuft das Spiel bereits?',
        "Impossible d'écrire le fichier de réglages du jeu, tbc.toml ({error}). Le jeu est-il déjà lancé ?",
        'No se pudo escribir el archivo de ajustes del juego, tbc.toml ({error}). ¿Ya está abierto el juego?',
        'Impossibile scrivere il file delle impostazioni del gioco, tbc.toml ({error}). Il gioco è già in esecuzione?'),
    "from tbc.toml: {names}": (
        'aus tbc.toml: {names}',
        'depuis tbc.toml : {names}',
        'de tbc.toml: {names}',
        'da tbc.toml: {names}'),
    "{count} at the game's defaults (left out of tbc.toml)": (
        '{count} auf den Standardwerten des Spiels (nicht in tbc.toml)',
        "{count} aux valeurs par défaut du jeu (absents de tbc.toml)",
        '{count} con los valores predeterminados del juego (no están en tbc.toml)',
        '{count} ai valori predefiniti del gioco (assenti da tbc.toml)'),
    'This location is inside another install or build folder:\n{outer}\n\nThe game would be built in a folder deep inside it, easy to mix up with the one already there. Install into a new, empty folder instead, for example {folder}.\n\nInstall here anyway?': (
        'Dieser Ort liegt in einem anderen Installations- oder Build-Ordner:\n{outer}\n\nDas Spiel würde in einem Ordner tief darin erstellt und leicht mit dem schon vorhandenen verwechselt. Installiere stattdessen in einen neuen, leeren Ordner, zum Beispiel {folder}.\n\nTrotzdem hier installieren?',
        "Cet emplacement se trouve dans un autre dossier d'installation ou de compilation :\n{outer}\n\nLe jeu serait compilé dans un dossier très profond à l'intérieur, facile à confondre avec celui déjà présent. Installez plutôt dans un nouveau dossier vide, par exemple {folder}.\n\nInstaller ici quand même ?",
        'Esta ubicación está dentro de otra carpeta de instalación o de compilación:\n{outer}\n\nEl juego se compilaría en una carpeta muy dentro de ella, fácil de confundir con la que ya hay. Instala en una carpeta nueva y vacía, por ejemplo {folder}.\n\n¿Instalar aquí de todos modos?',
        "Questa posizione è dentro un'altra cartella di installazione o di compilazione:\n{outer}\n\nIl gioco verrebbe compilato in una cartella molto annidata al suo interno, facile da confondere con quella già presente. Installa invece in una cartella nuova e vuota, ad esempio {folder}.\n\nInstallare qui comunque?"),
    "This location's path is long ({length} characters). The build makes folders deep inside it, and paths that long can make it fail. A shorter location is safer, for example {folder}.\n\nInstall here anyway?": (
        'Der Pfad dieses Orts ist lang ({length} Zeichen). Der Build legt tief darin Ordner an, und so lange Pfade können ihn scheitern lassen. Ein kürzerer Ort ist sicherer, zum Beispiel {folder}.\n\nTrotzdem hier installieren?',
        "Le chemin de cet emplacement est long ({length} caractères). La compilation crée des dossiers très profonds à l'intérieur, et des chemins aussi longs peuvent la faire échouer. Un emplacement plus court est plus sûr, par exemple {folder}.\n\nInstaller ici quand même ?",
        'La ruta de esta ubicación es larga ({length} caracteres). La compilación crea carpetas muy dentro de ella, y rutas tan largas pueden hacer que falle. Una ubicación más corta es más segura, por ejemplo {folder}.\n\n¿Instalar aquí de todos modos?',
        'Il percorso di questa posizione è lungo ({length} caratteri). La compilazione crea cartelle molto annidate al suo interno e percorsi così lunghi possono farla fallire. Una posizione più corta è più sicura, ad esempio {folder}.\n\nInstallare qui comunque?'),
    "tbc.exe isn't the game this install built: it's {found}, the install is {expected}. It may have been copied from another install. Reinstall to rebuild it.": (
        'tbc.exe ist nicht das Spiel, das diese Installation erstellt hat: Es ist {found}, die Installation ist {expected}. Es wurde vielleicht aus einer anderen Installation kopiert. Installiere neu, um es neu zu erstellen.',
        "tbc.exe n'est pas le jeu compilé par cette installation : c'est {found}, l'installation est {expected}. Il a peut-être été copié depuis une autre installation. Réinstallez pour le recompiler.",
        'tbc.exe no es el juego que compiló esta instalación: es {found} y la instalación es {expected}. Puede que se haya copiado de otra instalación. Reinstala para volver a compilarlo.',
        "tbc.exe non è il gioco compilato da questa installazione: è {found}, l'installazione è {expected}. Potrebbe essere stato copiato da un'altra installazione. Reinstalla per ricompilarlo."),
    'an older build': (
        'ein älterer Build',
        'une version plus ancienne',
        'una versión anterior',
        'una versione precedente'),
    'The intro videos {names} are missing from the game files. Without them the game can get stuck on the loading screen when you continue a save. Copy them back from your disc (BourneGame\\Movies), or reinstall from a disc image.': (
        'Die Intro-Videos {names} fehlen in den Spieldateien. Ohne sie kann das Spiel beim Fortsetzen eines Spielstands im Ladebildschirm hängen bleiben. Kopiere sie von deiner Disc zurück (BourneGame\\Movies) oder installiere von einem Disc-Abbild neu.',
        "Les vidéos d'introduction {names} manquent dans les fichiers du jeu. Sans elles, le jeu peut rester bloqué sur l'écran de chargement quand vous continuez une sauvegarde. Recopiez-les depuis votre disque (BourneGame\\Movies), ou réinstallez depuis une image disque.",
        'Faltan los vídeos de introducción {names} en los archivos del juego. Sin ellos, el juego puede quedarse en la pantalla de carga al continuar una partida. Vuelve a copiarlos desde tu disco (BourneGame\\Movies) o reinstala desde una imagen de disco.',
        "Mancano i video introduttivi {names} nei file del gioco. Senza di essi il gioco può bloccarsi sulla schermata di caricamento quando continui un salvataggio. Ricopiali dal disco (BourneGame\\Movies) o reinstalla da un'immagine disco."),
    'Game settings file (tbc.toml)': (
        'Einstellungsdatei des Spiels (tbc.toml)',
        'Fichier de réglages du jeu (tbc.toml)',
        'Archivo de ajustes del juego (tbc.toml)',
        'File delle impostazioni del gioco (tbc.toml)'),
    "A setting changed in tbc.toml or in the game's debug menu is kept until you change it here; the setting shows a note while it is. This puts all of the launcher's settings back into it at the next Play.": (
        'Eine in tbc.toml oder im Debug-Menü des Spiels geänderte Einstellung bleibt erhalten, bis du sie hier änderst; solange zeigt die Einstellung einen Hinweis. Dies schreibt beim nächsten Spielen wieder alle Einstellungen des Launchers hinein.',
        "Un réglage modifié dans tbc.toml ou dans le menu de débogage du jeu est conservé jusqu'à ce que vous le changiez ici ; le réglage affiche alors une note. Ceci y remet tous les réglages du lanceur au prochain lancement.",
        'Un ajuste cambiado en tbc.toml o en el menú de depuración del juego se mantiene hasta que lo cambies aquí; mientras tanto, el ajuste muestra una nota. Esto vuelve a poner todos los ajustes del lanzador en él la próxima vez que juegues.',
        "Un'impostazione modificata in tbc.toml o nel menu di debug del gioco resta finché non la cambi qui; nel frattempo l'impostazione mostra una nota. Questo vi rimette tutte le impostazioni del launcher alla prossima partita."),
    "Use the launcher's settings": (
        'Einstellungen des Launchers verwenden',
        'Utiliser les réglages du lanceur',
        'Usar los ajustes del lanzador',
        'Usa le impostazioni del launcher'),
    "Set in tbc.toml, which the game uses: {values}. Click this setting to use the launcher's value again.": (
        'In tbc.toml gesetzt, das Spiel verwendet: {values}. Klicke auf diese Einstellung, um wieder den Wert des Launchers zu verwenden.',
        'Défini dans tbc.toml, que le jeu utilise : {values}. Cliquez sur ce réglage pour utiliser à nouveau la valeur du lanceur.',
        'Definido en tbc.toml, que es lo que usa el juego: {values}. Haz clic en este ajuste para volver a usar el valor del lanzador.',
        'Impostato in tbc.toml, che il gioco usa: {values}. Fai clic su questa impostazione per usare di nuovo il valore del launcher.'),
    "At the next Play, all of the launcher's settings go into tbc.toml, replacing settings changed there or in the game's debug menu.": (
        'Beim nächsten Spielen kommen alle Einstellungen des Launchers in tbc.toml und ersetzen dort oder im Debug-Menü des Spiels geänderte Einstellungen.',
        'Au prochain lancement, tous les réglages du lanceur iront dans tbc.toml, remplaçant ceux modifiés là ou dans le menu de débogage du jeu.',
        'La próxima vez que juegues, todos los ajustes del lanzador irán a tbc.toml y sustituirán los cambiados allí o en el menú de depuración del juego.',
        'Alla prossima partita tutte le impostazioni del launcher andranno in tbc.toml, sostituendo quelle modificate lì o nel menu di debug del gioco.'),
    "tbc.exe isn't the game this install built, so settings and fixes may not match.\n\nPlay anyway? (Reinstall now to rebuild it.)": (
        'tbc.exe ist nicht das Spiel, das diese Installation erstellt hat, daher passen Einstellungen und Korrekturen eventuell nicht.\n\nTrotzdem spielen? (Jetzt neu installieren, um es neu zu erstellen.)',
        "tbc.exe n'est pas le jeu compilé par cette installation, les réglages et correctifs peuvent donc ne pas correspondre.\n\nJouer quand même ? (Réinstallez maintenant pour le recompiler.)",
        'tbc.exe no es el juego que compiló esta instalación, así que los ajustes y correcciones pueden no coincidir.\n\n¿Jugar de todos modos? (Reinstala ahora para volver a compilarlo.)',
        'tbc.exe non è il gioco compilato da questa installazione, quindi impostazioni e correzioni potrebbero non corrispondere.\n\nGiocare comunque? (Reinstalla ora per ricompilarlo.)'),
    'The intro videos {names} are missing from the game files. Without them the game can get stuck on the loading screen when you continue a save.\n\nPlay anyway?': (
        'Die Intro-Videos {names} fehlen in den Spieldateien. Ohne sie kann das Spiel beim Fortsetzen eines Spielstands im Ladebildschirm hängen bleiben.\n\nTrotzdem spielen?',
        "Les vidéos d'introduction {names} manquent dans les fichiers du jeu. Sans elles, le jeu peut rester bloqué sur l'écran de chargement quand vous continuez une sauvegarde.\n\nJouer quand même ?",
        'Faltan los vídeos de introducción {names} en los archivos del juego. Sin ellos, el juego puede quedarse en la pantalla de carga al continuar una partida.\n\n¿Jugar de todos modos?',
        'Mancano i video introduttivi {names} nei file del gioco. Senza di essi il gioco può bloccarsi sulla schermata di caricamento quando continui un salvataggio.\n\nGiocare comunque?'),
    "Couldn't update the game's config files. Is the game already running?": (
        'Die Konfigurationsdateien des Spiels konnten nicht aktualisiert werden. Läuft das Spiel bereits?',
        'Impossible de mettre à jour les fichiers de configuration du jeu. Le jeu est-il déjà lancé ?',
        'No se pudieron actualizar los archivos de configuración del juego. ¿Ya está abierto el juego?',
        'Impossibile aggiornare i file di configurazione del gioco. Il gioco è già in esecuzione?'),
    "Couldn't apply the config settings ({error}).\n\nStart the game with its original config instead?": (
        'Die Konfigurationseinstellungen konnten nicht angewendet werden ({error}).\n\nDas Spiel stattdessen mit seiner Originalkonfiguration starten?',
        "Impossible d'appliquer les paramètres de configuration ({error}).\n\nLancer le jeu avec sa configuration d'origine à la place ?",
        'No se pudieron aplicar los ajustes de configuración ({error}).\n\n¿Iniciar el juego con su configuración original?',
        'Impossibile applicare le impostazioni di configurazione ({error}).\n\nAvviare il gioco con la configurazione originale?'),
    "Couldn't change the intro movies ({error}). Starting anyway.": (
        'Die Intro-Videos konnten nicht geändert werden ({error}). Starte trotzdem.',
        "Impossible de modifier les vidéos d'introduction ({error}). Lancement quand même.",
        'No se pudieron cambiar los vídeos de introducción ({error}). Se inicia de todos modos.',
        'Impossibile modificare i video introduttivi ({error}). Avvio comunque.'),
    "The native renderer isn't installed (this build's SDK wasn't made with it). Starting with Xenos instead.": (
        'Der native Renderer ist nicht installiert (das SDK dieses Builds enthält ihn nicht). Starte stattdessen mit Xenos.',
        "Le moteur de rendu natif n'est pas installé (le SDK de cette version ne l'inclut pas). Lancement avec Xenos à la place.",
        'El renderizador nativo no está instalado (el SDK de esta compilación no lo incluye). Se inicia con Xenos.',
        "Il renderer nativo non è installato (l'SDK di questa build non lo include). Avvio con Xenos."),
    "Couldn't start the game: {error}": (
        'Das Spiel konnte nicht gestartet werden: {error}',
        'Impossible de lancer le jeu : {error}',
        'No se pudo iniciar el juego: {error}',
        'Impossibile avviare il gioco: {error}'),
    "That folder doesn't contain default.xex.": (
        'Dieser Ordner enthält keine default.xex.',
        'Ce dossier ne contient pas default.xex.',
        'Esa carpeta no contiene default.xex.',
        'Quella cartella non contiene default.xex.'),
    'An install is still running. Quit anyway?\nRunning the launcher again will pick up where it left off.': (
        'Eine Installation läuft noch. Trotzdem beenden?\nWenn du den Launcher erneut startest, macht er dort weiter, wo er aufgehört hat.',
        "Une installation est encore en cours. Quitter quand même ?\nRelancer le lanceur reprendra là où il s'est arrêté.",
        'Todavía hay una instalación en curso. ¿Salir de todos modos?\nAl volver a abrir el lanzador, continuará donde se quedó.',
        "C'è ancora un'installazione in corso. Uscire comunque?\nRiaprendo il launcher, riprenderà da dove si era fermato."),
    'Already installed? Locate tbc.exe...': (
        'Bereits installiert? tbc.exe suchen...',
        'Déjà installé ? Localiser tbc.exe...',
        '¿Ya instalado? Localizar tbc.exe...',
        'Già installato? Individua tbc.exe...'),
    'Locate tbc.exe': (
        'tbc.exe suchen',
        'Localiser tbc.exe',
        'Localizar tbc.exe',
        'Individua tbc.exe'),
    'Programs': (
        'Programme',
        'Programmes',
        'Programas',
        'Programmi'),
    'Choose the extracted game folder (the one with default.xex)': (
        'Wähle den entpackten Spielordner (den mit default.xex)',
        'Choisissez le dossier du jeu extrait (celui avec default.xex)',
        'Elige la carpeta del juego extraída (la que tiene default.xex)',
        'Scegli la cartella del gioco estratta (quella con default.xex)'),
    'The Bourne Conspiracy - Install & Play': (
        'The Bourne Conspiracy - Installieren & Spielen',
        'The Bourne Conspiracy - Installer et jouer',
        'The Bourne Conspiracy - Instalar y jugar',
        'The Bourne Conspiracy - Installa e gioca'),
    'Your disc. One installer. Ready to play.': (
        'Deine Disc. Ein Installer. Bereit zum Spielen.',
        'Votre disque. Un installateur. Prêt à jouer.',
        'Tu disco. Un instalador. Listo para jugar.',
        'Il tuo disco. Un installer. Pronto per giocare.'),
    'Detailed logs': (
        'Ausführliche Logs',
        'Journaux détaillés',
        'Registros detallados',
        'Log dettagliati'),
    "The renderer's status lines every 10 seconds instead of every minute. Turn on when a developer asks for logs. Each start begins a new log; the one before is kept as game.previous.log.": (
        'Die Statuszeilen des Renderers alle 10 Sekunden statt jede Minute. Einschalten, wenn ein Entwickler um Logs bittet. Jeder Start beginnt ein neues Log; das vorherige bleibt als game.previous.log erhalten.',
        "Les lignes d'état du moteur de rendu toutes les 10 secondes au lieu de chaque minute. À activer quand un développeur demande des journaux. Chaque lancement commence un nouveau journal ; le précédent est conservé sous game.previous.log.",
        'Las líneas de estado del renderizador cada 10 segundos en lugar de cada minuto. Actívalo cuando un desarrollador pida registros. Cada inicio empieza un registro nuevo; el anterior se guarda como game.previous.log.',
        "Le righe di stato del renderer ogni 10 secondi invece che ogni minuto. Attivalo quando uno sviluppatore chiede i log. Ogni avvio inizia un nuovo log; quello precedente resta come game.previous.log."),
    '1  Choose your game disc image (or an extracted game folder)': (
        '1  Wähle dein Disc-Abbild des Spiels (oder einen entpackten Spielordner)',
        "1  Choisissez l'image disque du jeu (ou un dossier du jeu déjà extrait)",
        '1  Elige la imagen de disco del juego (o una carpeta del juego ya extraída)',
        "1  Scegli l'immagine disco del gioco (o una cartella del gioco già estratta)"),
    'Folder...': (
        'Ordner...',
        'Dossier...',
        'Carpeta...',
        'Cartella...'),
    'Choose the folder you extracted the game into (it has default.xex)': (
        'Wähle den Ordner, in den du das Spiel entpackt hast (er enthält default.xex)',
        'Choisissez le dossier dans lequel vous avez extrait le jeu (il contient default.xex)',
        'Elige la carpeta en la que extrajiste el juego (contiene default.xex)',
        'Scegli la cartella in cui hai estratto il gioco (contiene default.xex)'),
    'This folder has no default.xex. Choose the folder you extracted the game disc into (it has default.xex and BourneGame), or your .iso file.': (
        'Dieser Ordner enthält keine default.xex. Wähle den Ordner, in den du die Spiel-Disc entpackt hast (er enthält default.xex und BourneGame), oder deine .iso-Datei.',
        "Ce dossier ne contient pas de default.xex. Choisissez le dossier dans lequel vous avez extrait le disque du jeu (il contient default.xex et BourneGame), ou votre fichier .iso.",
        'Esta carpeta no tiene default.xex. Elige la carpeta en la que extrajiste el disco del juego (contiene default.xex y BourneGame) o tu archivo .iso.',
        'Questa cartella non contiene default.xex. Scegli la cartella in cui hai estratto il disco del gioco (contiene default.xex e BourneGame) o il tuo file .iso.'),
    "Choose your game's .iso file (or extracted game folder) first.": (
        'Wähle zuerst die .iso-Datei deines Spiels (oder den entpackten Spielordner).',
        "Choisissez d'abord le fichier .iso de votre jeu (ou le dossier du jeu extrait).",
        'Elige primero el archivo .iso de tu juego (o la carpeta del juego extraída).',
        'Scegli prima il file .iso del gioco (o la cartella del gioco estratta).'),
    'Choose your ISO (or game folder), then click Install.': (
        'Wähle deine ISO (oder deinen Spielordner) und klicke dann auf Installieren.',
        'Choisissez votre ISO (ou le dossier du jeu), puis cliquez sur Installer.',
        'Elige tu ISO (o la carpeta del juego) y luego haz clic en Instalar.',
        'Scegli la tua ISO (o la cartella del gioco), poi fai clic su Installa.'),
    'Copying game files...': (
        'Kopiere Spieldateien...',
        'Copie des fichiers du jeu...',
        'Copiando los archivos del juego...',
        'Copia dei file di gioco...'),
    'Copying game files... {percent}%': (
        'Kopiere Spieldateien... {percent} %',
        'Copie des fichiers du jeu... {percent} %',
        'Copiando los archivos del juego... {percent} %',
        'Copia dei file di gioco... {percent}%'),
    "Couldn't copy {file} from the game folder.": (
        '{file} konnte nicht aus dem Spielordner kopiert werden.',
        'Impossible de copier {file} depuis le dossier du jeu.',
        'No se pudo copiar {file} desde la carpeta del juego.',
        'Impossibile copiare {file} dalla cartella del gioco.'),
    "The chosen game folder is the install's own game folder, and it's incomplete. Choose your disc image or another copy of the game.": (
        'Der gewählte Spielordner ist der Spielordner dieser Installation, und er ist unvollständig. Wähle dein Disc-Abbild oder eine andere Kopie des Spiels.',
        "Le dossier choisi est le dossier du jeu de cette installation, et il est incomplet. Choisissez votre image disque ou une autre copie du jeu.",
        'La carpeta elegida es la carpeta del juego de esta instalación y está incompleta. Elige tu imagen de disco u otra copia del juego.',
        "La cartella scelta è la cartella di gioco di questa installazione ed è incompleta. Scegli l'immagine disco o un'altra copia del gioco."),
    '1  Choose your game disc image': (
        '1  Wähle dein Disc-Abbild des Spiels',
        "1  Choisissez l'image disque du jeu",
        '1  Elige la imagen de disco del juego',
        "1  Scegli l'immagine disco del gioco"),
    'Choose ISO...': (
        'ISO wählen...',
        "Choisir l'ISO...",
        'Elegir ISO...',
        'Scegli ISO...'),
    '2  Install location': (
        '2  Installationsort',
        "2  Emplacement d'installation",
        '2  Ubicación de instalación',
        '2  Percorso di installazione'),
    'Change...': (
        'Ändern...',
        'Modifier...',
        'Cambiar...',
        'Cambia...'),
    'The installer reads your ISO and builds the game on this PC. First setup may download several GB and take a while. Windows may ask for administrator permission.': (
        'Der Installer liest deine ISO und erstellt das Spiel auf diesem PC. Die erste Einrichtung lädt eventuell mehrere GB herunter und dauert eine Weile. Windows fragt eventuell nach Administratorrechten.',
        "L'installateur lit votre ISO et compile le jeu sur ce PC. La première installation peut télécharger plusieurs Go et prendre un moment. Windows peut demander l'autorisation d'administrateur.",
        'El instalador lee tu ISO y compila el juego en este PC. La primera instalación puede descargar varios GB y tardar un rato. Windows puede pedir permiso de administrador.',
        "L'installer legge la tua ISO e compila il gioco su questo PC. La prima installazione può scaricare diversi GB e richiedere un po' di tempo. Windows potrebbe chiedere l'autorizzazione di amministratore."),
    'Allow required components to be downloaded and installed (Visual Studio Build Tools, ReXGlue SDK)': (
        'Herunterladen und Installieren benötigter Komponenten erlauben (Visual Studio Build Tools, ReXGlue SDK)',
        "Autoriser le téléchargement et l'installation des composants nécessaires (Visual Studio Build Tools, ReXGlue SDK)",
        'Permitir descargar e instalar los componentes necesarios (Visual Studio Build Tools, ReXGlue SDK)',
        "Consenti il download e l'installazione dei componenti necessari (Visual Studio Build Tools, ReXGlue SDK)"),
    'Choose your ISO, then click Install.': (
        'Wähle deine ISO und klicke dann auf Installieren.',
        'Choisissez votre ISO, puis cliquez sur Installer.',
        'Elige tu ISO y luego haz clic en Instalar.',
        'Scegli la tua ISO, poi fai clic su Installa.'),
    '+ Installation details': (
        '+ Installationsdetails',
        "+ Détails de l'installation",
        '+ Detalles de la instalación',
        "+ Dettagli dell'installazione"),
    '- Installation details': (
        '- Installationsdetails',
        "- Détails de l'installation",
        '- Detalles de la instalación',
        "- Dettagli dell'installazione"),
    'Install': (
        'Installieren',
        'Installer',
        'Instalar',
        'Installa'),
    'Installing...': (
        'Installiere...',
        'Installation...',
        'Instalando...',
        'Installazione...'),
    'Continue': (
        'Weiter',
        'Continuer',
        'Continuar',
        'Continua'),
    'Open log': (
        'Log öffnen',
        'Ouvrir le journal',
        'Abrir registro',
        'Apri il log'),
    'Choose your game disc image': (
        'Wähle dein Disc-Abbild des Spiels',
        "Choisissez l'image disque du jeu",
        'Elige la imagen de disco del juego',
        "Scegli l'immagine disco del gioco"),
    'Disc images': (
        'Disc-Abbilder',
        'Images disque',
        'Imágenes de disco',
        'Immagini disco'),
    'All files': (
        'Alle Dateien',
        'Tous les fichiers',
        'Todos los archivos',
        'Tutti i file'),
    'Choose install location': (
        'Installationsort wählen',
        "Choisir l'emplacement d'installation",
        'Elegir ubicación de instalación',
        'Scegli il percorso di installazione'),
    'Log': (
        'Log',
        'Journal',
        'Registro',
        'Log'),
    "There's no install log yet.": (
        'Es gibt noch kein Installations-Log.',
        "Il n'y a pas encore de journal d'installation.",
        'Todavía no hay registro de instalación.',
        "Non c'è ancora un log di installazione."),
    'Choose ISO': (
        'ISO wählen',
        "Choisir l'ISO",
        'Elegir ISO',
        'Scegli ISO'),
    "Choose your game's .iso file first.": (
        'Wähle zuerst die .iso-Datei deines Spiels.',
        "Choisissez d'abord le fichier .iso de votre jeu.",
        'Elige primero el archivo .iso de tu juego.',
        'Scegli prima il file .iso del gioco.'),
    'Install location': (
        'Installationsort',
        "Emplacement d'installation",
        'Ubicación de instalación',
        'Percorso di installazione'),
    'Please choose an install location without these characters: {characters}\n\nThe build tools treat them as special characters and the build fails.\nFor example: {folder}': (
        'Bitte wähle einen Installationsort ohne diese Zeichen: {characters}\n\nDie Build-Tools behandeln sie als Sonderzeichen und der Build schlägt fehl.\nZum Beispiel: {folder}',
        "Choisissez un emplacement d'installation sans ces caractères : {characters}\n\nLes outils de compilation les traitent comme des caractères spéciaux et la compilation échoue.\nPar exemple : {folder}",
        'Elige una ubicación de instalación sin estos caracteres: {characters}\n\nLas herramientas de compilación los tratan como caracteres especiales y la compilación falla.\nPor ejemplo: {folder}',
        'Scegli un percorso di installazione senza questi caratteri: {characters}\n\nGli strumenti di compilazione li trattano come caratteri speciali e la compilazione non riesce.\nAd esempio: {folder}'),
    'non-English letters': (
        'nicht-englische Buchstaben',
        'lettres non anglaises',
        'letras que no son del inglés',
        'lettere non inglesi'),
    'Installed! A desktop shortcut was created.': (
        'Installiert! Eine Desktop-Verknüpfung wurde erstellt.',
        'Installé ! Un raccourci a été créé sur le bureau.',
        '¡Instalado! Se ha creado un acceso directo en el escritorio.',
        'Installato! È stato creato un collegamento sul desktop.'),
    'Install stopped. See the message, or click "Open log".': (
        'Installation abgebrochen. Siehe die Meldung oder klicke auf "Log öffnen".',
        'Installation arrêtée. Lisez le message ou cliquez sur « Ouvrir le journal ».',
        'Instalación detenida. Lee el mensaje o haz clic en "Abrir registro".',
        'Installazione interrotta. Leggi il messaggio o fai clic su "Apri il log".'),
    'Install stopped': (
        'Installation abgebrochen',
        'Installation arrêtée',
        'Instalación detenida',
        'Installazione interrotta'),
    'Checking game files...': (
        'Prüfe Spieldateien...',
        'Vérification des fichiers du jeu...',
        'Comprobando los archivos del juego...',
        'Verifica dei file di gioco...'),
    'Reading your disc image...': (
        'Lese dein Disc-Abbild...',
        'Lecture de votre image disque...',
        'Leyendo tu imagen de disco...',
        "Lettura dell'immagine disco..."),
    'Extracting game files...': (
        'Entpacke Spieldateien...',
        'Extraction des fichiers du jeu...',
        'Extrayendo los archivos del juego...',
        'Estrazione dei file di gioco...'),
    'Extracting game files... {percent}%': (
        'Entpacke Spieldateien... {percent} %',
        'Extraction des fichiers du jeu... {percent} %',
        'Extrayendo los archivos del juego... {percent} %',
        'Estrazione dei file di gioco... {percent}%'),
    'Looking for C++ build tools...': (
        'Suche C++-Build-Tools...',
        'Recherche des outils de compilation C++...',
        'Buscando las herramientas de compilación de C++...',
        'Ricerca degli strumenti di compilazione C++...'),
    'Downloading Visual Studio Build Tools installer...': (
        'Lade den Installer der Visual Studio Build Tools herunter...',
        "Téléchargement du programme d'installation de Visual Studio Build Tools...",
        'Descargando el instalador de Visual Studio Build Tools...',
        'Download del programma di installazione di Visual Studio Build Tools...'),
    'Installing Visual Studio Build Tools (several GB, this can take 10-30 minutes)...': (
        'Installiere Visual Studio Build Tools (mehrere GB, kann 10-30 Minuten dauern)...',
        'Installation de Visual Studio Build Tools (plusieurs Go, cela peut prendre 10 à 30 minutes)...',
        'Instalando Visual Studio Build Tools (varios GB, puede tardar de 10 a 30 minutos)...',
        'Installazione di Visual Studio Build Tools (diversi GB, può richiedere 10-30 minuti)...'),
    'Unpacking the ReXGlue SDK...': (
        'Entpacke das ReXGlue SDK...',
        'Décompression du SDK ReXGlue...',
        'Descomprimiendo el SDK de ReXGlue...',
        "Estrazione dell'SDK ReXGlue..."),
    'Downloading ReXGlue SDK {version}...': (
        'Lade ReXGlue SDK {version} herunter...',
        'Téléchargement du SDK ReXGlue {version}...',
        'Descargando el SDK de ReXGlue {version}...',
        "Download dell'SDK ReXGlue {version}..."),
    'Preparing project files...': (
        'Bereite Projektdateien vor...',
        'Préparation des fichiers du projet...',
        'Preparando los archivos del proyecto...',
        'Preparazione dei file del progetto...'),
    "Recompiling the game code (a few minutes, the bar won't move much)...": (
        'Kompiliere den Spielcode neu (einige Minuten, der Balken bewegt sich kaum)...',
        'Recompilation du code du jeu (quelques minutes, la barre bougera peu)...',
        'Recompilando el código del juego (unos minutos, la barra apenas se moverá)...',
        'Ricompilazione del codice del gioco (qualche minuto, la barra si muoverà poco)...'),
    'Configuring the build...': (
        'Konfiguriere den Build...',
        'Configuration de la compilation...',
        'Configurando la compilación...',
        'Configurazione della compilazione...'),
    'Building the game (compiling: this takes a while)...': (
        'Erstelle das Spiel (Kompilieren, das dauert eine Weile)...',
        'Compilation du jeu (cela prend un moment)...',
        'Compilando el juego (esto tarda un rato)...',
        "Compilazione del gioco (richiede un po' di tempo)..."),
    'Building the game... {percent}%': (
        'Erstelle das Spiel... {percent} %',
        'Compilation du jeu... {percent} %',
        'Compilando el juego... {percent} %',
        'Compilazione del gioco... {percent}%'),
    "This doesn't look like an Xbox 360 disc image.\nChoose the .iso file you made from your game disc.": (
        'Das sieht nicht nach einem Xbox-360-Disc-Abbild aus.\nWähle die .iso-Datei, die du von deiner Spiel-Disc erstellt hast.',
        'Cela ne ressemble pas à une image disque Xbox 360.\nChoisissez le fichier .iso créé à partir de votre disque de jeu.',
        'Esto no parece una imagen de disco de Xbox 360.\nElige el archivo .iso que creaste a partir del disco del juego.',
        "Questa non sembra un'immagine disco Xbox 360.\nScegli il file .iso creato dal disco del gioco."),
    'The disc image ends early while reading {file}.\nIt may be incomplete or damaged.': (
        'Das Disc-Abbild endet vorzeitig beim Lesen von {file}.\nEs ist eventuell unvollständig oder beschädigt.',
        "L'image disque se termine prématurément lors de la lecture de {file}.\nElle est peut-être incomplète ou endommagée.",
        'La imagen de disco termina antes de tiempo al leer {file}.\nPuede estar incompleta o dañada.',
        "L'immagine disco termina prima del previsto durante la lettura di {file}.\nPotrebbe essere incompleta o danneggiata."),
    "default.xex on this disc isn't a valid Xbox 360 executable.": (
        'default.xex auf dieser Disc ist keine gültige Xbox-360-Programmdatei.',
        "default.xex sur ce disque n'est pas un exécutable Xbox 360 valide.",
        'default.xex en este disco no es un ejecutable de Xbox 360 válido.',
        'default.xex su questo disco non è un eseguibile Xbox 360 valido.'),
    "Couldn't read the title ID from default.xex.": (
        'Die Titel-ID konnte nicht aus default.xex gelesen werden.',
        "Impossible de lire l'ID du titre dans default.xex.",
        'No se pudo leer el ID del título de default.xex.',
        "Impossibile leggere l'ID del titolo da default.xex."),
    "Couldn't find the ReXGlue SDK {version} for Windows on GitHub.": (
        'ReXGlue SDK {version} für Windows wurde auf GitHub nicht gefunden.',
        'Impossible de trouver le SDK ReXGlue {version} pour Windows sur GitHub.',
        'No se encontró el SDK de ReXGlue {version} para Windows en GitHub.',
        "Impossibile trovare l'SDK ReXGlue {version} per Windows su GitHub."),
    'A build step failed. Click "Open log" for details.\n\nLast output:\n{output}': (
        'Ein Build-Schritt ist fehlgeschlagen. Klicke auf "Log öffnen" für Details.\n\nLetzte Ausgabe:\n{output}',
        'Une étape de compilation a échoué. Cliquez sur « Ouvrir le journal » pour les détails.\n\nDernière sortie :\n{output}',
        'Falló un paso de la compilación. Haz clic en "Abrir registro" para ver los detalles.\n\nÚltima salida:\n{output}',
        'Un passaggio della compilazione non è riuscito. Fai clic su "Apri il log" per i dettagli.\n\nUltimo output:\n{output}'),
    'Not enough free space. The install needs about {needed} GB, and the chosen drive has {free} GB free.': (
        'Nicht genug freier Speicher. Die Installation braucht etwa {needed} GB, auf dem gewählten Laufwerk sind {free} GB frei.',
        "Espace libre insuffisant. L'installation nécessite environ {needed} Go, et le lecteur choisi a {free} Go libres.",
        'No hay suficiente espacio libre. La instalación necesita unos {needed} GB y la unidad elegida tiene {free} GB libres.',
        "Spazio libero insufficiente. L'installazione richiede circa {needed} GB e l'unità scelta ha {free} GB liberi."),
    "Some game files couldn't be extracted from the disc image:\n{files}\nThe image may be incomplete or damaged.": (
        'Einige Spieldateien konnten nicht aus dem Disc-Abbild entpackt werden:\n{files}\nDas Abbild ist eventuell unvollständig oder beschädigt.',
        "Certains fichiers du jeu n'ont pas pu être extraits de l'image disque :\n{files}\nL'image est peut-être incomplète ou endommagée.",
        'No se pudieron extraer algunos archivos del juego de la imagen de disco:\n{files}\nLa imagen puede estar incompleta o dañada.',
        "Alcuni file di gioco non sono stati estratti dall'immagine disco:\n{files}\nL'immagine potrebbe essere incompleta o danneggiata."),
    'This disc image has no default.xex. Is it an Xbox 360 game disc?': (
        'Dieses Disc-Abbild enthält keine default.xex. Ist es eine Xbox-360-Spiel-Disc?',
        "Cette image disque ne contient pas default.xex. S'agit-il d'un disque de jeu Xbox 360 ?",
        'Esta imagen de disco no tiene default.xex. ¿Es un disco de juego de Xbox 360?',
        'Questa immagine disco non contiene default.xex. È un disco di gioco Xbox 360?'),
    'This disc image is a different game (title ID {id}).\nThis installer needs The Bourne Conspiracy (title ID 565507D4).': (
        'Dieses Disc-Abbild ist ein anderes Spiel (Titel-ID {id}).\nDieser Installer braucht The Bourne Conspiracy (Titel-ID 565507D4).',
        'Cette image disque est un autre jeu (ID du titre {id}).\nCet installateur nécessite The Bourne Conspiracy (ID du titre 565507D4).',
        'Esta imagen de disco es de otro juego (ID del título {id}).\nEste instalador necesita The Bourne Conspiracy (ID del título 565507D4).',
        'Questa immagine disco è di un altro gioco (ID titolo {id}).\nQuesto installer richiede The Bourne Conspiracy (ID titolo 565507D4).'),
    'The C++ build tools (Visual Studio Build Tools with Clang) aren\'t installed.\nTick "Allow required components to be downloaded and installed" and try again.': (
        'Die C++-Build-Tools (Visual Studio Build Tools mit Clang) sind nicht installiert.\nSetze den Haken bei "Herunterladen und Installieren benötigter Komponenten erlauben" und versuche es erneut.',
        "Les outils de compilation C++ (Visual Studio Build Tools avec Clang) ne sont pas installés.\nCochez « Autoriser le téléchargement et l'installation des composants nécessaires » et réessayez.",
        'Las herramientas de compilación de C++ (Visual Studio Build Tools con Clang) no están instaladas.\nMarca "Permitir descargar e instalar los componentes necesarios" y vuelve a intentarlo.',
        'Gli strumenti di compilazione C++ (Visual Studio Build Tools con Clang) non sono installati.\nSeleziona "Consenti il download e l\'installazione dei componenti necessari" e riprova.'),
    'Installing Visual Studio Build Tools failed or was cancelled (code {code}).': (
        'Die Installation der Visual Studio Build Tools ist fehlgeschlagen oder wurde abgebrochen (Code {code}).',
        "L'installation de Visual Studio Build Tools a échoué ou a été annulée (code {code}).",
        'La instalación de Visual Studio Build Tools falló o se canceló (código {code}).',
        "L'installazione di Visual Studio Build Tools non è riuscita o è stata annullata (codice {code})."),
    "Build Tools finished installing but couldn't be found. Restart your PC and run the installer again.": (
        'Die Build Tools wurden installiert, aber nicht gefunden. Starte deinen PC neu und führe den Installer erneut aus.',
        "Build Tools s'est installé mais reste introuvable. Redémarrez votre PC et relancez l'installateur.",
        'Build Tools se instaló pero no se encuentra. Reinicia el PC y vuelve a ejecutar el instalador.',
        "Build Tools è stato installato ma non viene trovato. Riavvia il PC ed esegui di nuovo l'installer."),
    "The bundled ReXGlue SDK doesn't have the expected layout.": (
        'Das mitgelieferte ReXGlue SDK hat nicht den erwarteten Aufbau.',
        "Le SDK ReXGlue fourni n'a pas la structure attendue.",
        'El SDK de ReXGlue incluido no tiene la estructura esperada.',
        "L'SDK ReXGlue incluso non ha la struttura prevista."),
    'The ReXGlue SDK needs to be downloaded.\nTick "Allow required components to be downloaded and installed" and try again.': (
        'Das ReXGlue SDK muss heruntergeladen werden.\nSetze den Haken bei "Herunterladen und Installieren benötigter Komponenten erlauben" und versuche es erneut.',
        "Le SDK ReXGlue doit être téléchargé.\nCochez « Autoriser le téléchargement et l'installation des composants nécessaires » et réessayez.",
        'Hay que descargar el SDK de ReXGlue.\nMarca "Permitir descargar e instalar los componentes necesarios" y vuelve a intentarlo.',
        'L\'SDK ReXGlue deve essere scaricato.\nSeleziona "Consenti il download e l\'installazione dei componenti necessari" e riprova.'),
    "The downloaded ReXGlue SDK doesn't have the expected layout.": (
        'Das heruntergeladene ReXGlue SDK hat nicht den erwarteten Aufbau.',
        "Le SDK ReXGlue téléchargé n'a pas la structure attendue.",
        'El SDK de ReXGlue descargado no tiene la estructura esperada.',
        "L'SDK ReXGlue scaricato non ha la struttura prevista."),
    'Installer is missing its project files (payload). Re-download the installer.': (
        'Dem Installer fehlen seine Projektdateien (Payload). Lade den Installer erneut herunter.',
        "Il manque à l'installateur ses fichiers de projet (payload). Retéléchargez l'installateur.",
        'Al instalador le faltan sus archivos de proyecto (payload). Vuelve a descargar el instalador.',
        "Mancano i file di progetto dell'installer (payload). Scarica di nuovo l'installer."),
    'The ReXGlue SDK is missing bin\\rexglue.exe.': (
        'Dem ReXGlue SDK fehlt bin\\rexglue.exe.',
        'Le SDK ReXGlue ne contient pas bin\\rexglue.exe.',
        'Al SDK de ReXGlue le falta bin\\rexglue.exe.',
        "Nell'SDK ReXGlue manca bin\\rexglue.exe."),
    'Code generation finished but produced no sources. Click "Open log" for details.': (
        'Die Codegenerierung ist fertig, hat aber keine Quellen erzeugt. Klicke auf "Log öffnen" für Details.',
        "La génération de code est terminée mais n'a produit aucune source. Cliquez sur « Ouvrir le journal » pour les détails.",
        'La generación de código terminó pero no produjo fuentes. Haz clic en "Abrir registro" para ver los detalles.',
        'La generazione del codice è terminata ma non ha prodotto sorgenti. Fai clic su "Apri il log" per i dettagli.'),
    'The build finished but tbc.exe wasn\'t produced. Click "Open log" for details.': (
        'Der Build ist fertig, aber tbc.exe wurde nicht erzeugt. Klicke auf "Log öffnen" für Details.',
        "La compilation est terminée mais tbc.exe n'a pas été produit. Cliquez sur « Ouvrir le journal » pour les détails.",
        'La compilación terminó pero no se generó tbc.exe. Haz clic en "Abrir registro" para ver los detalles.',
        'La compilazione è terminata ma tbc.exe non è stato prodotto. Fai clic su "Apri il log" per i dettagli.'),
    'Something unexpected went wrong: {error}\nClick "Open log" for details.': (
        'Etwas Unerwartetes ist schiefgelaufen: {error}\nKlicke auf "Log öffnen" für Details.',
        "Une erreur inattendue s'est produite : {error}\nCliquez sur « Ouvrir le journal » pour les détails.",
        'Algo inesperado salió mal: {error}\nHaz clic en "Abrir registro" para ver los detalles.',
        'Si è verificato un errore imprevisto: {error}\nFai clic su "Apri il log" per i dettagli.'),
    'Launcher language': (
        'Launcher-Sprache',
        'Langue du lanceur',
        'Idioma del lanzador',
        'Lingua del launcher'),
    'Same as game': (
        'Wie das Spiel',
        'Comme le jeu',
        'Igual que el juego',
        'Come il gioco'),
    'Translated by AI, not yet checked by native speakers.': (
        'Von KI übersetzt, noch nicht von Muttersprachlern geprüft.',
        'Traduit par IA, pas encore vérifié par des locuteurs natifs.',
        'Traducido por IA, aún no revisado por hablantes nativos.',
        "Tradotto dall'IA, non ancora verificato da madrelingua."),
    'Game language': (
        'Spielsprache',
        'Langue du jeu',
        'Idioma del juego',
        'Lingua del gioco'),
    'Aim assist': (
        'Zielhilfe',
        'Aide à la visée',
        'Asistencia de apuntado',
        'Mira assistita'),
    "Smoothing: how much of the game's camera easing stays with mouse look (lower is more responsive). Aiming sensitivity applies over the shoulder and when shooting from cover. Aim assist: the game's sticky aim, made for a controller; off by default with keyboard and mouse (for a controller used alongside too).": (
        'Glättung: wie viel der Kameraverzögerung des Spiels bei Maussteuerung bleibt (weniger reagiert direkter). Die Zielempfindlichkeit gilt beim Zielen über die Schulter und beim Schießen aus der Deckung. Zielhilfe: das klebrige Zielen des Spiels, für Controller gemacht; mit Tastatur und Maus standardmäßig aus (auch für einen zusätzlich genutzten Controller).',
        "Lissage : la part de l'amortissement de caméra du jeu conservée avec la souris (moins = plus réactif). La sensibilité de visée s'applique en visée par-dessus l'épaule et en tirant depuis un abri. Aide à la visée : la visée collante du jeu, conçue pour une manette ; désactivée par défaut avec clavier et souris (y compris pour une manette utilisée en même temps).",
        'Suavizado: cuánto del suavizado de cámara del juego se mantiene con el ratón (menos es más directo). La sensibilidad al apuntar se aplica al apuntar sobre el hombro y al disparar desde cobertura. Asistencia de apuntado: el apuntado pegajoso del juego, pensado para mando; desactivada por defecto con teclado y ratón (también para un mando usado a la vez).',
        "Smussamento: quanta parte dell'ammorbidimento della telecamera del gioco resta con il mouse (meno è più reattivo). La sensibilità di mira vale mirando sopra la spalla e sparando dalla copertura. Mira assistita: la mira 'appiccicosa' del gioco, pensata per il controller; disattivata di default con tastiera e mouse (anche per un controller usato insieme)."),
    "Above 60 is experimental: some scripted scenes can stall. For smoother motion, keep 60 and turn on your graphics driver's frame generation (NVIDIA Smooth Motion, AMD Fluid Motion Frames); see the README.": (
        'Über 60 ist experimentell: Manche geskripteten Szenen können hängen bleiben. Für flüssigere Bewegung bleib bei 60 und schalte die Frame-Generierung deines Grafiktreibers ein (NVIDIA Smooth Motion, AMD Fluid Motion Frames); siehe README.',
        "Au-delà de 60, c'est expérimental : certaines scènes scriptées peuvent se bloquer. Pour un mouvement plus fluide, restez à 60 et activez la génération d'images de votre pilote graphique (NVIDIA Smooth Motion, AMD Fluid Motion Frames) ; voir le README.",
        'Por encima de 60 es experimental: algunas escenas programadas pueden atascarse. Para un movimiento más fluido, deja 60 y activa la generación de fotogramas de tu controlador gráfico (NVIDIA Smooth Motion, AMD Fluid Motion Frames); consulta el README.',
        'Oltre 60 è sperimentale: alcune scene scriptate possono bloccarsi. Per un movimento più fluido, resta a 60 e attiva la generazione di fotogrammi del driver grafico (NVIDIA Smooth Motion, AMD Fluid Motion Frames); vedi il README.'),
    'config unchanged': (
        'Konfiguration unverändert',
        'configuration inchangée',
        'configuración sin cambios',
        'configurazione invariata'),
    'Takedown (when the adrenaline meter has a tier filled)': (
        'Takedown (wenn eine Stufe der Adrenalinanzeige gefüllt ist)',
        "Neutralisation (quand un niveau de la jauge d'adrénaline est rempli)",
        'Derribo (cuando un nivel del medidor de adrenalina está lleno)',
        "Atterramento (quando un livello dell'indicatore di adrenalina è pieno)"),
    "The installer reads your ISO and builds the game on this PC. If this PC doesn't have Microsoft's C++ build tools yet, it downloads and installs them first (Visual Studio Build Tools, several GB; Windows asks for administrator permission), so the first install can take a while.": (
        "Der Installer liest deine ISO und erstellt das Spiel auf diesem PC. Fehlen auf diesem PC noch Microsofts C++-Build-Tools, lädt er sie zuerst herunter und installiert sie (Visual Studio Build Tools, mehrere GB; Windows fragt nach Administratorrechten), daher kann die erste Installation eine Weile dauern.",
        "L'installateur lit votre ISO et compile le jeu sur ce PC. Si ce PC n'a pas encore les outils de compilation C++ de Microsoft, il les télécharge et les installe d'abord (Visual Studio Build Tools, plusieurs Go ; Windows demande l'autorisation d'administrateur), la première installation peut donc prendre un moment.",
        "El instalador lee tu ISO y compila el juego en este PC. Si este PC aún no tiene las herramientas de compilación de C++ de Microsoft, primero las descarga e instala (Visual Studio Build Tools, varios GB; Windows pide permiso de administrador), así que la primera instalación puede tardar un rato.",
        "L'installer legge la tua ISO e compila il gioco su questo PC. Se questo PC non ha ancora gli strumenti di compilazione C++ di Microsoft, prima li scarica e li installa (Visual Studio Build Tools, diversi GB; Windows chiede l'autorizzazione di amministratore), quindi la prima installazione può richiedere un po' di tempo."),
    'CMake wasn\'t found. Open the Visual Studio Installer, click Modify on your Visual Studio, tick "C++ CMake tools for Windows" and install, then try again.': (
        'CMake wurde nicht gefunden. Öffne den Visual Studio Installer, klicke bei deinem Visual Studio auf "Ändern", setze den Haken bei "C++-CMake-Tools für Windows", installiere und versuche es dann erneut.',
        'CMake est introuvable. Ouvrez Visual Studio Installer, cliquez sur Modifier pour votre Visual Studio, cochez « Outils CMake C++ pour Windows », installez, puis réessayez.',
        'No se encontró CMake. Abre el Instalador de Visual Studio, haz clic en Modificar en tu Visual Studio, marca "Herramientas de CMake de C++ para Windows", instala y vuelve a intentarlo.',
        'CMake non è stato trovato. Apri il Visual Studio Installer, fai clic su Modifica per il tuo Visual Studio, seleziona "Strumenti CMake C++ per Windows", installa e riprova.'),
    'Texture filtering': (
        'Texturfilterung',
        'Filtrage des textures',
        'Filtrado de texturas',
        'Filtro texture'),
    "Game's own": (
        'Wie im Spiel',
        'Celui du jeu',
        'El del juego',
        'Quello del gioco'),
    'Anisotropic 4x': (
        'Anisotrop 4x',
        'Anisotrope 4x',
        'Anisotrópico 4x',
        'Anisotropico 4x'),
    'Anisotropic 8x': (
        'Anisotrop 8x',
        'Anisotrope 8x',
        'Anisotrópico 8x',
        'Anisotropico 8x'),
    'Anisotropic 16x': (
        'Anisotrop 16x',
        'Anisotrope 16x',
        'Anisotrópico 16x',
        'Anisotropico 16x'),
    "Texture filtering is for the native renderer: it keeps floors, roads and walls sharp at an angle. The HUD and text keep the game's own filtering.": (
        'Die Texturfilterung gilt für den nativen Renderer: Sie hält Böden, Straßen und Wände auch im schrägen Blickwinkel scharf. HUD und Text behalten die Filterung des Spiels.',
        "Le filtrage des textures s'applique au moteur de rendu natif : il garde les sols, les routes et les murs nets vus de biais. Le HUD et le texte gardent le filtrage du jeu.",
        'El filtrado de texturas es para el renderizador nativo: mantiene nítidos los suelos, las carreteras y las paredes vistos en ángulo. El HUD y el texto conservan el filtrado del juego.',
        "Il filtro texture vale per il renderer nativo: mantiene nitidi pavimenti, strade e muri visti di sbieco. L'HUD e il testo mantengono il filtro del gioco."),
    'Adding the missing C++ parts to your Visual Studio (this can take 10-30 minutes)...': (
        'Die fehlenden C++-Teile werden zu deinem Visual Studio hinzugefügt (das kann 10–30 Minuten dauern)...',
        'Ajout des éléments C++ manquants à votre Visual Studio (cela peut prendre 10 à 30 minutes)...',
        'Añadiendo los componentes de C++ que faltan a tu Visual Studio (puede tardar entre 10 y 30 minutos)...',
        'Aggiunta delle parti C++ mancanti al tuo Visual Studio (può richiedere 10-30 minuti)...'),
    # The install screen in 007's numbered-step layout (5 Dec): the 007 installer's translations, two new.
    'Game disc': (
        'Spiel-Disc',
        'Disque du jeu',
        'Disco del juego',
        'Disco del gioco'),
    'Type a full path, for example {example}': (
        'Gib einen vollständigen Pfad ein, zum Beispiel {example}',
        'Saisissez un chemin complet, par exemple {example}',
        'Escribe una ruta completa, por ejemplo {example}',
        'Inserisci un percorso completo, ad esempio {example}'),
    "The path has characters the build tools can't handle: {characters}": (
        'Der Pfad enthält Zeichen, mit denen die Build-Tools nicht umgehen können: {characters}',
        'Le chemin contient des caractères que les outils de compilation ne gèrent pas : {characters}',
        'La ruta tiene caracteres que las herramientas de compilación no admiten: {characters}',
        'Il percorso contiene caratteri che gli strumenti di compilazione non gestiscono: {characters}'),
    'Not enough free space: about {needed} GB needed, {free} GB free': (
        'Nicht genug freier Speicher: etwa {needed} GB nötig, {free} GB frei',
        "Pas assez d'espace libre : environ {needed} Go nécessaires, {free} Go libres",
        'No hay espacio libre suficiente: se necesitan unos {needed} GB, hay {free} GB libres',
        'Spazio libero insufficiente: servono circa {needed} GB, {free} GB liberi'),
    'Disc image (.iso)': (
        'Disc-Image (.iso)',
        'Image disque (.iso)',
        'Imagen de disco (.iso)',
        'Immagine disco (.iso)'),
    'Extracted folder': (
        'Entpackter Ordner',
        'Dossier extrait',
        'Carpeta extraída',
        'Cartella estratta'),
    'Ready: click Install.': (
        'Bereit: Klicke auf Installieren.',
        'Prêt : cliquez sur Installer.',
        'Listo: haz clic en Instalar.',
        'Pronto: fai clic su Installa.'),
    'Choose your game disc image or folder': (
        'Wähle das Disc-Image oder den Ordner deines Spiels',
        "Choisissez l'image disque ou le dossier du jeu",
        'Elige la imagen de disco o la carpeta del juego',
        "Scegli l'immagine disco o la cartella del gioco"),
    'Is your game a disc image or a folder you extracted it into?': (
        'Ist dein Spiel ein Disc-Image oder ein Ordner, in den du es entpackt hast?',
        "Votre jeu est-il une image disque ou un dossier dans lequel vous l'avez extrait ?",
        '¿Tu juego es una imagen de disco o una carpeta en la que lo extrajiste?',
        "Il tuo gioco è un'immagine disco o una cartella in cui l'hai estratto?"),
    'No disc chosen yet': (
        'Noch keine Disc gewählt',
        'Aucun disque choisi',
        'Aún no has elegido un disco',
        'Nessun disco scelto'),
    'Choose folder...': (
        'Ordner wählen...',
        'Choisir un dossier...',
        'Elegir carpeta...',
        'Scegli cartella...'),
    'No special characters in the path': (
        'Keine Sonderzeichen im Pfad',
        'Aucun caractère spécial dans le chemin',
        'Sin caracteres especiales en la ruta',
        'Nessun carattere speciale nel percorso'),
    'Inside another install or build folder: {outer}': (
        'In einer anderen Installation oder einem Build-Ordner: {outer}',
        'Dans une autre installation ou un dossier de compilation : {outer}',
        'Dentro de otra instalación o carpeta de compilación: {outer}',
        "Dentro un'altra installazione o cartella di compilazione: {outer}"),
    'Not inside another install or build folder': (
        'Nicht in einer anderen Installation oder einem Build-Ordner',
        'Pas dans une autre installation ni un dossier de compilation',
        'No está dentro de otra instalación ni carpeta de compilación',
        "Non è dentro un'altra installazione o cartella di compilazione"),
    'The path is long ({length} characters): the build may fail': (
        'Der Pfad ist lang ({length} Zeichen): der Build kann fehlschlagen',
        'Le chemin est long ({length} caractères) : la compilation peut échouer',
        'La ruta es larga ({length} caracteres): la compilación puede fallar',
        'Il percorso è lungo ({length} caratteri): la compilazione potrebbe fallire'),
    'Path short enough for the build': (
        'Pfad kurz genug für den Build',
        'Chemin assez court pour la compilation',
        'Ruta lo bastante corta para la compilación',
        'Percorso abbastanza corto per la compilazione'),
    'Enough free space: about {needed} GB needed, {free} GB free': (
        'Genug freier Speicher: etwa {needed} GB nötig, {free} GB frei',
        'Espace libre suffisant : environ {needed} Go nécessaires, {free} Go libres',
        'Espacio libre suficiente: se necesitan unos {needed} GB, hay {free} GB libres',
        'Spazio libero sufficiente: servono circa {needed} GB, {free} GB liberi'),
    'Disc: {game} (media ID {id})': (
        'Disc: {game} (Medien-ID {id})',
        'Disque : {game} (ID de média {id})',
        'Disco: {game} (ID de medio {id})',
        'Disco: {game} (ID supporto {id})'),
    'Media ID {id}': (
        'Medien-ID {id}',
        'ID de média {id}',
        'ID de medio {id}',
        'ID supporto {id}'),
    'Next': (
        'Weiter',
        'Suivant',
        'Siguiente',
        'Avanti'),
    'The game will be installed in {language}, your Windows language (you can change it later in the launcher).': (
        'Das Spiel wird auf {language} installiert, der Sprache deines Windows (du kannst sie später im Launcher ändern).',
        'Le jeu sera installé en {language}, la langue de votre Windows (vous pourrez la changer plus tard dans le lanceur).',
        'El juego se instalará en {language}, el idioma de tu Windows (puedes cambiarlo después en el lanzador).',
        'Il gioco verrà installato in {language}, la lingua del tuo Windows (potrai cambiarla in seguito nel launcher).'),
    "Your Windows language isn't one the game has. Pick the language to install (you can change it later in the launcher).": (
        'Die Sprache deines Windows gibt es im Spiel nicht. Wähle die Sprache, die installiert werden soll (du kannst sie später im Launcher ändern).',
        "La langue de votre Windows n'existe pas dans le jeu. Choisissez la langue à installer (vous pourrez la changer plus tard dans le lanceur).",
        'El idioma de tu Windows no está en el juego. Elige el idioma que se instalará (puedes cambiarlo después en el lanzador).',
        'La lingua del tuo Windows non è presente nel gioco. Scegli la lingua da installare (potrai cambiarla in seguito nel launcher).'),
    "This disc isn't supported yet (media ID {id}). The port is made for each disc's exact game files, so it can't install this one. Send us its media ID so it can be added.": (
        'Diese Disc wird noch nicht unterstützt (Medien-ID {id}). Die Portierung ist für die genauen Spieldateien jeder Disc gemacht, daher kann sie nicht installiert werden. Schick uns ihre Medien-ID, damit sie hinzugefügt werden kann.',
        "Ce disque n'est pas encore pris en charge (ID de média {id}). Le portage est fait pour les fichiers exacts de chaque disque, il ne peut donc pas être installé. Envoyez-nous son ID de média pour qu'il puisse être ajouté.",
        'Este disco aún no es compatible (ID de medio {id}). El port está hecho para los archivos exactos de cada disco, así que no se puede instalar. Envíanos su ID de medio para poder añadirlo.',
        'Questo disco non è ancora supportato (ID supporto {id}). Il port è fatto per i file esatti di ogni disco, quindi non può essere installato. Inviaci il suo ID supporto, così potrà essere aggiunto.'),
}

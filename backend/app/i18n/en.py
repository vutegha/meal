# ruff: noqa: E501  (catalogue : une phrase par ligne, plus lisible que coupée)
"""Traduction anglaise : texte français (clé) → texte anglais.

Les `{valeurs}` doivent être les mêmes des deux côtés (vérifié par tests/test_i18n.py). Une clé à
`{valeurs}` sert aussi à reconnaître un message déjà composé (`translate_message`).
"""

# Messages d'erreur et d'état renvoyés par l'API.
ERRORS: dict[str, str] = {
    "Placez au moins une activité au chronogramme avant de le valider": "Place at least one activity on the schedule before validating it",
    "Validez d'abord le chronogramme : Trasséo propose alors le plan": "Validate the schedule first: Trasséo then proposes the plan",
    "Validez d'abord le chronogramme : Trasséo propose alors le plan.": "Validate the schedule first: Trasséo then proposes the plan.",
    "Ce plan est validé : repassez-le en brouillon d'abord": "This plan is approved: set it back to draft first",
    "Ce plan est validé : repassez-le en brouillon d'abord.": "This plan is approved: set it back to draft first.",
    "Plan de suivi-évaluation introuvable": "Monitoring and evaluation plan not found",
    "Ce lien de consultation n'existe pas, a expiré ou a été retiré": "This view link does not exist, has expired or was withdrawn",
    "Jeton d'accès inconnu, expiré ou retiré": "Unknown, expired or revoked access token",
    "Ce code est déjà utilisé dans la bibliothèque": "This code is already used in the library",
    "Aucun projet à exporter": "No project to export",
    "Jeton d'accès manquant : en-tête « Authorization: Bearer trs_… »": 'Missing access token: header "Authorization: Bearer trs_…"',
    "Trop de requêtes avec ce jeton, réessayer dans une heure": "Too many requests with this token, try again in an hour",
    "Ce jeton ne donne pas accès aux réponses aux formulaires": "This token does not give access to form responses",
    "Projet introuvable pour ce jeton": "Project not found for this token",
    "Connectez d'abord KoboToolbox (Organisation > Réglages de l'espace)": "Connect KoboToolbox first (Organisation > Space settings)",
    "Ce formulaire n'est pas relié à KoboToolbox": "This form is not linked to KoboToolbox",
    "Adresse du serveur attendue sous la forme https://kf.kobotoolbox.org": "Server address expected as https://kf.kobotoolbox.org",
    "Adresse du serveur non autorisée": "Server address not allowed",
    "Serveur KoboToolbox introuvable": "KoboToolbox server not found",
    "Ce serveur pointe vers une adresse privée": "This server points to a private address",
    "KoboToolbox ne répond pas, réessayez plus tard": "KoboToolbox is not responding, try again later",
    "Jeton KoboToolbox refusé : vérifiez-le dans les réglages": "KoboToolbox token refused: check it in the settings",
    "Formulaire KoboToolbox introuvable": "KoboToolbox form not found",
    "KoboToolbox a répondu {status}": "KoboToolbox answered {status}",
    "Réponse inattendue de KoboToolbox": "Unexpected answer from KoboToolbox",
    "Identifiant de formulaire KoboToolbox invalide": "Invalid KoboToolbox form identifier",
    "Fichier trop lourd (5 Mo au plus)": "File too large (5 MB at most)",
    "Fichier XLSForm illisible : enregistrez-le au format .xlsx": "Unreadable XLSForm file: save it as .xlsx",
    "Feuille « survey » introuvable ou vide": "« survey » sheet missing or empty",
    "Aucune question reprise dans ce formulaire": "No question could be imported from this form",
    "Réponse sans identifiant": "Response without an identifier",
    "Mot de passe trop facile à deviner : il fait partie des mots de passe les plus utilisés. Une courte phrase de plusieurs mots est plus sûre": "Password too easy to guess: it is one of the most used passwords. A short sentence of several words is safer",
    "Mot de passe trop facile à deviner : il répète presque toujours les mêmes caractères. Une courte phrase de plusieurs mots est plus sûre": "Password too easy to guess: it repeats almost the same characters. A short sentence of several words is safer",
    "Mot de passe trop facile à deviner : c'est une suite de chiffres ou de touches du clavier (123456, azerty). Une courte phrase de plusieurs mots est plus sûre": "Password too easy to guess: it is a run of digits or keyboard keys (123456, qwerty). A short sentence of several words is safer",
    "Mot de passe trop facile à deviner : il reprend presque tel quel votre nom, votre adresse e-mail ou le nom de votre organisation. Ajoutez d'autres mots, ou choisissez une courte phrase": "Password too easy to guess: it is almost exactly your name, your e-mail address or your organisation's name. Add other words, or choose a short sentence",
    "Cet espace demande la double authentification : activez-la dans Mon compte (code par e-mail, application ou clé d'accès)": "This space requires two-factor authentication: turn it on in My account (e-mail code, app or passkey)",
    "Fichier trop lourd (15 Mo au plus)": "File too large (15 MB at most)",
    "Polygone invalide dans le fichier": "Invalid polygon in the file",
    "Coordonnées hors degrés : enregistrez le fichier en WGS 84 (EPSG:4326)": "Coordinates are not in degrees: save the file as WGS 84 (EPSG:4326)",
    "Fichier GeoJSON illisible": "Unreadable GeoJSON file",
    "Fichier TopoJSON : enregistrez-le en GeoJSON": "TopoJSON file: save it as GeoJSON",
    "Fichier GeoJSON attendu (FeatureCollection)": "GeoJSON file expected (FeatureCollection)",
    "Trop de zones ({count}) : {max} au plus": "Too many zones ({count}): {max} at most",
    "Aucun polygone dans ce fichier": "No polygon in this file",
    "{count} élément(s) sans polygone ignoré(s)": "{count} item(s) without a polygon ignored",
    "Contours simplifiés pour rester légers à afficher": "Outlines simplified to stay light to display",
    "Shapefile incomplet : ajoutez le fichier .dbf": "Incomplete Shapefile: add the .dbf file",
    "Format non reconnu : GeoJSON, Shapefile (.zip ou .shp + .dbf + .prj) ou GeoPackage": (
        "Unrecognised format: GeoJSON, Shapefile (.zip or .shp + .dbf + .prj) or GeoPackage"
    ),
    "Archive .zip illisible": "Unreadable .zip archive",
    "Archive trop lourde une fois décompressée (80 Mo au plus)": (
        "Archive too large once unzipped (80 MB at most)"
    ),
    "Système de coordonnées (.prj) non reconnu": "Coordinate system (.prj) not recognised",
    "Coordonnées en mètres sans fichier .prj : ajoutez le .prj du Shapefile": (
        "Coordinates in metres without a .prj file: add the Shapefile's .prj"
    ),
    "Shapefile illisible": "Unreadable Shapefile",
    "GeoPackage illisible": "Unreadable GeoPackage",
    "Aucune couche de polygones dans ce GeoPackage": "No polygon layer in this GeoPackage",
    "Choisissez la question qui donne le nom de la zone": "Choose the question that gives the zone name",
    "Choisissez la question à calculer": "Choose the question to calculate",
    "Les seuils doivent être croissants": "Thresholds must be in increasing order",
    "Choisissez les limites des zones": "Choose the zone boundaries",
    "La position doit venir d'une question GPS": "The position must come from a GPS question",
    "Le nom de la zone doit venir d'une question texte ou à choix": "The zone name must come from a text or choice question",
    "La valeur à calculer doit être un nombre": "The value to calculate must be a number",
    "Le pourcentage porte sur une question à choix ou oui / non": "The percentage applies to a choice or yes / no question",
    "Choisissez la réponse dont on calcule le pourcentage": "Choose the answer whose percentage is calculated",
    "La couleur des points vient d'une question à choix ou oui / non": "Point colours come from a choice or yes / no question",
    "Un filtre porte sur une question à choix ou oui / non": "A filter applies to a choice or yes / no question",
    "Plusieurs choix": "Several choices",
    "Sans réponse": "No answer",
    "Autres": "Others",
    "Photo introuvable : renvoyez-la avant la réponse": "Photo not found: send it again before the response",
    "La même photo est citée deux fois": "The same photo is cited twice",
    "Photo attendue (JPEG, PNG ou WebP)": "Photo expected (JPEG, PNG or WebP)",
    "« {label} » : au moins {min} entrées": "“{label}”: at least {min} entries",
    "« {label} » : au plus {max} entrées": "“{label}”: at most {max} entries",
    "« {label} » : liste d'entrées attendue": "“{label}”: list of entries expected",
    "« {label} » : photo attendue": "“{label}”: photo expected",
    "« {label} » n° {number} : {error}": "“{label}” no. {number}: {error}",
    "Version du formulaire inconnue": "Unknown form version",
    "Des réponses ont déjà été reçues : le type de ces questions ne peut plus changer ({changed}). Ajoutez plutôt une nouvelle question.": "Responses have already been received: the type of these questions can no longer change ({changed}). Add a new question instead.",
    "Indiquez le numérateur et le dénominateur": "Give both the numerator and the denominator",
    "Le code {code} figure deux fois dans la liste": "Code {code} appears twice in the list",
    "Expliquez pourquoi la réponse est rejetée": "Explain why the response is rejected",
    "Aucun calcul depuis un formulaire n'est défini pour cet indicateur": (
        "No calculation from a form is set for this indicator"
    ),
    "Formulaire introuvable dans ce projet": "Form not found in this project",
    "La question à additionner doit être un nombre du formulaire": (
        "The question to add up must be a number question of the form"
    ),
    "La condition porte sur une question inconnue du formulaire": (
        "The condition refers to an unknown question of the form"
    ),
    "La ventilation se fait par une question à choix unique ou oui/non": (
        "The breakdown uses a single-choice or yes/no question"
    ),
    "Cette ventilation n'est pas prévue pour l'indicateur": (
        "This breakdown is not planned for the indicator"
    ),
    "« {label} » : au moins {min} caractères": "“{label}”: at least {min} characters",
    "« {label} » : au plus {max} caractères": "“{label}”: at most {max} characters",
    "« {label} » : valeur minimale {min}": "“{label}”: minimum value {min}",
    "« {label} » : valeur maximale {max}": "“{label}”: maximum value {max}",
    "« {label} » : le minimum dépasse le maximum": "“{label}”: the minimum is above the maximum",
    "« {label} » : la condition doit porter sur une question précédente": (
        "“{label}”: the condition must refer to an earlier question"
    ),
    "Choisissez la question à additionner": "Choose the question to add up",
    "La ventilation demande une question et une dimension": (
        "The breakdown needs a question and a dimension"
    ),
    "« {label} » : heure attendue (HH:MM)": "“{label}”: time expected (HH:MM)",
    "« {label} » : position attendue": "“{label}”: location expected",
    "« {label} » : position hors limites": "“{label}”: location out of range",
    "Vous avez soumis ce document : un autre responsable doit l'approuver": (
        "You submitted this document: another manager must approve it"
    ),
    "Cette période figure dans le rapport approuvé « {title} » : seul l'administrateur peut en modifier les valeurs": (
        "This period is covered by the approved report “{title}”: only the administrator can change its values"
    ),
    "La ventilation ne correspond pas au total : {dimensions}": (
        "The breakdown does not add up to the total: {dimensions}"
    ),
    # Double authentification : code par e-mail et clés d'accès
    "L'envoi d'e-mails n'est pas configuré sur ce serveur : le code ne peut pas partir.": (
        "E-mail sending is not configured on this server: the code cannot be sent."
    ),
    "Trop de codes demandés. Réessayez dans quelques minutes.": (
        "Too many codes requested. Try again in a few minutes."
    ),
    "Le code par e-mail est déjà actif": "The e-mail code is already enabled",
    "Clé d'accès introuvable": "Passkey not found",
    "Demande expirée : recommencez": "Request expired: start again",
    "{count} clés d'accès au plus : supprimez-en une d'abord": (
        "{count} passkeys at most: delete one first"
    ),
    "Clé d'accès refusée par la vérification": "The passkey failed verification",
    "Cette clé d'accès est déjà enregistrée": "This passkey is already registered",
    "Clé d'accès inconnue": "Unknown passkey",
    # Apprentissage des TdR
    "Seul un TdR importé peut servir de modèle": "Only an imported ToR can serve as a model",
    "Format non pris en charge : Word (.docx), PDF ou texte (.txt)": (
        "Unsupported format: Word (.docx), PDF or text (.txt)"
    ),
    "Aucun texte lisible : document scanné ? Importez une version Word, PDF texte ou .txt": (
        "No readable text: scanned document? Import a Word, text PDF or .txt version"
    ),
    "Élément introuvable": "Item not found",
    "Cette section ne peut pas être approfondie.": "This section cannot be expanded.",
    "Aucune section repérée dans ce document : donnez des titres à ses parties (styles Titre 1 ou Titre 2 de Word, ou titres numérotés), puis réessayez": (
        "No sections found in this document: give its parts headings (Word Heading 1 or Heading 2 styles, or numbered headings), then try again"
    ),
    # Authentification et comptes
    "Authentification requise": "Authentication required",
    "Identifiants invalides": "Invalid credentials",
    "Code de vérification requis": "Verification code required",
    "Code de vérification incorrect": "Incorrect verification code",
    "Code incorrect": "Incorrect code",
    "Mot de passe incorrect": "Incorrect password",
    "Mot de passe actuel incorrect": "Current password is incorrect",
    "Choisissez un mot de passe différent": "Choose a different password",
    "Jeton de rafraîchissement invalide": "Invalid refresh token",
    "Lien invalide ou expiré : demandez-en un nouveau": "Invalid or expired link: ask for a new one",
    "La double authentification est déjà active": "Two-factor authentication is already enabled",
    "Trop de tentatives, réessayer plus tard": "Too many attempts, try again later",
    "Trop de tentatives de connexion. Réessayez dans {minutes} minutes.": (
        "Too many sign-in attempts. Try again in {minutes} minutes."
    ),
    "Cette adresse e-mail est déjà utilisée": "This email address is already in use",
    "Confirmez d'abord votre adresse e-mail : ouvrez le lien reçu à l'inscription": (
        "Confirm your email address first: open the link you received when you signed up"
    ),
    "Adresse déjà confirmée : connectez-vous": ("Address already confirmed: sign in"),
    "Notification introuvable": "Notification not found",
    "Cet espace est suspendu : contactez l'équipe de Trasséo": (
        "This workspace is suspended: contact the Trasséo team"
    ),
    "Compte introuvable": "Account not found",
    "Vous ne pouvez pas désactiver votre propre compte": "You cannot deactivate your own account",
    "Activez la double authentification dans Mon compte pour administrer un espace partagé "
    "avec d'autres membres": (
        "Turn on two-step verification in My account to administer a workspace shared with "
        "other members"
    ),
    "Cet espace est déjà suspendu": "This workspace is already suspended",
    "Cet espace n'est pas suspendu": "This workspace is not suspended",
    "Un compte d'administration de la plateforme ne peut pas être membre d'une organisation": (
        "A platform administration account cannot be a member of an organization"
    ),
    # Paramètres des factures
    "Pas de logo propre à ce client": "This customer has no logo of its own",
    "Logo trop lourd (2 Mo au plus)": "Logo too large (2 MB max)",
    "Le logo doit être une image PNG ou JPEG": "The logo must be a PNG or JPEG image",
    "Aucune facture : paiement non encaissé": "No invoice: payment not received",
    "Cette formule ne correspond pas au type de compte": (
        "This plan does not match the account type"
    ),
    "Le nom de l'organisation est requis": "The organisation's name is required",
    "Activez la double authentification sur votre compte pour ouvrir le back-office.": (
        "Enable two-factor authentication on your account to open the back office."
    ),
    "Vous êtes le seul administrateur de : {names}. Nommez un autre administrateur ou fermez "
    "l'espace avant de supprimer votre compte.": (
        "You are the only administrator of: {names}. Appoint another administrator or close the "
        "workspace before deleting your account."
    ),
    "Compte supprimé": "Deleted account",
    # Version de démonstration
    "Cette action n'est pas disponible dans la version de démonstration.": (
        "This action is not available in the demo version."
    ),
    # Organisations et membres
    "Organisation introuvable": "Organisation not found",
    "Un avis ne peut être publié qu'avec l'accord écrit de la personne.": (
        "A review can only be published with the person's written consent."
    ),
    "Saisissez la citation en français.": "Enter the quote in French.",
    "Pas de logo": "No logo",
    "Pas de photo": "No photo",
    "Espace introuvable": "Workspace not found",
    "Membre introuvable": "Member not found",
    "Cette personne est déjà membre": "This person is already a member",
    "Cette personne n'est pas membre": "This person is not a member",
    "L'organisation doit garder au moins un administrateur": (
        "The organisation must keep at least one administrator"
    ),
    "Nom complet requis pour une personne qui n'a pas encore de compte": (
        "Full name is required for someone who does not have an account yet"
    ),
    "{app} : invitation à rejoindre {org}": "{app}: invitation to join {org}",
    "Bonjour {name},\n\nVous êtes invité(e) à rejoindre l'espace {org} sur {app}. Pour "
    "choisir votre mot de passe, ouvrez ce lien (valable {days} jours, une seule fois) :"
    "\n{link}\n\nSi vous ne vous attendiez pas à ce message, ignorez-le.": (
        "Hello {name},\n\nYou have been invited to join the {org} workspace on {app}. To "
        "choose your password, open this link (valid for {days} days, once only):\n{link}"
        "\n\nIf you were not expecting this message, please ignore it."
    ),
    "Cette personne appartient aussi à un autre espace : elle doit utiliser « Mot de passe "
    "oublié »": (
        "This person also belongs to another workspace: they must use “Forgot your password?”"
    ),
    "Recopiez exactement le nom de l'espace": "Type the workspace's name exactly",
    "Droits insuffisants": "Insufficient permissions",
    "Réservé au chef de projet": "Reserved for the project manager",
    # Introuvables : « {what} introuvable », avec les noms ci-dessous
    "{what} introuvable": "{what} not found",
    "Introuvable": "Not found",
    "Not Found": "Not Found",
    "Action": "Action",
    "Brouillon": "Draft",
    "Document": "Document",
    "Dépense": "Expense",
    "Exécution": "Execution",
    "Fichier": "File",
    "Format": "Format",
    "Formulaire": "Form",
    "Indicateur": "Indicator",
    "Leçon": "Lesson",
    "Ligne budgétaire": "Budget line",
    "Modèle": "Template",
    "Paiement": "Payment",
    "Pièce": "Attachment",
    "Projet": "Project",
    "Proposition": "Proposal",
    "Rapport": "Report",
    "Retour": "Feedback",
    "Réponse": "Response",
    "Section": "Section",
    "TdR": "ToR",
    "Tâche": "Task",
    "Valeur": "Value",
    "Vignette": "Thumbnail",
    "Élément du cadre logique": "Logframe item",
    "Envoi par morceaux introuvable": "Chunked upload not found",
    # Projets, cadre logique, budget, indicateurs
    "Un projet porte déjà ce code": "A project already has this code",
    "La date de fin doit suivre la date de début": "The end date must follow the start date",
    "Les périodes d'une activité répétée ne se chevauchent pas": (
        "The periods of a repeated activity must not overlap"
    ),
    "La date de fin précède la date de début": "The end date is before the start date",
    "La fin de la période précède son début": "The end of the period is before its start",
    "Indiquez à la fois le début et la fin de la période": (
        "Give both the start and the end of the period"
    ),
    "Les périodes des cibles ne doivent pas se chevaucher": "Target periods must not overlap",
    "Un élément de niveau « {level} » doit avoir un parent de niveau « {parent} »": (
        "An item of level “{level}” must have a parent of level “{parent}”"
    ),
    "Un élément de niveau « {level} » ne peut pas être rattaché à un élément de niveau « {parent} »": (
        "An item of level “{level}” cannot be attached to an item of level “{parent}”"
    ),
    "Seules les activités se placent au chronogramme": "Only activities go on the schedule",
    "Une ligne budgétaire se rattache à une activité ou une sous-activité": (
        "A budget line is attached to an activity or a sub-activity"
    ),
    "{currency} est déjà la devise du projet": "{currency} is already the project's currency",
    "Deux taux pour la même devise et la même date": "Two rates for the same currency and date",
    "Taux de change {currency} → {target} manquant au {date} : ajoutez-le au budget du projet ou "
    "saisissez-le.": (
        "Exchange rate {currency} → {target} missing on {date}: add it to the project budget or "
        "enter it."
    ),
    "Le responsable doit être membre de l'organisation": (
        "The person in charge must be a member of the organisation"
    ),
    "Désagrégations non prévues pour cet indicateur : {keys}": (
        "Disaggregations not planned for this indicator: {keys}"
    ),
    "Cette valeur a déjà été enregistrée": "This value has already been recorded",
    # Documents et extraction par l'IA
    "Ce document a déjà été importé": "This document has already been imported",
    "Fichier trop volumineux (maximum {mb} Mo)": "File too large (maximum {mb} MB)",
    "Fichier trop volumineux": "File too large",
    "Écrivez ou dictez d'abord le déroulement": "Write or dictate how it went first",
    # Documents de preuve lus pour proposer la saisie d'une exécution
    "{count} documents au plus par analyse": "At most {count} documents per analysis",
    "« {name} » ne peut pas être lu : PDF, Word, Excel, texte ou photo d'un document": (
        "“{name}” cannot be read: PDF, Word, Excel, text or a photo of a document"
    ),
    "« {name} » n'a pas pu être lu.": "“{name}” could not be read.",
    "« {name} » est trop long : une partie n'a pas été lue.": (
        "“{name}” is too long: part of it was not read."
    ),
    "Aucun de ces documents n'a pu être lu.": "None of these documents could be read.",
    "La date de fin lue précède la date de début : elle est écartée.": (
        "The end date found is before the start date: it was left out."
    ),
    "Le nombre de personnes handicapées lu dépasse celui des participants : il est écarté.": (
        "The number of people with disabilities found exceeds the number of participants: it was "
        "left out."
    ),
    "{indicator} : la ventilation lue ({dimensions}) ne correspond pas au total, elle est "
    "écartée.": (
        "{indicator}: the breakdown found ({dimensions}) does not match the total, it was left out."
    ),
    # Enregistrements audio des activités
    "Seules les activités ont des enregistrements": "Only activities have recordings",
    "Seule la personne qui a déposé l'enregistrement ou un responsable peut le modifier": (
        "Only the person who uploaded the recording or a manager can change it"
    ),
    "Langue non prise en charge": "Language not supported",
    "Enregistrement trop long (maximum {minutes} minutes)": (
        "Recording too long (maximum {minutes} minutes)"
    ),
    "La transcription n'est pas activée sur ce serveur": (
        "Transcription is not enabled on this server"
    ),
    "La transcription n'est pas activée sur ce serveur.": (
        "Transcription is not enabled on this server."
    ),
    "Transcription déjà en cours": "Transcription already in progress",
    "La transcription n'est pas encore disponible": "The transcript is not available yet",
    "Analyse déjà en cours": "Analysis already in progress",
    "Le compte rendu n'est pas encore prêt": "The minutes are not ready yet",
    "L'audio a été effacé après la validation du compte rendu": (
        "The audio was erased after the minutes were validated"
    ),
    "Confirmez que les personnes enregistrées ont été informées et ont donné leur accord": (
        "Confirm that the people recorded were informed and gave their consent"
    ),
    "Format non reconnu : déposez un enregistrement audio (mp3, m4a, wav, ogg, webm…)": (
        "Unrecognised format: upload an audio recording (mp3, m4a, wav, ogg, webm…)"
    ),
    "Le modèle de transcription n'a pas pu être chargé sur le serveur.": (
        "The transcription model could not be loaded on the server."
    ),
    "Enregistrement illisible : format non reconnu ou fichier abîmé.": (
        "Unreadable recording: unrecognised format or damaged file."
    ),
    "Aucune parole reconnue dans l'enregistrement.": "No speech recognised in the recording.",
    "Fichier manquant": "Missing file",
    "Format non pris en charge : PDF, Word (.docx), Excel (.xlsx), texte ou image (JPEG, PNG)": (
        "Unsupported format: PDF, Word (.docx), Excel (.xlsx), text or image (JPEG, PNG)"
    ),
    "Format non pris en charge : photos (JPEG, PNG, WebP), audio, vidéo ou documents (PDF, Word, "
    "Excel, texte)": (
        "Unsupported format: photos (JPEG, PNG, WebP), audio, video or documents (PDF, Word, "
        "Excel, text)"
    ),
    "PDF illisible": "Unreadable PDF",
    "Image illisible": "Unreadable image",
    "Document Word illisible": "Unreadable Word document",
    "Classeur Excel illisible": "Unreadable Excel workbook",
    "Encodage du texte non reconnu": "Unrecognised text encoding",
    "Aucun texte trouvé dans ce document.": "No text found in this document.",
    "Image trop grande (plus de {count} millions de pixels)": (
        "Image too large (more than {count} million pixels)"
    ),
    "Aucun texte lisible sur les pages scannées.": "No readable text on the scanned pages.",
    "Reconnaissance du texte impossible : {error}": "Text recognition failed: {error}",
    "Pages peu lisibles, à vérifier : {pages}.": "Pages hard to read, to be checked: {pages}.",
    "Seules les {limit} premières pages scannées sont lues.": (
        "Only the first {limit} scanned pages are read."
    ),
    "Importez d'abord au moins un document lisible": "First import at least one readable document",
    "Une extraction est déjà en cours pour ce projet": (
        "An extraction is already running for this project"
    ),
    "Ces documents ont déjà été extraits : la proposition est conservée sur la page. "
    "Importez un nouveau document pour relancer une extraction": (
        "These documents have already been extracted: the proposal is kept on the page. "
        "Import a new document to run another extraction"
    ),
    "Aucun document lisible n'a été importé pour ce projet.": (
        "No readable document has been imported for this project."
    ),
    "Les documents sont trop volumineux pour une seule extraction ({chars} caractères, maximum "
    "{limit}). Retirez les annexes non utiles puis relancez.": (
        "The documents are too large for a single extraction ({chars} characters, maximum "
        "{limit}). Remove unnecessary annexes and try again."
    ),
    "Cette proposition a déjà été traitée": "This proposal has already been processed",
    "Deux éléments portent la même référence": "Two items have the same reference",
    "Cycle dans le cadre logique autour de « {ref} »": "Cycle in the logframe around “{ref}”",
    "« {ref} » n'a pas de parent retenu": "“{ref}” has no kept parent",
    "Le parent de « {ref} » n'est pas retenu : retenez-le aussi ou écartez cet élément": (
        "The parent of “{ref}” is not kept: keep it too or discard this item"
    ),
    "« {ref} » est rattaché à un niveau incohérent": "“{ref}” is attached to an inconsistent level",
    "L'indicateur « {name} » vise un élément non retenu": (
        "Indicator “{name}” targets an item that is not kept"
    ),
    "La ligne « {label} » vise une activité non retenue": (
        "Line “{label}” targets an activity that is not kept"
    ),
    "La ligne « {label} » contient une valeur négative": "Line “{label}” contains a negative value",
    # IA
    "Clé API Anthropic absente : renseignez ANTHROPIC_API_KEY dans le fichier .env du serveur, "
    "puis redémarrez l'API et le worker.": (
        "Anthropic API key missing: set ANTHROPIC_API_KEY in the server's .env file, then restart "
        "the API and the worker."
    ),
    "Clé API Anthropic absente ou invalide.": "Anthropic API key missing or invalid.",
    "Limite de requêtes atteinte. Réessayez dans quelques minutes.": (
        "Rate limit reached. Try again in a few minutes."
    ),
    "Requête refusée par l'API : {message}": "Request refused by the API: {message}",
    "Erreur de l'assistant Trasséo ({code}). Réessayez plus tard.": (
        "Trasséo assistant error ({code}). Try again later."
    ),
    "Assistant Trasséo injoignable. Vérifiez la connexion réseau.": (
        "Trasséo assistant unreachable. Check the network connection."
    ),
    "Le modèle a refusé de traiter ce document.": "The model refused to process this document.",
    "La réponse du modèle a été tronquée : le document est trop volumineux.": (
        "The model's answer was cut off: the document is too large."
    ),
    "Le modèle n'a pas renvoyé de réponse structurée exploitable.": (
        "The model did not return a usable structured answer."
    ),
    "Service d'embeddings indisponible : {error}": "Embeddings service unavailable: {error}",
    "Le plafond mensuel de dépenses de l'assistant Trasséo de l'organisation ({cap} USD) est "
    "atteint.": (
        "The organisation's monthly Trasséo assistant spending cap ({cap} USD) has been reached."
    ),
    "Tâche interrompue (délai dépassé ou arrêt du serveur). Relancez-la.": (
        "Task interrupted (timeout or server shutdown). Start it again."
    ),
    "Tâche jamais démarrée (service des tâches arrêté). Relancez-la.": (
        "Task never started (task service stopped). Start it again."
    ),
    "Service des tâches indisponible : réessayez dans quelques minutes.": (
        "Task service unavailable: try again in a few minutes."
    ),
    "Erreur inattendue du serveur.": "Unexpected server error.",
    # Rédaction, TdR, rapports : circuit de validation
    "Ce document a déjà été soumis": "This document has already been submitted",
    "Réservé au chargé MEAL": "Reserved for the MEAL officer",
    "Seuls les rapports soumis peuvent être vérifiés": "Only submitted reports can be checked",
    "Ce rapport a déjà été vérifié": "This report has already been checked",
    "Seuls les rapports approuvés peuvent être envoyés": "Only approved reports can be sent",
    "Ce rapport n'a pas encore été envoyé au bailleur": "This report has not been sent to the donor yet",
    "La revue technique MEAL doit être faite avant l'approbation": "The MEAL technical review must be done before approval",
    "120 échéances au plus": "120 deadlines at most",
    "Deux échéances pour la même période": "Two deadlines for the same period",
    "La date limite doit suivre le début de la période": "The due date must come after the start of the period",
    "Seuls les documents soumis peuvent être approuvés": "Only submitted documents can be approved",
    "Seuls les documents soumis peuvent être renvoyés": "Only submitted documents can be returned",
    "Seuls les documents approuvés peuvent être rouverts": "Only approved documents can be reopened",
    "Expliquez ce qui doit être revu": "Explain what needs to be reviewed",
    "Action introuvable": "Action not found",
    "Ce rapport a déjà été soumis": "This report has already been submitted",
    "Seuls les rapports soumis peuvent être approuvés": "Only submitted reports can be approved",
    "Seuls les rapports soumis peuvent être renvoyés": "Only submitted reports can be returned",
    "Seuls les rapports approuvés peuvent être rouverts": "Only approved reports can be reopened",
    "Seuls les rapports en brouillon peuvent être modifiés": "Only draft reports can be edited",
    "Ce rapport est soumis ou approuvé : repassez-le en brouillon d'abord": (
        "This report is submitted or approved: set it back to draft first"
    ),
    "Ce rapport est soumis ou approuvé : repassez-le en brouillon d'abord.": (
        "This report is submitted or approved: set it back to draft first."
    ),
    "Cette activité a déjà des TdR": "This activity already has ToR",
    "Ces TdR ont déjà été soumis": "These ToR have already been submitted",
    "Seuls les TdR en brouillon peuvent être modifiés": "Only draft ToR can be edited",
    "Seuls les TdR soumis peuvent être approuvés": "Only submitted ToR can be approved",
    "Seuls les TdR soumis peuvent être renvoyés": "Only submitted ToR can be returned",
    "Seuls les TdR approuvés peuvent être rouverts": "Only approved ToR can be reopened",
    "Ces TdR sont soumis ou approuvés : repassez-les en brouillon d'abord": (
        "These ToR are submitted or approved: set them back to draft first"
    ),
    "Ces TdR sont soumis ou approuvés : repassez-les en brouillon d'abord.": (
        "These ToR are submitted or approved: set them back to draft first."
    ),
    "Les TdR se rédigent pour une activité ou une sous-activité": (
        "ToR are written for an activity or a sub-activity"
    ),
    "Brouillon introuvable": "Draft not found",
    "Section introuvable": "Section not found",
    "Ce brouillon est archivé : rouvrez-le pour le modifier": (
        "This draft is archived: reopen it to edit it"
    ),
    "Le brouillon a été supprimé.": "The draft has been deleted.",
    "La section a été supprimée.": "The section has been deleted.",
    "Le texte est vide": "The text is empty",
    "Aucune proposition en attente pour cette section": "No pending proposal for this section",
    "Deux sections ont la même clé": "Two sections have the same key",
    # Exécutions, pièces, envois
    "Seule une activité peut être exécutée": "Only an activity can be carried out",
    "Cette saisie a déjà été envoyée": "This entry has already been sent",
    "Cette pièce a déjà été envoyée": "This attachment has already been sent",
    "Les personnes handicapées sont comptées parmi les participants": (
        "People with disabilities are counted among the participants"
    ),
    "Seul un responsable peut décider du floutage des visages": (
        "Only a manager can decide on face blurring"
    ),
    "Sans consentement des personnes photographiées, les visages restent floutés": (
        "Without the consent of the people photographed, faces stay blurred"
    ),
    "Nombre maximal de liens atteint pour cette exécution (50)": (
        "Maximum number of links reached for this execution (50)"
    ),
    "Ce lien est déjà enregistré": "This link is already recorded",
    "Seul le responsable de l'activité peut valider son rapport": (
        "Only the person responsible for the activity can validate its report"
    ),
    "Transmettez d'abord le rapport d'activité": "Submit the activity report first",
    "Seul le responsable de l'activité ou un planificateur peut rédiger ce rapport": (
        "Only the person responsible for the activity or a planner can write this report"
    ),
    "Donnez la liste des documents attendus, même vide": (
        "Give the list of expected documents, even if empty"
    ),
    "Seul l'auteur ou un responsable peut retirer ce lien": (
        "Only the author or a manager can remove this link"
    ),
    "Adresse web invalide : elle doit commencer par https://": (
        "Invalid web address: it must start with https://"
    ),
    "Seul l'auteur ou un responsable peut retirer cette pièce": (
        "Only the author or a manager can remove this attachment"
    ),
    "Photo avec visages : l'original est réservé aux responsables": (
        "Photo with faces: the original is reserved for managers"
    ),
    "En-tête Content-Range attendu : bytes début-fin/total": (
        "Content-Range header expected: bytes start-end/total"
    ),
    "Content-Range incohérent": "Inconsistent Content-Range",
    "Morceau trop gros": "Chunk too large",
    "Morceau attendu à partir de l'octet {have}": "Chunk expected from byte {have}",
    "Taille du morceau différente du Content-Range": "Chunk size differs from the Content-Range",
    "Ce n'est pas un JPEG": "This is not a JPEG",
    "Ce n'est pas un PNG": "This is not a PNG",
    "Ce n'est pas un WebP": "This is not a WebP",
    # Formulaires
    "Des réponses ont déjà été reçues : les questions ne peuvent plus changer. Dupliquez le "
    "formulaire pour en créer une nouvelle version.": (
        "Responses have already been received: the questions can no longer change. Duplicate the "
        "form to create a new version."
    ),
    "Ce formulaire a des réponses : seul un responsable peut le supprimer": (
        "This form has responses: only a manager can delete it"
    ),
    "Ce formulaire n'accepte pas de réponses (brouillon ou clos)": (
        "This form does not accept responses (draft or closed)"
    ),
    "Deux questions ont la même clé": "Two questions have the same key",
    "« {label} » : au moins deux choix": "“{label}”: at least two choices",
    "« {label} » : choix en double": "“{label}”: duplicate choice",
    "« {label} » : réponse trop longue": "“{label}”: answer too long",
    "« {label} » : un nombre est attendu": "“{label}”: a number is expected",
    "« {label} » : un nombre entier est attendu": "“{label}”: a whole number is expected",
    "« {label} » : oui ou non attendu": "“{label}”: yes or no expected",
    "« {label} » : date attendue (AAAA-MM-JJ)": "“{label}”: date expected (YYYY-MM-DD)",
    "« {label} » : choix inconnu": "“{label}”: unknown choice",
    "« {label} » : réponse obligatoire": "“{label}”: answer required",
    "Questions inconnues : {keys}": "Unknown questions: {keys}",
    # Redevabilité, SMS
    "Vous ne traitez pas ce retour": "You are not handling this feedback",
    "Échanges réservés à qui traite ce retour": (
        "Messages are reserved for whoever handles this feedback"
    ),
    "Indiquez la réponse apportée avant de clore ce retour": (
        "Give the response provided before closing this feedback"
    ),
    "La réponse précède la réception": "The response is before the reception",
    "Identifiant de saisie déjà utilisé": "Entry identifier already used",
    "Référence déjà utilisée, réessayez": "Reference already used, try again",
    "Retour anonyme : aucun numéro à contacter": "Anonymous feedback: no number to contact",
    "Aucun numéro de téléphone valide pour ce retour (ex. +243990000000)": (
        "No valid phone number for this feedback (e.g. +243990000000)"
    ),
    "Disponible en mode simulé seulement": "Available in simulated mode only",
    "Retour introuvable": "Feedback not found",
    # Demandes de services (site public)
    "Demande introuvable": "Request not found",
    "Acceptez que vos coordonnées servent à vous répondre.": (
        "Please agree that your contact details are used to reply to you."
    ),
    "Trop de demandes envoyées. Réessayez plus tard ou écrivez-nous par e-mail.": (
        "Too many requests sent. Try again later or email us."
    ),
    "JSON invalide": "Invalid JSON",
    "Jeton de vérification incorrect": "Incorrect verification token",
    "Signature incorrecte": "Incorrect signature",
    "Twilio est injoignable, réessayez plus tard": "Twilio is unreachable, try again later",
    "Africa's Talking est injoignable, réessayez plus tard": (
        "Africa's Talking is unreachable, try again later"
    ),
    "WhatsApp (Meta) est injoignable, réessayez plus tard": (
        "WhatsApp (Meta) is unreachable, try again later"
    ),
    "Twilio a refusé l'envoi : {error}": "Twilio refused to send: {error}",
    "Africa's Talking a refusé l'envoi : {error}": "Africa's Talking refused to send: {error}",
    "WhatsApp (Meta) a refusé l'envoi : {error}": "WhatsApp (Meta) refused to send: {error}",
    "Champ « {key} » absent de la requête du prestataire": (
        "Field “{key}” missing from the provider's request"
    ),
    "Prestataire SMS inconnu : {name}": "Unknown SMS provider: {name}",
    "Prestataire WhatsApp inconnu : {name}": "Unknown WhatsApp provider: {name}",
    "Twilio n'est pas configuré : TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN et SMS_SENDER": (
        "Twilio is not configured: TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and SMS_SENDER"
    ),
    "Africa's Talking n'est pas configuré : AFRICASTALKING_USERNAME et AFRICASTALKING_API_KEY": (
        "Africa's Talking is not configured: AFRICASTALKING_USERNAME and AFRICASTALKING_API_KEY"
    ),
    "WhatsApp par Twilio n'est pas configuré : TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN et "
    "TWILIO_WHATSAPP_SENDER": (
        "WhatsApp via Twilio is not configured: TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and "
        "TWILIO_WHATSAPP_SENDER"
    ),
    "WhatsApp (Meta) n'est pas configuré : META_WHATSAPP_TOKEN et META_WHATSAPP_PHONE_NUMBER_ID": (
        "WhatsApp (Meta) is not configured: META_WHATSAPP_TOKEN and META_WHATSAPP_PHONE_NUMBER_ID"
    ),
    # Abonnements et paiements
    "Formule inconnue": "Unknown plan",
    "Option inconnue": "Unknown add-on",
    "Pack de crédits inconnu": "Unknown credit pack",
    "Paiement introuvable": "Payment not found",
    "Aucun abonnement en cours à résilier": "No current subscription to cancel",
    "Ce paiement n'est plus en attente": "This payment is no longer pending",
    "Seul un paiement encaissé se rembourse": "Only a collected payment can be refunded",
    "Aucun reçu : paiement non encaissé": "No receipt: payment not collected",
    "Cette fonction fait partie de l'option « {name} ». Ajoutez-la depuis la page Abonnement.": (
        "This feature is part of the “{name}” add-on. Add it from the Subscription page."
    ),
    "Cette fonction est disponible à partir de la formule {name}. Changez de formule depuis la "
    "page Abonnement.": (
        "This feature is available from the {name} plan. Change plans from the Subscription page."
    ),
    "supérieure": "higher",
    "Équipe": "Team",
    "Solo": "Solo",
    "Institution": "Institution",
    "Rédaction de projets": "Project drafting",
    "L'abonnement de cet espace a expiré : vos données restent consultables, renouvelez-le depuis "
    "la page Abonnement pour continuer.": (
        "This workspace's subscription has expired: your data can still be viewed; renew it from "
        "the Subscription page to continue."
    ),
    "Votre formule permet {limit} projets. Passez à une formule supérieure pour en créer "
    "davantage.": ("Your plan allows {limit} projects. Upgrade to a higher plan to create more."),
    "Votre formule permet {limit} membres. Passez à une formule supérieure pour en ajouter "
    "davantage.": ("Your plan allows {limit} members. Upgrade to a higher plan to add more."),
    "L'assistant Trasséo est désactivé pour cet espace (page Données personnelles) : aucun texte "
    "n'est envoyé aux fournisseurs d'IA.": (
        "The Trasséo assistant is turned off for this workspace (Personal data page): no text is "
        "sent to AI providers."
    ),
    "L'abonnement de cet espace a expiré : renouvelez-le depuis la page Abonnement pour utiliser "
    "l'assistant Trasséo.": (
        "This workspace's subscription has expired: renew it from the Subscription page to use "
        "the Trasséo assistant."
    ),
    "L'option « {name} » n'est pas active pour cet espace : ajoutez-la depuis la page Abonnement.": (
        "The “{name}” add-on is not active for this workspace: add it from the Subscription page."
    ),
    "Les {included} crédits du mois de l'option « {name} » sont utilisés : ils se renouvellent le "
    "1er du mois.": (
        "This month's {included} credits for the “{name}” add-on are used up: they renew on the "
        "1st of the month."
    ),
    "Plus de crédits disponibles : achetez un pack depuis la page Abonnement.": (
        "No credits left: buy a pack from the Subscription page."
    ),
    "L'extraction du cadre logique demande {cost} crédits : achetez un pack depuis la page "
    "Abonnement.": "A logframe extraction needs {cost} credits: buy a pack from the Subscription page.",
    "L'extraction du cadre logique demande {cost} crédits et il en reste {left} ce mois : ils se "
    "renouvellent le 1er du mois, ou passez à une formule supérieure depuis la page Abonnement.": (
        "A logframe extraction needs {cost} credits and {left} are left this month: they renew on "
        "the 1st of the month, or upgrade from the Subscription page."
    ),
    "Les {quota} crédits Trasséo du mois sont utilisés : ils se renouvellent le 1er du mois.": (
        "This month's {quota} Trasséo credits are used up: they renew on the 1st of the month."
    ),
    "Les {allowed} appels à l'assistant Trasséo du mois sont utilisés : ils se renouvellent le 1er du mois.": (
        "This month's {allowed} Trasséo assistant requests are used up: they renew on the 1st of "
        "the month."
    ),
    "Pendant le lancement, toutes les formules sont gratuites : aucun paiement n'est demandé.": (
        "During the launch, every plan is free: no payment is requested."
    ),
    "Les {quota} crédits Trasséo du mois sont utilisés : ils se renouvellent le 1er du mois, ou passez "
    "à une formule supérieure depuis la page Abonnement.": (
        "This month's {quota} Trasséo credits are used up: they renew on the 1st of the month, or "
        "upgrade from the Subscription page."
    ),
    "Les {allowed} appels à l'assistant Trasséo compris ce mois dans votre formule sont "
    "utilisés : ils se renouvellent le 1er du mois, ou passez à une formule supérieure depuis la "
    "page Abonnement.": (
        "The {allowed} Trasséo assistant requests included this month in your plan are used up: "
        "they renew on the 1st of the month, or upgrade from the Subscription page."
    ),
    "Cette formule est limitée à {limit} membre(s) : retirez d'abord des membres de l'espace.": (
        "This plan is limited to {limit} member(s): first remove members from the workspace."
    ),
    "Cette formule est limitée à {limit} membre(s) et l'espace en compte {members}.": (
        "This plan is limited to {limit} member(s) and the workspace has {members}."
    ),
    "Une option se paie au mois ou à l'année": "An add-on is paid monthly or yearly",
    "Cette option n'est pas encore en vente : son prix reste à fixer": (
        "This add-on is not on sale yet: its price is still to be set"
    ),
    "L'abonnement de cet espace a expiré : renouvelez-le avant d'ajouter une option.": (
        "This workspace's subscription has expired: renew it before adding an add-on."
    ),
    "Cette option n'est pas en cours": "This add-on is not current",
    # Messagerie : WhatsApp par défaut, SMS, e-mail
    "WhatsApp (Meta) a refusé la demande : {detail}": "WhatsApp (Meta) rejected the request: {detail}",
    "WhatsApp (Meta) n'est pas configuré : WHATSAPP_TOKEN et WHATSAPP_PHONE_NUMBER_ID": "WhatsApp (Meta) is not configured: WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID",
    "WHATSAPP_BUSINESS_ACCOUNT_ID manquant : impossible de lister les modèles": "WHATSAPP_BUSINESS_ACCOUNT_ID missing: templates cannot be listed",
    "WHATSAPP_APP_SECRET manquant : les notifications de Meta ne peuvent pas être vérifiées": "WHATSAPP_APP_SECRET missing: Meta notifications cannot be verified",
    "La personne a demandé à ne plus recevoir de messages WhatsApp (STOP)": "The person asked to stop receiving WhatsApp messages (STOP)",
    "Hors de la fenêtre de 24 h de WhatsApp": "Outside WhatsApp's 24-hour window",
    "Hors de la fenêtre de 24 h de WhatsApp : définissez le modèle de relance dans le back-office (Messagerie)": "Outside WhatsApp's 24-hour window: set the follow-up template in the back office (Messaging)",
    "Hors de la fenêtre de 24 h de WhatsApp et sans accord enregistré de la personne": "Outside WhatsApp's 24-hour window and no recorded consent from the person",
    "Numéro de téléphone invalide : indiquez-le avec l'indicatif du pays (ex. +243990000000)": "Invalid phone number: include the country code (e.g. +243990000000)",
    "Indiquez d'abord votre numéro de téléphone": "Enter your phone number first",
    "Nom de modèle invalide : minuscules, chiffres et tirets bas seulement": "Invalid template name: lowercase letters, digits and underscores only",
    "SMTP_HOST n'est pas renseigné": "SMTP_HOST is not set",
    "Numéro de téléphone invalide (ex. +243990000000)": "Invalid phone number (e.g. +243990000000)",
    "Mois invalide : écrivez-le sous la forme AAAA-MM": "Invalid month: write it as YYYY-MM",
    "Type de logo inconnu (bailleur ou partenaire)": "Unknown logo type (donor or partner)",
    "Un projet compte au plus {count} logos": "A project has at most {count} logos",
    "Logo introuvable": "Logo not found",
    # Connexion unique par l'annuaire de l'organisation (C12).
    "L'émetteur doit commencer par https://": "The issuer must start with https://",
    "Configuration introuvable": "Configuration not found",
    "Domaine invalide ou messagerie publique (gmail.com, outlook.com…) : indiquez le domaine "
    "de votre organisation": "Invalid domain or public email service (gmail.com, outlook.com…): "
    "enter your organisation's domain",
    "Ce domaine est déjà relié à l'annuaire d'une autre organisation": (
        "This domain is already linked to another organisation's directory"
    ),
    "Pour activer la connexion unique : émetteur, identifiant, secret et au moins un domaine "
    "vérifié": "To enable single sign-on: issuer, client ID, secret and at least one verified "
    "domain",
    "Votre organisation demande la connexion par son annuaire : utilisez « Continuer avec "
    "l'annuaire de mon organisation ».": "Your organisation requires sign-in through its "
    "directory: use “Continue with my organisation's directory”.",
    # Mobile money en ligne (C9).
    "Le service de paiement ne répond pas : réessayez plus tard": (
        "The payment service is not responding: try again later"
    ),
    "Paiement refusé par l'opérateur : vérifiez le numéro et l'opérateur choisis": (
        "Payment refused by the operator: check the number and operator chosen"
    ),
    "Opérateur inconnu : M-Pesa, Airtel Money ou Orange Money": (
        "Unknown operator: M-Pesa, Airtel Money or Orange Money"
    ),
    "Une étude de cas ne peut être publiée qu'avec l'accord écrit de l'organisation.": (
        "A case study can only be published with the organisation's written consent."
    ),
    "Saisissez le titre et au moins un résultat avant de publier.": (
        "Enter the title and at least one result before publishing."
    ),
}

# Documents produits (TdR, rapports, exports, reçus), e-mails et SMS.
TEXTS: dict[str, str] = {
    "Plan de suivi-évaluation": "Monitoring and evaluation plan",
    "Objectifs du suivi-évaluation": "Monitoring and evaluation objectives",
    "Approche et méthodes de collecte": "Approach and data collection methods",
    "Qualité des données": "Data quality",
    "Redevabilité et retours des communautés": "Accountability and community feedback",
    "Apprentissage et utilisation des résultats": "Learning and use of findings",
    "Éthique et protection des données": "Ethics and data protection",
    "Indicateurs et collecte des données": "Indicators and data collection",
    "Calendrier du suivi-évaluation": "Monitoring and evaluation calendar",
    "Chargé·e de suivi-évaluation": "MEAL officer",
    "Chef·fe de projet": "Project manager",
    "Évaluateur·rice externe": "External evaluator",
    "Équipe du projet": "Project team",
    "Début et fin de projet": "Start and end of project",
    "Mensuelle": "Monthly",
    "Trimestrielle": "Quarterly",
    "Semestrielle": "Every six months",
    "Enquête de référence et enquête finale auprès d'un échantillon de ménages": "Baseline and endline surveys with a sample of households",
    "Enquête de suivi et entretiens auprès des participants": "Follow-up survey and interviews with participants",
    "Comptage à partir des fiches de présence et rapports d'activité": "Count from attendance sheets and activity reports",
    "Fiches de présence et rapports d'activité": "Attendance sheets and activity reports",
    "Étude de référence (situation de départ des indicateurs)": "Baseline study (starting values of the indicators)",
    "Revue trimestrielle du suivi n° {number}": "Quarterly monitoring review no. {number}",
    "Contrôle de la qualité des données": "Data quality check",
    "Évaluation à mi-parcours": "Mid-term evaluation",
    "Atelier d'apprentissage après l'évaluation à mi-parcours": "Learning workshop after the mid-term evaluation",
    "Enquête finale (indicateurs d'effet et d'impact)": "Endline survey (outcome and impact indicators)",
    "Évaluation finale": "Final evaluation",
    "Atelier de capitalisation et leçons apprises": "Lessons learned and capitalisation workshop",
    "Vérification de la réalisation : {title}": "Completion check: {title}",
    "Vérification de la réalisation : {title} (occurrence {number}/{count})": (
        "Completion check: {title} (occurrence {number}/{count})"
    ),
    "Rapport mensuel au bailleur": "Monthly report to the donor",
    "Rapport trimestriel au bailleur": "Quarterly report to the donor",
    "Rapport annuel au bailleur": "Annual report to the donor",
    "et": "and",
    "une ligne verte": "a toll-free hotline",
    "une boîte à suggestions": "a suggestion box",
    "les réunions communautaires": "community meetings",
    "les visites de terrain": "field visits",
    "les SMS": "SMS",
    "l'e-mail": "e-mail",
    "d'autres canaux": "other channels",
    "Les {count} indicateurs sont suivis avec les méthodes suivantes : {methods}.": "The {count} indicators are tracked with the following methods: {methods}.",
    "Principales sources de vérification : {sources}.": "Main means of verification: {sources}.",
    "Fréquences de collecte : {frequencies}.": "Collection frequencies: {frequencies}.",
    "{forms} formulaire(s) de collecte numérique sont prêts dans Trasséo, utilisables hors ligne sur le terrain.": "{forms} digital data collection form(s) are ready in Trasséo and can be used offline in the field.",
    "Les formulaires de collecte numérique sont à créer dans Trasséo (utilisables hors ligne sur le terrain).": "Digital data collection forms are still to be created in Trasséo (they can be used offline in the field).",
    "Les données sont ventilées par {items}.": "Data are disaggregated by {items}.",
    "{quality} contrôle(s) de la qualité des données sont prévus au calendrier, en plus des {reviews} revues trimestrielles. Chaque valeur d'indicateur est vérifiée par une seconde personne avant validation ; les réponses aux formulaires sont revues (validées ou rejetées) et les doublons probables signalés. Une fois un rapport approuvé, les valeurs de sa période sont verrouillées. Les écarts entre la valeur attendue à date et la valeur réalisée sont analysés lors des revues.": "{quality} data quality check(s) are scheduled, in addition to the {reviews} quarterly reviews. Each indicator value is checked by a second person before approval; form responses are reviewed (approved or rejected) and likely duplicates are flagged. Once a report is approved, the values for its period are locked. Gaps between the value expected to date and the actual value are analysed during the reviews.",
    "Les retours des communautés passent par {channels}. Chaque plainte ou suggestion est enregistrée dans Trasséo, traitée, suivie jusqu'à sa clôture et donne lieu à une réponse ; les tendances sont présentées lors des revues trimestrielles. Les résultats du suivi sont restitués aux communautés et aux autorités locales{zones}.": "Community feedback comes through {channels}. Each complaint or suggestion is recorded in Trasséo, handled, followed up until it is closed and answered; trends are presented at the quarterly reviews. Monitoring results are shared back with communities and local authorities{zones}.",
    "une ligne verte, une boîte à suggestions et les réunions communautaires (à confirmer)": "a toll-free hotline, a suggestion box and community meetings (to be confirmed)",
    "Les résultats du suivi sont discutés avec l'équipe lors des {reviews} revues trimestrielles. {learning} atelier(s) d'apprentissage sont prévus, après {evaluations}. Les leçons apprises sont consignées dans Trasséo et servent à ajuster les activités, à préparer les rapports au bailleur et à concevoir les projets suivants.": "Monitoring results are discussed with the team at the {reviews} quarterly reviews. {learning} learning workshop(s) are planned, after {evaluations}. Lessons learned are recorded in Trasséo and used to adjust activities, prepare donor reports and design future projects.",
    "les évaluations": "the evaluations",
    "Chef·fe de projet : pilote le plan, valide les rapports et décide des ajustements.": "Project manager: leads the plan, approves reports and decides on adjustments.",
    "Chargé·e de suivi-évaluation : tient le plan, organise la collecte, contrôle la qualité des données et prépare les revues.": "M&E officer: maintains the plan, organises data collection, checks data quality and prepares the reviews.",
    "Responsables d'activité{names} : saisissent l'avancement et les exécutions, avec leurs pièces justificatives.": "Activity leads{names}: record progress and executions, with supporting evidence.",
    "Agents de terrain : collectent les données avec les formulaires.": "Field staff: collect data with the forms.",
    "Évaluateur·rice externe : conduit les évaluations prévues au calendrier.": "External evaluator: conducts the evaluations in the calendar.",
    "La collecte respecte le consentement éclairé des personnes et le principe « ne pas nuire ». Seules les données nécessaires sont collectées ; les listes de présence sont codées (sans noms) et les informations personnelles sont masquées dans Trasséo, toute consultation étant tracée. Les photos sont partagées sans données de localisation et avec l'accord des personnes. Les données sont conservées selon la politique de conservation de l'organisation, puis supprimées.": "Data collection respects people's informed consent and the do-no-harm principle. Only necessary data are collected; attendance lists are coded (no names) and personal information is masked in Trasséo, with every access logged. Photos are shared without location data and with people's agreement. Data are kept according to the organisation's retention policy, then deleted.",
    "Code": "Code",
    "Outils": "Tools",
    "Ventilations": "Disaggregations",
    "Calendrier": "Calendar",
    "Parties rédigées": "Written parts",
    "Partie": "Part",
    "Texte": "Text",
    "Suivre l'avancement des {count} indicateurs du cadre logique et des {activities} activités planifiées, rendre compte au bailleur et aux communautés, et tirer les leçons utiles aux décisions du projet.": "Track progress on the {count} logframe indicators and the {activities} planned activities, report to the donor and to communities, and draw lessons that inform project decisions.",
    "Moment de suivi": "Monitoring milestone",
    "Étude de référence": "Baseline study",
    "Collecte": "Data collection",
    "Vérification d'activité": "Activity check",
    "Évaluation": "Evaluation",
    "Apprentissage": "Learning",
    "Référence → cible": "Baseline → target",
    "Source de vérification": "Means of verification",
    "Méthode de collecte": "Collection method",
    "Responsable": "Responsible",
    "Étape": "Step",
    "Validé": "Approved",
    "Validé le": "Approved on",
    "Aucun": "None",
    "la proposition du plan de suivi-évaluation": "the monitoring and evaluation plan proposal",
    "la transcription de l'enregistrement": "the recording transcription",
    "l'analyse de l'enregistrement": "the recording analysis",
    "Tableau de bord de l'organisation": "Organisation dashboard",
    "Année": "Year",
    "Toutes": "All",
    "Mois": "Month",
    "Tous": "All",
    "Zone": "Zone",
    "Bénéficiaires": "Beneficiaries",
    "Projets": "Projects",
    "Projets actifs": "Active projects",
    "Activités réalisées": "Activities carried out",
    "Activités terminées": "Activities completed",
    "Participations": "Participations",
    "Personnes uniques (listes de présence)": "Unique people (attendance lists)",
    "Femmes": "Women",
    "Hommes": "Men",
    "Filles": "Girls",
    "Garçons": "Boys",
    "Personnes handicapées": "People with disabilities",
    "Dépenses": "Expenses",
    "Par mois": "By month",
    "Par lieu": "By place",
    "Par zone": "By zone",
    "Par projet": "By project",
    "Activités": "Activities",
    "Indicateurs en retard ou à surveiller": "Indicators late or to watch",
    "Indicateur": "Indicator",
    "Jeton": "Token",
    "Indicateurs communs": "Common indicators",
    "Calcul": "Calculation",
    "Somme des projets": "Sum of projects",
    "Pourcentage recalculé": "Pooled percentage",
    "Sans total": "No total",
    "Clé d'accès": "Passkey",
    "Voici votre code pour vous connecter à {app} :": "Here is your code to sign in to {app}:",
    "Voici votre code de vérification {app} :": "Here is your {app} verification code:",
    "{app} : votre code de vérification {code}": "{app}: your verification code {code}",
    "Bonjour {name},\n\n{intro}\n\n{code}\n\nIl est valable {minutes} minutes et ne sert qu'une fois. Ne le communiquez à personne : l'équipe de {app} ne vous le demandera jamais.\n\nSi vous n'êtes pas à l'origine de cette demande, changez votre mot de passe dès que possible : quelqu'un d'autre le connaît.": (
        "Hello {name},\n\n{intro}\n\n{code}\n\nIt is valid for {minutes} minutes and works only once. Do not share it with anyone: the {app} team will never ask you for it.\n\nIf you did not request it, change your password as soon as possible: someone else knows it."
    ),
    # Comptes et e-mails
    "{app} : confirmez votre adresse e-mail": ("{app}: confirm your email address"),
    "Bonjour {name},\n\nMerci d'avoir créé votre compte {app}. Pour l'activer, confirmez votre adresse e-mail en ouvrant ce lien (valable {hours} heures) :\n{link}\n\nTant que l'adresse n'est pas confirmée, la connexion reste fermée.\n\nSi vous n'avez pas créé de compte, ignorez ce message.\n\nL'équipe {app}": (
        "Hello {name},\n\nThank you for creating your {app} account. To activate it, confirm your email address by opening this link (valid for {hours} hours):\n{link}\n\nUntil the address is confirmed, sign-in stays closed.\n\nIf you did not create an account, ignore this message.\n\nThe {app} team"
    ),
    "Votre journée et vos activités : {link}\n\nVous recevez ce message parce que le planning par e-mail est activé dans Mon compte (Notifications).": (
        "Your day and your activities: {link}\n\nYou receive this message because the planning email is turned on in My account (Notifications)."
    ),
    "dates à fixer": ("dates to be set"),
    " (en cours)": (" (in progress)"),
    "{app} : votre planning de la semaine du {day} ({org})": (
        "{app}: your plan for the week of {day} ({org})"
    ),
    "Bonjour {name},\n\n{app} vous propose votre planning de la semaine du {start} au {end} dans l'espace {org}.": (
        "Hello {name},\n\n{app} suggests your plan for the week from {start} to {end} in the {org} workspace."
    ),
    "Cette semaine :": ("This week:"),
    "{app} : votre planning du mois ({org})": ("{app}: your plan for the month ({org})"),
    "Bonjour {name},\n\n{app} vous propose votre planning du mois, du {start} au {end}, dans l'espace {org}.": (
        "Hello {name},\n\n{app} suggests your plan for the month, from {start} to {end}, in the {org} workspace."
    ),
    "Ce mois-ci :": ("This month:"),
    "Bonjour {name},\n\n{app} vous propose un planning pour le projet {project} (espace {org}), retenu par l'équipe. Vous êtes responsable de ces activités :": (
        "Hello {name},\n\n{app} suggested a plan for the project {project} ({org} workspace), and the team kept it. You are responsible for these activities:"
    ),
    "Si une date ou une attribution ne vous convient pas, parlez-en au chef de projet.": (
        "If a date or an assignment does not suit you, talk to the project manager."
    ),
    "{app} : vos activités planifiées ({project})": ("{app}: your planned activities ({project})"),
    "En retard, à terminer :": ("Overdue, to finish:"),
    "Votre compte vient d'être créé. Connectez-vous avec cette adresse ({email}) et le mot de passe provisoire que votre administrateur vous a communiqué : il vous sera demandé d'en choisir un nouveau.": (
        "Your account has just been created. Sign in with this address ({email}) and the temporary password your administrator gave you: you will be asked to choose a new one."
    ),
    "Connectez-vous avec votre compte habituel ({email}) : le nouvel espace apparaît dans la liste de vos espaces.": (
        "Sign in with your usual account ({email}): the new workspace appears in your list of workspaces."
    ),
    " par {inviter}": (" by {inviter}"),
    "Bonjour {name},\n\nVous êtes invité(e){by} à rejoindre l'espace {org} sur {app}, avec le rôle « {role} ». {app} sert à suivre les projets de l'équipe : activités à réaliser, indicateurs, retours des communautés et rapports.\n\nPour activer votre compte, choisissez votre mot de passe avec ce lien (valable {days} jours, une seule fois) :\n{link}\n\nVotre identifiant de connexion est cette adresse : {email}\n\nSi vous ne vous attendiez pas à ce message, ignorez-le.\n\nL'équipe {app}": (
        "Hello {name},\n\nYou have been invited{by} to join the {org} workspace on {app}, with the role “{role}”. {app} is where the team follows its projects: activities to carry out, indicators, community feedback and reports.\n\nTo activate your account, choose your password with this link (valid for {days} days, once only):\n{link}\n\nYour sign-in username is this address: {email}\n\nIf you were not expecting this message, ignore it.\n\nThe {app} team"
    ),
    "{app} : vous avez été ajouté(e) à {org}": ("{app}: you have been added to {org}"),
    "Bonjour {name},\n\nVous avez été ajouté(e){by} à l'espace {org} sur {app}, avec le rôle « {role} ».\n\n{access}\n\n{link}\n\nSi vous pensez qu'il s'agit d'une erreur, répondez à ce message ou écrivez à l'administrateur de l'espace.\n\nL'équipe {app}": (
        "Hello {name},\n\nYou have been added{by} to the {org} workspace on {app}, with the role “{role}”.\n\n{access}\n\n{link}\n\nIf you think this is a mistake, reply to this message or write to the workspace administrator.\n\nThe {app} team"
    ),
    "Administrateur": ("Administrator"),
    "Chef de projet": ("Project manager"),
    "Chargé MEAL": ("MEAL officer"),
    "Agent terrain": ("Field agent"),
    "Finance": ("Finance"),
    "Lecteur": ("Viewer"),
    "Espace de {name}": "{name}'s workspace",
    "Bienvenue sur {app}": "Welcome to {app}",
    (
        "Bonjour {name},\n\nBienvenue sur {app} ! Votre espace « {space} » est prêt.\n\n"
        "{trial}Pour bien démarrer :\n"
        "1. Créez votre premier projet et son cadre logique.\n"
        "2. Invitez votre équipe (Organisation > Équipe) et donnez à chacun son rôle.\n"
        "3. Planifiez les activités : {app} vous propose les dates et les responsables, puis "
        "rappelle à chacun ce qui l'attend.\n"
        "4. Activez la double authentification dans Mon compte.\n\n"
        "Votre espace : {link}\n\n"
        "Une question ? Écrivez-nous à {contact}.\n\nL'équipe {app}"
    ): (
        "Hello {name},\n\nWelcome to {app}! Your workspace “{space}” is ready.\n\n"
        "{trial}To get started:\n"
        "1. Create your first project and its logframe.\n"
        "2. Invite your team (Organisation > Team) and give everyone their role.\n"
        "3. Plan the activities: {app} suggests dates and owners, then reminds everyone "
        "what is coming up.\n"
        "4. Turn on two-factor authentication in My account.\n\n"
        "Your workspace: {link}\n\n"
        "Any question? Write to us at {contact}.\n\nThe {app} team"
    ),
    "Votre essai de la formule {plan} est ouvert jusqu'au {date}.": (
        "Your {plan} plan trial runs until {date}."
    ),
    "{credits} crédits de génération vous sont offerts.": (
        "{credits} generation credits are included."
    ),
    "{app} : réinitialisation du mot de passe": "{app}: password reset",
    "Bonjour {name},\n\nPour choisir un nouveau mot de passe, ouvrez ce lien (valable {hours} heures, une seule fois) :\n{link}\n\nSi vous n'avez rien demandé, ignorez ce message.\n\nL'équipe {app}": (
        "Hello {name},\n\nTo choose a new password, open this link (valid for {hours} hours, once only):\n{link}\n\nIf you did not ask for anything, ignore this message.\n\nThe {app} team"
    ),
    # Intitulés communs
    "Projet": "Project",
    "Bailleur": "Donor",
    "Activité": "Activity",
    "Sous-activité": "Sub-activity",
    "Statut": "Status",
    "Approuvé le": "Approved on",
    "Période": "Period",
    "Rattachée à": "Under",
    "Rattaché à": "Linked to",
    "Dates et lieu": "Dates and place",
    "Brouillon": "Draft",
    "Soumis pour validation": "Submitted for approval",
    "Approuvé": "Approved",
    "aucun": "none",
    " au {date}": " to {date}",
    "du {start} au {end}": "from {start} to {end}",
    "[À compléter]": "[To be completed]",
    "[source introuvable]": "[source not found]",
    "Création": "Created",
    "Modification": "Edited",
    "Rédigé par l'IA": "Drafted by AI",
    "Rédigé par Trasséo": "Drafted by Trasséo",
    "Section approfondie par Trasséo": "Section expanded by Trasséo",
    "l'approfondissement de la section du TdR": "expanding the ToR section",
    "Modèle importé : {name}": "Imported template: {name}",
    "Tableaux recalculés": "Tables recalculated",
    # Termes de référence
    "Termes de référence": "Terms of reference",
    "TdR : {title}": "ToR: {title}",
    "Contexte et justification": "Background and rationale",
    "Objectifs de l'activité": "Objectives of the activity",
    "Résultats attendus": "Expected results",
    "Méthodologie et déroulement": "Methodology and course of the activity",
    "Participants et critères de sélection": "Participants and selection criteria",
    "Lieu, dates et calendrier": "Place, dates and timetable",
    "Budget": "Budget",
    "Rôles et responsabilités": "Roles and responsibilities",
    "Suivi, évaluation et indicateurs": "Monitoring, evaluation and indicators",
    "Redevabilité envers les populations et protection": "Accountability to affected populations and protection",
    "Risques et mesures d'atténuation": "Risks and mitigation measures",
    "Livrables": "Deliverables",
    "[À compléter : aucune ligne budgétaire n'est rattachée à cette activité dans le budget du projet.]": (
        "[To be completed: no budget line is linked to this activity in the project budget.]"
    ),
    "| Ligne | Quantité | Coût unitaire ({currency}) | Fréquence | Montant ({currency}) |": (
        "| Line | Quantity | Unit cost ({currency}) | Frequency | Amount ({currency}) |"
    ),
    " (estimation)": " (estimate)",
    # Rapports narratifs d'activité
    "Rapport narratif d'activité": "Activity narrative report",
    "Rapport : {title}": "Report: {title}",
    "Résumé": "Summary",
    "Rappel du contexte et des objectifs": "Background and objectives",
    "Déroulement de l'activité": "How the activity went",
    "Participants": "Participants",
    "Résultats obtenus : prévu et réalisé": "Results achieved: planned and actual",
    "Écarts et explications": "Variances and explanations",
    "Exécution budgétaire": "Budget execution",
    "Difficultés rencontrées et solutions": "Difficulties encountered and solutions",
    "Redevabilité : retours des participants et protection": "Accountability: participant feedback and protection",
    "Leçons apprises et recommandations": "Lessons learned and recommendations",
    "[À compléter : aucun participant n'a été saisi pour cette exécution.]": (
        "[To be completed: no participants have been entered for this execution.]"
    ),
    "| Femmes | Hommes | Filles | Garçons | Total |": "| Women | Men | Girls | Boys | Total |",
    "Dont {count} personne(s) en situation de handicap.": "Including {count} person(s) with disabilities.",
    "[À compléter : aucune ligne budgétaire n'est rattachée à cette activité.]": (
        "[To be completed: no budget line is linked to this activity.]"
    ),
    "| Ligne | Prévu ({c}) | Dépensé pour cette exécution ({c}) | Dépensé cumulé ({c}) | Exécution cumulée |": (
        "| Line | Planned ({c}) | Spent for this execution ({c}) | Cumulative spent ({c}) | Cumulative execution |"
    ),
    "[À compléter : aucune dépense réelle n'a été saisie pour cette exécution.]": (
        "[To be completed: no actual expense has been entered for this execution.]"
    ),
    "Saisie de l'exécution et notes de terrain": "Execution entry and field notes",
    "TdR de l'activité (version {version})": "Activity ToR (version {version})",
    "Photo : {caption}": "Photo: {caption}",
    "sans légende": "no caption",
    # Rapports périodiques
    "Rapport mensuel": "Monthly report",
    "Rapport trimestriel": "Quarterly report",
    "Rapport annuel": "Annual report",
    "Rapport au bailleur": "Donor report",
    "{kind} du {start} au {end}": "{kind} from {start} to {end}",
    "Contexte et évolution de la situation": "Context and how the situation evolved",
    "Progrès vers les résultats": "Progress towards results",
    "Activités réalisées sur la période": "Activities carried out during the period",
    "Suivi des indicateurs": "Indicator monitoring",
    "Redevabilité : plaintes et retours": "Accountability: complaints and feedback",
    "Difficultés rencontrées et mesures prises": "Difficulties encountered and measures taken",
    "Leçons apprises": "Lessons learned",
    "Perspectives pour la période suivante": "Outlook for the next period",
    "[À compléter : aucune exécution d'activité n'a été saisie sur cette période.]": (
        "[To be completed: no activity execution has been entered for this period.]"
    ),
    "| Dates | Activité | Lieu | Femmes | Hommes | Enfants | Total | Rapport |": (
        "| Dates | Activity | Place | Women | Men | Children | Total | Report |"
    ),
    "{count} exécution(s)": "{count} execution(s)",
    "[À compléter : aucun indicateur n'est défini pour ce projet.]": (
        "[To be completed: no indicator is defined for this project.]"
    ),
    "| Code | Indicateur | Référence | Cible finale | Cible de la période | Sur la période | Écart | Cumul | Atteinte |": (
        "| Code | Indicator | Baseline | Final target | Period target | In the period | Gap | Cumulative | Achievement |"
    ),
    "Ventilation sur la période :": "Breakdown for the period:",
    "unité ?": "unit?",
    "[À compléter : aucun budget n'est saisi pour ce projet.]": (
        "[To be completed: no budget has been entered for this project.]"
    ),
    "| Poste | Prévu ({c}) | Dépensé sur la période ({c}) | Dépensé cumulé ({c}) | Exécution |": (
        "| Item | Planned ({c}) | Spent in the period ({c}) | Cumulative spent ({c}) | Execution |"
    ),
    "Enregistrement audio du {date} : {name}": "Audio recording of {date}: {name}",
    "L'enregistrement « {name} » n'est pas repris : le consentement des personnes "
    "enregistrées n'est pas indiqué.": (
        "The recording “{name}” is not used: the consent of the people recorded is not stated."
    ),
    "L'enregistrement « {name} » n'a pas pu être transcrit : {error}": (
        "The recording “{name}” could not be transcribed: {error}"
    ),
    "Aucune parole reconnue dans l'enregistrement « {name} ».": (
        "No speech recognised in the recording “{name}”."
    ),
    "L'enregistrement « {name} » de l'activité n'est pas repris : sa transcription n'est "
    "pas disponible.": (
        "The activity recording “{name}” is not used: its transcript is not available."
    ),
    "Coûts de support": "Support costs",
    "Registre des plaintes et retours": "Complaints and feedback register",
    "Leçons apprises enregistrées": "Recorded lessons learned",
    "Rapport d'activité : {name} ({status})": "Activity report: {name} ({status})",
    "Saisie de l'exécution : {name} (sans rapport)": "Execution entry: {name} (no report)",
    # Export du cadre logique, du budget et des indicateurs
    "Cadre logique": "Logical framework",
    "Cadre logique, indicateurs et budget": "Logical framework, indicators and budget",
    "Cadre logique et indicateurs": "Logical framework and indicators",
    "Indicateurs": "Indicators",
    "Objectif général": "Overall objective",
    "Objectif spécifique / effet": "Specific objective / outcome",
    "Résultat / extrant": "Result / output",
    "Niveau": "Level",
    "Intitulé": "Title",
    "Sources de vérification": "Sources of verification",
    "Hypothèses": "Assumptions",
    "Code bailleur": "Donor code",
    "Libellé": "Label",
    "Catégorie": "Category",
    "Quantité": "Quantity",
    "Unité": "Unit",
    "Coût unitaire": "Unit cost",
    "Fréquence": "Frequency",
    "Prévu ({c})": "Planned ({c})",
    "Dépensé ({c})": "Spent ({c})",
    "Estimation": "Estimate",
    "oui": "yes",
    "Référence": "Baseline",
    "Cible": "Target",
    "Atteint": "Achieved",
    "Taux": "Rate",
    "Désagrégations": "Disaggregations",
    "Source": "Source",
    "Méthode": "Method",
    "### Cibles par période : {name}": "### Targets by period: {name}",
    "### Taux de change": "### Exchange rates",
    "Devise": "Currency",
    "Valeur en {c}": "Value in {c}",
    "À partir du": "From",
    "Zones": "Areas",
    "Édité le": "Issued on",
    # Formulaires de collecte
    "Réponses": "Responses",
    "Date de collecte": "Collection date",
    "Saisi par": "Entered by",
    "Lieu": "Place",
    "Latitude": "Latitude",
    "Longitude": "Longitude",
    "Oui": "Yes",
    "Non": "No",
    # Reçus
    "Reçu {number}": "Receipt {number}",
    "{app}, abonnement à la plateforme": "{app}, platform subscription",
    "{app} · reçu {number}": "{app} · receipt {number}",
    "Formule {plan}, facturation {cycle}": "{plan} plan, {cycle} billing",
    "Option {addon}, facturation {cycle}": "{addon} add-on, {cycle} billing",
    " : {count} crédits Trasséo": ": {count} Trasséo credits",
    "| Désignation | Montant |": "| Description | Amount |",
    "Total payé": "Total paid",
    "Détail": "Details",
    "Remboursement": "Refund",
    "Ce paiement a été remboursé le {date}.": "This payment was refunded on {date}.",
    " Motif : {note}": " Reason: {note}",
    "Espace": "Workspace",
    "Date de paiement": "Payment date",
    "Moyen de paiement": "Payment method",
    "Référence du paiement": "Payment reference",
    "mensuelle": "monthly",
    "annuelle": "annual",
    "à l'usage": "pay-as-you-go",
    "Paiement en ligne": "Online payment",
    "Mobile money": "Mobile money",
    "Virement bancaire": "Bank transfer",
    "Espèces": "Cash",
    "Autre": "Other",
    # SMS envoyés aux personnes qui font un retour
    "{name} : message reçu (réf. {reference}). Il sera traité de façon confidentielle ; vos données ne servent qu'à y répondre.{rights} Répondez à ce numéro pour ajouter des précisions.": (
        "{name}: message received (ref. {reference}). It will be handled confidentially; your data is only used to respond to it.{rights} Reply to this number to add details."
    ),
    " Pour consulter ou faire effacer vos données : {contact}.": (
        " To see or erase your data: {contact}."
    ),
    # Notifications et rappels (app/services/notifications.py)
    "{project} : nouveau retour {reference} reçu par {channel}, à qualifier.": (
        "{project}: new feedback {reference} received by {channel}, to be categorised."
    ),
    "{project} : retour {reference} reçu par {channel}, probablement sensible. À lire en priorité (réponse attendue avant le {due_on}).": (
        "{project}: feedback {reference} received by {channel} is probably sensitive. Read it first (response due by {due_on})."
    ),
    "{project} : retour sensible {reference} enregistré. À lire en priorité (réponse attendue avant le {due_on}).": (
        "{project}: sensitive feedback {reference} recorded. Read it first (response due by {due_on})."
    ),
    "Le modèle a refusé de lire ce retour : il décrit peut-être des violences ou des abus. Traitez-le comme sensible et classez-le à la main.": (
        "The model refused to read this feedback: it may describe violence or abuse. Treat it as sensitive and categorise it by hand."
    ),
    "{project} : le retour {reference} attend une réponse avant le {due_on}.": (
        "{project}: feedback {reference} needs a response by {due_on}."
    ),
    "{project} : le retour {reference} a dépassé son délai de réponse ({due_on}).": (
        "{project}: feedback {reference} is past its response deadline ({due_on})."
    ),
    "{project} : l'activité {activity} commence le {date} et n'a pas de TdR approuvé.": (
        "{project}: activity {activity} starts on {date} and has no approved ToR."
    ),
    "{project} : l'activité {activity} devait se terminer le {date} ; aucune exécution n'est saisie.": (
        "{project}: activity {activity} was due to end on {date}; no implementation has been recorded."
    ),
    "{project} : vous êtes responsable de l'activité {activity} ({start} – {end}).": (
        "{project}: you are responsible for activity {activity} ({start} – {end})."
    ),
    "{project} : vous êtes responsable de l'activité {activity}.": (
        "{project}: you are responsible for activity {activity}."
    ),
    "{project} : votre activité {activity} commence le {date}.": (
        "{project}: your activity {activity} starts on {date}."
    ),
    "{project} : l'activité {activity} devait se terminer le {date} et n'est pas marquée terminée.": (
        "{project}: activity {activity} was due to end on {date} and is not marked as done."
    ),
    "{project} : l'activité {activity} confiée à {person} est en retard depuis le {date}.": (
        "{project}: activity {activity}, assigned to {person}, has been overdue since {date}."
    ),
    "Seuls la personne et l'administrateur modifient ce profil": (
        "Only the person and the administrator can edit this profile"
    ),
    "Indiquez à la fois le début et la fin, la fin après le début": (
        "Give both the start and the end, the end after the start"
    ),
    "Seules les activités ont un responsable et un avancement": (
        "Only activities have a person in charge and a progress status"
    ),
    "Seul le responsable de l'activité ou un planificateur peut en changer l'état": (
        "Only the person in charge of the activity or a planner can change its status"
    ),
    "Les membres de l'équipe doivent être membres de l'organisation": (
        "Team members must be members of the organisation"
    ),
    "{project} : valeur attendue pour l'indicateur {indicator} (période du {start} au {end}).": (
        "{project}: a value is due for indicator {indicator} (period {start} to {end})."
    ),
    "{project} : aucun rapport ne couvre le trimestre du {start} au {end}.": (
        "{project}: no report covers the quarter from {start} to {end}."
    ),
    "{project} : {document} « {title} » attend votre validation depuis le {date}.": (
        "{project}: {document} “{title}” has been awaiting your approval since {date}."
    ),
    "l'extraction du cadre logique": "the logframe extraction",
    "la lecture du document scanné": "reading the scanned document",
    "la rédaction du TdR": "drafting the ToR",
    "la rédaction du rapport d'activité": "drafting the activity report",
    "la rédaction du rapport périodique": "drafting the periodic report",
    "la rédaction de la section": "drafting the section",
    "l'analyse des tendances des retours": "the feedback trend analysis",
    "la traduction du document": "the document translation",
    "La traduction ne reprend pas toutes les sections : relancez-la.": "The translation is missing sections: run it again.",
    "la génération": "the generation",
    "{task} est terminée : le résultat est prêt à relire.": "{task} is finished: the result is ready for review.",
    "{task} a échoué : relancez-la.": "{task} failed: please start it again.",
    "Le TdR": "The ToR",
    "Le rapport d'activité": "The activity report",
    "Le rapport périodique": "The periodic report",
    "{app} : votre semaine ({org})": "{app}: your week ({org})",
    "{app} : alerte ({org})": "{app}: alert ({org})",
    "Bonjour {name},\n\nVoici ce qui attend une action dans l'espace {org} :": (
        "Hello {name},\n\nHere is what needs action in the {org} workspace:"
    ),
    "Bonjour {name},\n\nUne alerte demande votre attention dans l'espace {org} :": (
        "Hello {name},\n\nAn alert needs your attention in the {org} workspace:"
    ),
    "Tout voir : {link}\n\nVous recevez ce message parce que les e-mails de notification sont activés dans Mon compte. Aucun contenu de plainte ni contact n'est inclus.": (
        "See everything: {link}\n\nYou receive this message because notification emails are turned on in My account. No complaint content or contact details are included."
    ),
    " Répondez STOP pour ne plus recevoir de messages WhatsApp.": " Reply STOP to stop receiving WhatsApp messages.",
    "C'est noté : vous ne recevrez plus de messages WhatsApp de notre part au sujet de ce retour. Écrivez-nous à nouveau sur WhatsApp si vous changez d'avis.": (
        "Noted: you will no longer receive WhatsApp messages from us about this feedback. Write to us on WhatsApp again if you change your mind."
    ),
    "Invitation à répondre (modèle WhatsApp « {template} »)": "Invitation to reply (WhatsApp template “{template}”)",
    " (+{count} autres alertes)": " (+{count} more alerts)",
    # Rapport mensuel
    "Résumé du mois": "Summary of the month",
    "Ce qui a été fait : activités du mois": "What was done: activities of the month",
    "Résultats atteints": "Results achieved",
    "Contribution aux indicateurs": "Contribution to indicators",
    "Exécution budgétaire du mois": "Budget execution for the month",
    "Pièces justificatives": "Supporting evidence",
    "Prévisions pour le mois suivant": "Plans for the next month",
    "Rapport mensuel de {month}": "Monthly report for {month}",
    "| Code | Indicateur | Apport du mois | Cumul | Cible | Atteinte | Provenance |": "| Code | Indicator | This month | To date | Target | Achievement | Source |",
    "saisie directe": "direct entry",
    "{count} indicateur(s) sans valeur saisie ce mois-ci : vérifiez s'il manque une mesure.": "{count} indicator(s) with no value recorded this month: check whether a measurement is missing.",
    "| Activité | Rapport d'activité | Photos | Listes de présence | Autres pièces |": "| Activity | Activity report | Photos | Attendance lists | Other documents |",
    "(dont {count} diffusable(s))": "({count} shareable)",
    "Procès-verbal": "Minutes",
    "Liste de présence": "Attendance list",
    "Photo": "Photo",
    "Enregistrement audio": "Audio recording",
    "Vidéo": "Video",
    "Autre pièce": "Other document",
    "Rapport d'étude": "Study report",
    "**Données collectées sur le terrain :**": "**Data collected in the field:**",
    "{form} : {count} réponse(s)": "{form}: {count} response(s)",
    "[À compléter : aucune exécution ni aucune donnée collectée n'a été saisie ce mois-ci, donc aucune pièce justificative.]": "[To complete: no execution or collected data was recorded this month, so there is no supporting evidence.]",
    "{count} fichier(s) justificatif(s) enregistré(s) dans Trasséo pour ce mois ; ils sont téléchargeables ensemble depuis le rapport (archive des pièces justificatives). Les photos sans consentement ne sont pas diffusées.": "{count} supporting file(s) stored in Trasséo for this month; they can be downloaded together from the report (evidence archive). Photos without consent are not shared.",
    "Non incluse (photo sans consentement) : {name}": "Not included (photo without consent): {name}",
    "Non incluse (archive trop lourde) : {name}": "Not included (archive too large): {name}",
    "Incluse : {name}": "Included: {name}",
    "Lien externe : {name}": "External link: {name}",
    "**Liens externes vers les sources de vérification :**": (
        "**External links to sources of verification:**"
    ),
    "Incluse floutée : {name}": "Included, blurred: {name}",
    "Non incluse (visages, réservée aux responsables) : {name}": (
        "Not included (faces, managers only): {name}"
    ),
    "LISEZ-MOI.txt": "README.txt",
    "Photos du mois": "Photos of the month",
    "{project} : le rapport {label} du {start} au {end} est à envoyer au bailleur aujourd'hui.": "{project}: the {label} report from {start} to {end} is due to the donor today.",
    "{project} : le rapport {label} du {start} au {end} est à envoyer au bailleur le {due_on} (dans {days} jours).": "{project}: the {label} report from {start} to {end} is due to the donor on {due_on} (in {days} days).",
    "{project} : le rapport {label} du {start} au {end} devait être envoyé au bailleur le {due_on} ({days} jours de retard).": "{project}: the {label} report from {start} to {end} was due to the donor on {due_on} ({days} days late).",
    "mensuel": "monthly",
    "trimestriel": "quarterly",
    "annuel": "annual",
    "bailleur": "donor",
    "{project} : le rapport mensuel du {start} au {end} est prêt en brouillon, avec ses tableaux et ses pièces justificatives. Trasséo vous propose d'en rédiger le texte.": "{project}: the monthly report from {start} to {end} is ready as a draft, with its tables and supporting evidence. Trasséo offers to draft its text.",
    "Indiquez le serveur SMTP": "Enter the SMTP server",
    "Indiquez l'adresse d'expédition": "Enter the sender address",
    "Vous ne pouvez pas suspendre votre accès": "You cannot suspend your own access",
    "Votre accès à cet espace est suspendu : contactez son administrateur": "Your access to this space is suspended: contact its administrator",
    "Port SMTP non autorisé (25, 465, 587 ou 2525)": "SMTP port not allowed (25, 465, 587 or 2525)",
    "Serveur SMTP introuvable": "SMTP server not found",
    "Ce serveur SMTP pointe vers une adresse privée": "This SMTP server points to a private address",
    "Aucun serveur d'envoi n'est configuré": "No mail server is configured",
    "{app} : essai d'envoi ({org})": "{app}: test e-mail ({org})",
    "Bonjour {name},\n\nCet e-mail d'essai confirme que l'espace {org} peut envoyer ses invitations et ses alertes.": "Hello {name},\n\nThis test e-mail confirms that the {org} space can send its invitations and alerts.",
    "Colonne « E-mail » introuvable : la première ligne doit nommer les colonnes (E-mail, Nom, Rôle, Fonction)": "“E-mail” column not found: the first row must name the columns (E-mail, Name, Role, Job title)",
    "Fichier trop lourd (1 Mo au plus)": "File too large (1 MB at most)",
    "Le fichier est vide": "The file is empty",
    "200 personnes au plus par fichier": "200 people at most per file",
    "Fichier Excel illisible": "Unreadable Excel file",
    "Adresse e-mail invalide": "Invalid e-mail address",
    "Rôle inconnu": "Unknown role",
    "Adresse en double dans le fichier": "Address listed twice in the file",
    "Seul l'administrateur modifie la fonction et le lieu d'affectation": "Only the administrator can change the job title and duty station",
    "Connectez d'abord le compte d'envoi": "Connect the sending account first",
    "Fournisseur non configuré": "Provider not configured",
    "Ce projet est archivé : désarchivez-le pour le modifier": (
        "This project is archived: unarchive it to edit it"
    ),
    "Session introuvable": "Session not found",
    (
        "Vous êtes déjà membre d'une organisation : une nouvelle organisation se crée par "
        "l'inscription, avec un autre compte"
    ): "You already belong to an organisation: a new organisation is created by signing up "
    "with another account",
    "Ce projet n'est pas dans votre équipe : seuls ses membres le modifient": (
        "This project is not one of your team's: only its members can edit it"
    ),
    (
        "Réservé au super admin : le rôle Support consulte et aide les comptes, sans modifier "
        "les paiements, les réglages ni les espaces"
    ): (
        "Reserved to the super admin: the Support role views and helps accounts, without "
        "changing payments, settings or spaces"
    ),
    "{app} : votre mot de passe a été modifié": "{app}: your password was changed",
    (
        "Bonjour {name},\n\nLe mot de passe de votre compte {app} ({email}) vient d'être "
        "modifié. Les autres appareils connectés ont été déconnectés.\n\nSi vous n'êtes pas "
        "à l'origine de ce changement, choisissez tout de suite un nouveau mot de passe avec "
        "« Mot de passe oublié » :\n{link}\npuis prévenez l'administrateur de votre espace."
        "\n\nL'équipe {app}"
    ): (
        "Hello {name},\n\nThe password of your {app} account ({email}) has just been changed. "
        "Your other signed-in devices have been signed out.\n\nIf you did not make this "
        "change, choose a new password right away with « Forgot password »:\n{link}\nthen "
        "tell your space administrator.\n\nThe {app} team"
    ),
    # Tâches du projet et commentaires.
    "{project} : {person} vous confie la tâche « {task} » (pour le {date}).": (
        "{project}: {person} assigned you the task “{task}” (due {date})."
    ),
    "{project} : {person} vous confie la tâche « {task} ».": (
        "{project}: {person} assigned you the task “{task}”."
    ),
    "l'activité {activity}": "activity {activity}",
    "la tâche « {task} »": "the task “{task}”",
    "{project} : {person} a commenté {target} : « {comment} »": (
        "{project}: {person} commented on {target}: “{comment}”"
    ),
    "Cette personne ne fait pas partie de l'équipe du projet": (
        "This person is not part of the project team"
    ),
    "Seules les activités se commentent": "Only activities can be commented on",
    "Tâche introuvable": "Task not found",
    "Message introuvable": "Message not found",
    "Commentaire introuvable": "Comment not found",
    "Un message de la discussion a été signalé : à vérifier par un administrateur.": (
        "A chat message was reported: an administrator needs to review it."
    ),
    "{person} a écrit dans la discussion.": "{person} wrote in the chat.",
    "{project} : un retour attend votre attention.": "{project}: feedback needs your attention.",
    "{project} : {person} vous confie une tâche.": "{project}: {person} assigned you a task.",
    "{project} : {person} a commenté une activité.": "{project}: {person} commented on an activity.",
    "{project} : {person} a commenté une tâche.": "{project}: {person} commented on a task.",
    "{count} nouvelles alertes à lire": "{count} new alerts to read",
    "Vous êtes l'auteur de ce message": "You wrote this message",
    "Vous ne pouvez pas vous bloquer vous-même": "You cannot block yourself",
    "{person} vous a cité dans la discussion de l'organisation.": (
        "{person} mentioned you in the organization chat."
    ),
    "Cette personne ne fait pas partie de l'organisation": (
        "This person is not a member of the organization"
    ),
    "Seuls l'auteur d'un message et l'administrateur le suppriment": (
        "Only the author of a message and the administrator can delete it"
    ),
    "Indiquez une activité ou une tâche": "Specify an activity or a task",
    "Le commentaire est vide": "The comment is empty",
    "Seuls la personne qui a créé la tâche, celle à qui elle est confiée et les planificateurs la modifient": (
        "Only the person who created the task, the person it is assigned to and planners can edit it"
    ),
    "Seuls la personne qui a créé la tâche et les chefs de projet la suppriment": (
        "Only the person who created the task and project managers can delete it"
    ),
    "Seul l'auteur d'un commentaire peut le supprimer": "Only the author of a comment can delete it",
    "{project} : {person} a terminé la tâche « {task} ». Résultat : « {result} »": (
        "{project}: {person} completed the task “{task}”. Result: “{result}”"
    ),
    "Décrivez brièvement le résultat atteint pour terminer la tâche": (
        "Briefly describe the result achieved to complete the task"
    ),
    "Joignez au plus {count} pièces à une tâche": "Attach at most {count} files to a task",
    "Fichier introuvable": "File not found",
    "Photo sans consentement : réservée aux responsables et à son auteur": (
        "Photo without consent: restricted to managers and its author"
    ),
    "**Tâches terminées et résultats atteints :**": "**Completed tasks and results achieved:**",
    "Tâches terminées et résultats atteints": "Completed tasks and results achieved",
    "**Enregistrements audio analysés :**": "**Analysed audio recordings:**",
    "Enregistrement audio : {title}": "Audio recording: {title}",
    "[pièces : {names}]": "[files: {names}]",
    "Tâches": "Tasks",
    "Pièces jointes aux tâches terminées : {count} fichier(s) ({names}), incluses dans l'archive des pièces justificatives.": (
        "Files attached to completed tasks: {count} file(s) ({names}), included in the evidence archive."
    ),
    "Seuls la personne qui a joint la pièce et les planificateurs la retirent": (
        "Only the person who attached the file and planners can remove it"
    ),
    # Timesheet mensuel des agents
    "non déclarées": "not declared",
    "Synthèse": "Summary",
    "Agent": "Staff member",
    "Fonction": "Position",
    "Tâches et activités terminées": "Tasks and activities completed",
    "Heures déclarées": "Hours declared",
    "Lignes sans heures déclarées": "Lines without declared hours",
    "Encore ouvertes en fin de mois": "Still open at month end",
    "Timesheet — {month}": "Timesheet — {month}",
    "Jours ouvrés du mois : {days}": "Working days in the month: {days}",
    "{count} tâche(s) ou activité(s) terminée(s), {hours} heure(s) déclarée(s), {days} jour(s) ouvré(s) de durée cumulée.": "{count} task(s) or activity(ies) completed, {hours} hour(s) declared, {days} working day(s) of cumulative duration.",
    "Organisation": "Organisation",
    "Tâches et activités terminées dans le mois": "Tasks and activities completed in the month",
    "Type": "Type",
    "Tâche ou activité": "Task or activity",
    "Activité liée": "Linked activity",
    "Confiée ou démarrée le": "Assigned or started on",
    "Clôturée le": "Closed on",
    "Durée (jours ouvrés)": "Duration (working days)",
    "Résultat atteint": "Result achieved",
    "Total": "Total",
    "{count} ligne(s)": "{count} line(s)",
    "Signature de l'agent": "Staff member's signature",
    "Visa du superviseur": "Supervisor's approval",
    "{count} ligne(s) sans heures déclarées : la durée en jours ouvrés est indiquée, les heures restent à compléter par l'agent.": "{count} line(s) without declared hours: the duration in working days is shown, the hours remain to be completed by the staff member.",
    "Aucune tâche terminée ce mois-ci.": "No task completed this month.",
    "Encore ouvertes au {date}": "Still open on {date}",
    "Échéance": "Due date",
    " — échéance {date}": " — due {date}",
    "Aucune donnée": "No data",
    "Jours ouvrés du mois": "Working days in the month",
    "Agents": "Staff members",
    "depuis le {date}": "since {date}",
    "Jours ouvrés": "Working days",
    "Heures": "Hours",
    "Total cumulé": "Cumulative total",
    "Signatures": "Signatures",
    "Je certifie que ce timesheet reflète le travail réalisé pendant la période.": "I certify that this timesheet reflects the work carried out during the period.",
    "Superviseur": "Supervisor",
    "Nom": "Name",
    "Date": "Date",
    "Signature": "Signature",
    "Signature et visa": "Signature and approval",
    "Période cumulée": "Cumulative period",
    "du {start} au {end} ({days} jours ouvrés)": "from {start} to {end} ({days} working days)",
    "À vérifier": "To check",
    "Validée": "Validated",
    "Rejetée": "Rejected",
    "Revue": "Review",
    "Non renseigné": "Not given",
    "Formulaire « {title} » : {count} réponse(s) du {start} au {end}": "Form “{title}”: {count} response(s) from {start} to {end}",
    # Tableau de suivi des indicateurs (ITT)
    "Tableau de suivi des indicateurs (ITT)": "Indicator tracking table (ITT)",
    "Ventilation": "Breakdown",
    "Cible finale": "Final target",
    "Cumul": "Cumulative",
    "Réalisé": "Actual",
    "Écart": "Gap",
    "Attendu à date": "Expected to date",
    "État": "Status",
    "Commentaire sur l'écart": "Comment on the gap",
    "Sur la bonne voie": "On track",
    "À surveiller": "Watch",
    "En retard": "Behind",
    "Pas de valeur": "No value",
    "Rien d'attendu encore": "Nothing due yet",
    "Ventilation non saisie : ": "Breakdown not entered: ",
    "Seules les 60 dernières périodes sont affichées.": "Only the last 60 periods are shown.",
}

EN: dict[str, str] = {**ERRORS, **TEXTS}

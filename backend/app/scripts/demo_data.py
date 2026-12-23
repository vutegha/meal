"""Contenu de l'organisation de démonstration LEDINX : dix projets fictifs, leur équipe.

Tout est inventé (projets, bailleurs, personnes, chiffres). Les dates sont relatives au jour de
la création des données : la démonstration paraît toujours « en cours », même après une remise
à zéro. Voir app/scripts/seed_demo.py.
"""

from dataclasses import dataclass, field

# (prénom nom, adresse, rôle dans l'espace, fonction affichée)
TEAM: list[tuple[str, str, str, str]] = [
    ("Amani Kahindo", "amani.kahindo@ledinx.example", "project_manager", "Cheffe de projets"),
    ("Esther Bahati", "esther.bahati@ledinx.example", "project_manager", "Cheffe de projets"),
    ("Grâce Mwamini", "grace.mwamini@ledinx.example", "meal_officer", "Chargée MEAL"),
    ("Dieudonné Kasongo", "dieudonne.kasongo@ledinx.example", "meal_officer", "Chargé MEAL"),
    ("Patrick Lukusa", "patrick.lukusa@ledinx.example", "finance", "Responsable financier"),
    ("Jean-Paul Mbuyi", "jeanpaul.mbuyi@ledinx.example", "field_agent", "Animateur de terrain"),
    ("Furaha Neema", "furaha.neema@ledinx.example", "field_agent", "Animatrice de terrain"),
    ("Sarah Ilunga", "sarah.ilunga@ledinx.example", "viewer", "Direction"),
]

# Discussion de groupe : jours écoulés, heure, auteur (rang dans TEAM), message.
DEMO_CHAT: list[tuple[int, int, int, str]] = [
    (3, 7, 0, "Bonjour à tous. Réunion de coordination demain à 9 h, au bureau et en ligne."),
    (3, 8, 5, "Bien reçu. Je serai en ligne depuis Uvira."),
    (2, 13, 2, "Les listes de présence de la semaine sont vérifiées. Merci aux équipes !"),
    (1, 9, 4, "@Amani Kahindo il me manque deux factures de transport pour clôturer le mois."),
    (1, 10, 0, "Je vous les envoie cet après-midi."),
    (1, 15, 6, "La route de Kiliba est de nouveau praticable, la visite de terrain est maintenue."),
]


@dataclass
class Output:
    title: str
    # (intitulé, unité de budget, quantité, coût unitaire en USD)
    activities: list[tuple[str, str, int, int]]
    # (indicateur, unité, cible) : somme des réalisations, base 0
    indicator: tuple[str, str, int]


@dataclass
class Outcome:
    title: str
    outputs: list[Output]
    # (indicateur, unité, base, cible) : dernière valeur mesurée
    indicator: tuple[str, str, int, int]


@dataclass
class Spec:
    code: str
    title: str
    sector: str
    donor: str
    zones: list[str]
    targets: list[str]
    status: str  # draft, active, closed
    # Début en mois par rapport à aujourd'hui (négatif : passé) et durée en mois.
    start: int
    months: int
    context: str
    goal: str
    outcomes: list[Outcome]
    # (titre, constat, recommandation, mots-clés : la zone en premier)
    lessons: list[tuple[str, str, str, list[str]]] = field(default_factory=list)
    # (canal, catégorie, texte)
    feedback: list[tuple[str, str, str]] = field(default_factory=list)
    manager: int = 0  # indice dans TEAM
    meal: int = 2


PROJECTS: list[Spec] = [
    Spec(
        code="FEM-GO-01",
        title="Autonomisation économique des femmes à Goma",
        sector="Moyens d'existence",
        donor="Fondation Kivu Avenir",
        zones=["Goma", "Nyiragongo"],
        targets=["Femmes cheffes de ménage", "Femmes déplacées"],
        status="active",
        start=-14,
        months=30,
        context=(
            "Autour de Goma, les femmes déplacées et cheffes de ménage vivent surtout du petit "
            "commerce, sans épargne ni accès au crédit. Le projet combine épargne communautaire, "
            "formation entrepreneuriale et accès aux marchés."
        ),
        goal="Contribuer à l'autonomie économique des femmes vulnérables de Goma et Nyiragongo",
        outcomes=[
            Outcome(
                "Les femmes ciblées augmentent leurs revenus",
                [
                    Output(
                        "60 groupes d'épargne féminins fonctionnent",
                        [
                            ("Former les groupes d'épargne (AVEC)", "session", 60, 85),
                            ("Doter les groupes en kits d'épargne", "kit", 60, 70),
                        ],
                        ("Femmes membres d'un groupe d'épargne actif", "femmes", 1500),
                    ),
                    Output(
                        "Les femmes formées gèrent une activité génératrice de revenus",
                        [
                            (
                                "Former à la gestion d'une petite entreprise",
                                "participante",
                                900,
                                35,
                            ),
                            ("Accorder des fonds de démarrage", "bénéficiaire", 600, 120),
                        ],
                        ("Femmes ayant lancé ou renforcé une AGR", "femmes", 600),
                    ),
                ],
                ("Revenu mensuel moyen des femmes ciblées", "USD", 31, 60),
            ),
            Outcome(
                "Les femmes accèdent durablement aux marchés et aux services financiers",
                [
                    Output(
                        "Des liens commerciaux sont établis avec les marchés de Goma",
                        [
                            ("Organiser des foires commerciales", "foire", 6, 1800),
                            ("Accompagner la création de coopératives", "coopérative", 8, 950),
                        ],
                        ("Coopératives féminines enregistrées", "coopératives", 8),
                    ),
                    Output(
                        "Les groupes sont reliés à une institution de microfinance",
                        [
                            ("Animer des séances d'éducation financière", "séance", 120, 40),
                            ("Négocier des accords avec les institutions", "accord", 4, 600),
                        ],
                        ("Groupes ayant ouvert un compte en institution", "groupes", 40),
                    ),
                ],
                ("Part des femmes ayant accès à un crédit formel", "%", 6, 35),
            ),
        ],
        lessons=[
            (
                "Les réunions d'épargne en fin d'après-midi",
                "La participation des commerçantes a doublé quand les réunions ont été déplacées "
                "après la fermeture des marchés.",
                "Fixer les horaires avec les membres dès la constitution du groupe.",
                ["Goma", "AVEC", "genre"],
            ),
            (
                "Associer les maris aux séances de lancement",
                "Dans les camps de Nyiragongo, certaines femmes ont quitté leur groupe faute "
                "d'accord du conjoint.",
                "Prévoir une séance d'information ouverte aux conjoints avant chaque cohorte.",
                ["Nyiragongo", "genre", "protection"],
            ),
        ],
        feedback=[
            ("hotline", "information", "Quand commence la prochaine cohorte d'épargne ?"),
            ("community_meeting", "appreciation", "Les kits d'épargne sont arrivés complets."),
            ("suggestion_box", "suggestion", "Prévoir une garderie pendant les formations."),
            ("sms", "complaint", "Le fonds de démarrage a été versé en retard à Kanyaruchinya."),
        ],
    ),
    Spec(
        code="EDU-BK-02",
        title="Scolarisation et maintien des filles à Bukavu",
        sector="Éducation",
        donor="Fonds Grands Lacs pour l'Éducation",
        zones=["Bukavu", "Kabare"],
        targets=["Filles de 10 à 17 ans", "Enseignants", "Comités de parents"],
        status="active",
        start=-8,
        months=24,
        context=(
            "Dans les quartiers périphériques de Bukavu et en territoire de Kabare, une fille sur "
            "trois quitte l'école avant la fin du primaire : frais scolaires, mariages précoces et "
            "manque d'installations sanitaires adaptées."
        ),
        goal="Améliorer l'accès et le maintien des filles à l'école à Bukavu et Kabare",
        outcomes=[
            Outcome(
                "Les filles ciblées restent scolarisées jusqu'à la fin de l'année",
                [
                    Output(
                        "Les filles vulnérables reçoivent un appui scolaire",
                        [
                            ("Distribuer des kits scolaires", "kit", 2400, 18),
                            ("Prendre en charge les frais scolaires", "élève", 1200, 45),
                        ],
                        ("Filles ayant reçu un appui scolaire", "filles", 2400),
                    ),
                    Output(
                        "Les écoles disposent de latrines séparées et de kits d'hygiène "
                        "menstruelle",
                        [
                            ("Réhabiliter les latrines scolaires", "école", 20, 2800),
                            ("Distribuer des kits d'hygiène menstruelle", "kit", 1800, 6),
                        ],
                        ("Écoles avec latrines séparées fonctionnelles", "écoles", 20),
                    ),
                ],
                ("Taux d'abandon scolaire des filles ciblées", "%", 18, 6),
            ),
            Outcome(
                "Les communautés soutiennent l'éducation des filles",
                [
                    Output(
                        "Les comités de parents sont formés et actifs",
                        [
                            ("Former les comités de parents", "comité", 20, 350),
                            (
                                "Organiser des causeries contre les mariages précoces",
                                "causerie",
                                80,
                                60,
                            ),
                        ],
                        ("Membres de comités de parents formés", "personnes", 300),
                    ),
                    Output(
                        "Les enseignants appliquent une pédagogie sensible au genre",
                        [
                            (
                                "Former les enseignants à la pédagogie sensible au genre",
                                "enseignant",
                                240,
                                55,
                            ),
                            ("Accompagner les enseignants en classe", "visite", 160, 25),
                        ],
                        ("Enseignants formés", "enseignants", 240),
                    ),
                ],
                (
                    "Parents favorables à la scolarisation des filles jusqu'au secondaire",
                    "%",
                    52,
                    85,
                ),
            ),
        ],
        lessons=[
            (
                "Les kits d'hygiène menstruelle réduisent les absences",
                "Les absences des filles pendant les règles ont fortement baissé dans les écoles "
                "pilotes de Kabare.",
                "Distribuer les kits avec une séance d'information animée par une femme.",
                ["Kabare", "éducation", "genre"],
            ),
            (
                "Impliquer les chefs de quartier contre les mariages précoces",
                "Les causeries menées avec les chefs de quartier ont permis de signaler plusieurs "
                "projets de mariage d'élèves.",
                "Associer les autorités locales au comité de suivi des abandons.",
                ["Bukavu", "protection"],
            ),
        ],
        feedback=[
            ("hotline", "information", "Ma fille peut-elle encore recevoir un kit scolaire ?"),
            ("suggestion_box", "suggestion", "Ajouter des cours de rattrapage le samedi."),
            ("field_visit", "complaint", "Les latrines de l'école de Kabare ne sont pas finies."),
            ("community_meeting", "appreciation", "Les enseignantes parlent mieux aux filles."),
        ],
        manager=1,
        meal=3,
    ),
    Spec(
        code="SAN-BE-03",
        title="Santé maternelle et néonatale à Beni",
        sector="Santé",
        donor="Coopération Mbote",
        zones=["Beni", "Oicha", "Mutwanga"],
        targets=["Femmes enceintes", "Nouveau-nés", "Relais communautaires"],
        status="active",
        start=-20,
        months=24,
        context=(
            "Dans la zone de santé de Beni, l'insécurité éloigne les femmes des centres de santé : "
            "beaucoup accouchent à domicile sans personnel qualifié."
        ),
        goal=(
            "Réduire la mortalité maternelle et néonatale dans les zones de santé de Beni et Oicha"
        ),
        outcomes=[
            Outcome(
                "Les femmes accouchent avec un personnel qualifié",
                [
                    Output(
                        "Les centres de santé offrent des soins obstétricaux de base",
                        [
                            ("Équiper les maternités", "maternité", 12, 4200),
                            ("Former les sages-femmes aux soins d'urgence", "sage-femme", 48, 220),
                        ],
                        ("Maternités équipées et fonctionnelles", "maternités", 12),
                    ),
                    Output(
                        "Les femmes enceintes sont référées à temps",
                        [
                            (
                                "Mettre en place un système de référence par moto-ambulance",
                                "moto",
                                6,
                                2600,
                            ),
                            ("Former les relais communautaires", "relais", 180, 45),
                        ],
                        ("Femmes enceintes référées par les relais", "femmes", 1600),
                    ),
                ],
                ("Accouchements assistés par un personnel qualifié", "%", 54, 85),
            ),
            Outcome(
                "Les familles adoptent les pratiques essentielles de soins du nouveau-né",
                [
                    Output(
                        "Les mères reçoivent des visites à domicile après l'accouchement",
                        [
                            ("Organiser les visites postnatales à domicile", "visite", 3200, 4),
                            ("Distribuer des kits de naissance", "kit", 2500, 15),
                        ],
                        ("Visites postnatales réalisées", "visites", 3200),
                    ),
                    Output(
                        "Les communautés sont sensibilisées aux signes de danger",
                        [
                            ("Animer des séances de sensibilisation", "séance", 240, 35),
                            ("Diffuser des messages radio", "mois", 18, 300),
                        ],
                        ("Personnes sensibilisées aux signes de danger", "personnes", 12000),
                    ),
                ],
                ("Nouveau-nés allaités dans l'heure qui suit la naissance", "%", 41, 75),
            ),
        ],
        lessons=[
            (
                "Les moto-ambulances raccourcissent les délais de référence",
                "Le délai moyen entre l'alerte et l'arrivée à la maternité est passé de 5 heures "
                "à moins de 2 heures à Oicha.",
                "Prévoir le carburant et l'entretien dans le budget dès le départ.",
                ["Oicha", "santé", "accès"],
            ),
            (
                "Adapter les visites à domicile aux jours de marché",
                "À Mutwanga, beaucoup de visites échouaient les jours de marché.",
                "Planifier les visites avec les relais selon le calendrier local.",
                ["Mutwanga", "santé"],
            ),
        ],
        feedback=[
            ("hotline", "complaint", "La moto-ambulance n'a pas répondu dimanche soir à Oicha."),
            ("community_meeting", "appreciation", "La maternité de Mutwanga est bien équipée."),
            ("sms", "information", "Les consultations prénatales sont-elles gratuites ?"),
            ("field_visit", "suggestion", "Former plus de relais femmes."),
        ],
        manager=0,
        meal=2,
    ),
    Spec(
        code="WASH-RU-04",
        title="Eau, hygiène et assainissement dans les écoles de Rutshuru",
        sector="Eau, hygiène et assainissement",
        donor="Fondation Eau pour Tous",
        zones=["Rutshuru", "Kiwanja"],
        targets=["Élèves du primaire", "Enseignants"],
        status="closed",
        start=-30,
        months=18,
        context=(
            "Les écoles primaires de Rutshuru manquaient de points d'eau et de latrines : les "
            "maladies hydriques étaient la première cause d'absence des élèves."
        ),
        goal="Réduire les maladies hydriques chez les élèves de Rutshuru",
        outcomes=[
            Outcome(
                "Les élèves ont accès à l'eau potable et à des latrines à l'école",
                [
                    Output(
                        "12 écoles disposent de points d'eau",
                        [
                            ("Construire des points d'eau", "école", 12, 2400),
                            ("Former les comités de gestion de l'eau", "comité", 12, 300),
                        ],
                        ("Écoles avec point d'eau fonctionnel", "écoles", 12),
                    ),
                    Output(
                        "12 écoles disposent de latrines séparées",
                        [
                            ("Construire des blocs de latrines", "bloc", 24, 1500),
                            ("Installer des dispositifs de lavage des mains", "dispositif", 48, 90),
                        ],
                        ("Blocs de latrines construits", "blocs", 24),
                    ),
                ],
                ("Élèves ayant accès à l'eau potable à l'école", "%", 20, 90),
            ),
            Outcome(
                "Les élèves adoptent les bonnes pratiques d'hygiène",
                [
                    Output(
                        "Des clubs d'hygiène scolaires sont actifs",
                        [
                            ("Former les clubs d'hygiène", "club", 12, 250),
                            ("Organiser des concours d'hygiène", "concours", 3, 800),
                        ],
                        ("Élèves membres d'un club d'hygiène", "élèves", 480),
                    ),
                    Output(
                        "Les enseignants intègrent l'hygiène dans leurs cours",
                        [
                            (
                                "Former les enseignants à l'éducation à l'hygiène",
                                "enseignant",
                                96,
                                40,
                            ),
                            ("Distribuer des guides pédagogiques", "guide", 120, 12),
                        ],
                        ("Enseignants formés à l'éducation à l'hygiène", "enseignants", 96),
                    ),
                ],
                ("Élèves qui se lavent les mains aux moments clés", "%", 22, 70),
            ),
        ],
        lessons=[
            (
                "Les comités de gestion de l'eau assurent l'entretien",
                "Six mois après la fin du projet, 11 points d'eau sur 12 fonctionnent grâce aux "
                "cotisations des parents.",
                "Former et doter les comités avant la remise des ouvrages.",
                ["Rutshuru", "eau", "durabilité"],
            ),
            (
                "Les concours d'hygiène motivent les élèves",
                "Les écoles de Kiwanja ont gardé leurs clubs actifs grâce aux concours.",
                "Associer la direction provinciale de l'éducation aux concours.",
                ["Kiwanja", "hygiène", "éducation"],
            ),
        ],
        feedback=[
            (
                "community_meeting",
                "appreciation",
                "Les enfants ne boivent plus l'eau de la rivière.",
            ),
            ("suggestion_box", "suggestion", "Ajouter un point d'eau pour le centre de santé."),
            ("hotline", "complaint", "Le robinet de l'école de Kiwanja fuit."),
        ],
        manager=1,
        meal=3,
    ),
    Spec(
        code="AGR-KA-05",
        title="Agriculture climato-intelligente à Kalehe",
        sector="Sécurité alimentaire",
        donor="Programme Terres Fertiles",
        zones=["Kalehe", "Minova"],
        targets=["Petits producteurs", "Coopératives agricoles"],
        status="closed",
        start=-40,
        months=24,
        context=(
            "Sur les collines de Kalehe, l'érosion et les pluies irrégulières font chuter les "
            "rendements. Les producteurs vendent leurs récoltes au plus bas faute de stockage."
        ),
        goal="Améliorer la sécurité alimentaire des petits producteurs de Kalehe",
        outcomes=[
            Outcome(
                "Les producteurs augmentent leurs rendements",
                [
                    Output(
                        "Les producteurs appliquent des techniques agroécologiques",
                        [
                            ("Installer des champs-écoles paysans", "champ-école", 40, 450),
                            (
                                "Distribuer des semences résistantes à la sécheresse",
                                "ménage",
                                2000,
                                22,
                            ),
                        ],
                        ("Producteurs formés en champs-écoles", "producteurs", 1200),
                    ),
                    Output(
                        "Les parcelles sont protégées contre l'érosion",
                        [
                            ("Aménager des courbes de niveau", "hectare", 300, 85),
                            ("Planter des haies antiérosives", "kilomètre", 120, 140),
                        ],
                        ("Hectares aménagés contre l'érosion", "hectares", 300),
                    ),
                ],
                ("Rendement moyen du haricot", "kg/ha", 520, 900),
            ),
            Outcome(
                "Les coopératives vendent mieux leurs récoltes",
                [
                    Output(
                        "Les coopératives disposent de magasins de stockage",
                        [
                            ("Construire des magasins de stockage", "magasin", 6, 7500),
                            ("Former à la gestion des stocks", "coopérative", 6, 400),
                        ],
                        ("Magasins de stockage opérationnels", "magasins", 6),
                    ),
                    Output(
                        "Les coopératives négocient des contrats de vente groupée",
                        [
                            ("Organiser des bourses agricoles", "bourse", 4, 1500),
                            ("Former à la négociation commerciale", "participant", 120, 45),
                        ],
                        ("Contrats de vente groupée signés", "contrats", 10),
                    ),
                ],
                ("Prix de vente moyen du haricot", "USD/100 kg", 45, 75),
            ),
        ],
        lessons=[
            (
                "Les champs-écoles convainquent plus que les formations en salle",
                "Les producteurs de Minova ont adopté les techniques vues sur la parcelle "
                "d'un voisin.",
                "Choisir les parcelles de démonstration au bord des chemins fréquentés.",
                ["Minova", "agriculture", "formation"],
            ),
            (
                "Le stockage groupé évite la vente à perte",
                "Les coopératives qui ont stocké trois mois ont vendu 40 % plus cher.",
                "Coupler le magasin avec un crédit warrantage.",
                ["Kalehe", "agriculture", "marchés"],
            ),
        ],
        feedback=[
            ("field_visit", "appreciation", "Les semences ont bien résisté au manque de pluie."),
            ("hotline", "complaint", "Les semences sont arrivées après les semis à Minova."),
            ("community_meeting", "suggestion", "Ajouter une formation sur le petit élevage."),
        ],
        manager=0,
        meal=2,
    ),
    Spec(
        code="JEU-KN-06",
        title="Formation professionnelle des jeunes à Kinshasa",
        sector="Emploi des jeunes",
        donor="Fonds Jeunesse Congo",
        zones=["Kinshasa", "Masina", "Kimbanseke"],
        targets=["Jeunes de 18 à 30 ans", "Artisans formateurs"],
        status="closed",
        start=-26,
        months=18,
        context=(
            "À Masina et Kimbanseke, la majorité des jeunes n'a ni diplôme ni emploi stable. Les "
            "ateliers d'artisans peuvent les former s'ils sont accompagnés."
        ),
        goal="Favoriser l'insertion professionnelle des jeunes de l'est de Kinshasa",
        outcomes=[
            Outcome(
                "Les jeunes formés trouvent un emploi ou créent leur activité",
                [
                    Output(
                        "Les jeunes suivent une formation qualifiante",
                        [
                            (
                                "Former les jeunes en apprentissage chez des artisans",
                                "apprenti",
                                600,
                                180,
                            ),
                            ("Former aux compétences de vie", "jeune", 600, 25),
                        ],
                        ("Jeunes certifiés", "jeunes", 550),
                    ),
                    Output(
                        "Les jeunes reçoivent un kit d'installation",
                        [
                            ("Distribuer des kits d'installation", "kit", 300, 250),
                            ("Accompagner les jeunes installés", "visite", 900, 15),
                        ],
                        ("Jeunes installés à leur compte", "jeunes", 300),
                    ),
                ],
                ("Jeunes en emploi six mois après la formation", "%", 0, 60),
            ),
            Outcome(
                "Les artisans formateurs améliorent la qualité de l'apprentissage",
                [
                    Output(
                        "Les artisans sont formés à la pédagogie",
                        [
                            ("Former les artisans formateurs", "artisan", 80, 120),
                            ("Équiper les ateliers", "atelier", 40, 600),
                        ],
                        ("Ateliers d'apprentissage équipés", "ateliers", 40),
                    ),
                    Output(
                        "Un référentiel de compétences est validé",
                        [
                            ("Rédiger les référentiels par métier", "métier", 8, 900),
                            ("Organiser les jurys de certification", "jury", 12, 450),
                        ],
                        ("Métiers dotés d'un référentiel validé", "métiers", 8),
                    ),
                ],
                ("Apprentis satisfaits de leur formation", "%", 0, 80),
            ),
        ],
        lessons=[
            (
                "Les filles choisissent davantage les métiers techniques avec des modèles",
                "Après la visite d'une soudeuse à Masina, les inscriptions des filles en "
                "soudure ont "
                "triplé.",
                "Inviter des professionnelles à chaque séance d'orientation.",
                ["Masina", "jeunes", "genre"],
            ),
            (
                "Le suivi après installation évite les abandons",
                "Les jeunes visités chaque mois ont gardé leur activité plus longtemps.",
                "Budgéter six mois de suivi après la remise des kits.",
                ["Kimbanseke", "jeunes", "emploi"],
            ),
        ],
        feedback=[
            ("sms", "complaint", "Mon kit de couture était incomplet."),
            ("community_meeting", "appreciation", "Mon fils a ouvert son atelier de soudure."),
            ("hotline", "information", "Y aura-t-il une nouvelle promotion d'apprentis ?"),
        ],
        manager=1,
        meal=3,
    ),
    Spec(
        code="PRO-UV-07",
        title="Protection de l'enfance et cohésion sociale à Uvira",
        sector="Protection",
        donor="Fonds Enfance Sereine",
        zones=["Uvira", "Sange", "Kiliba"],
        targets=[
            "Enfants séparés ou non accompagnés",
            "Familles d'accueil",
            "Leaders communautaires",
        ],
        status="active",
        start=-11,
        months=24,
        context=(
            "Les mouvements de population dans la plaine de la Ruzizi laissent de nombreux enfants "
            "séparés de leur famille. Les tensions entre communautés freinent leur réintégration."
        ),
        goal=(
            "Renforcer la protection des enfants et la cohésion sociale dans la plaine de la Ruzizi"
        ),
        outcomes=[
            Outcome(
                "Les enfants séparés sont pris en charge et réunifiés",
                [
                    Output(
                        "Les enfants séparés sont identifiés et suivis",
                        [
                            ("Identifier et documenter les enfants séparés", "enfant", 450, 30),
                            ("Former les familles d'accueil", "famille", 120, 80),
                        ],
                        ("Enfants séparés suivis par un travailleur social", "enfants", 450),
                    ),
                    Output(
                        "Les familles sont recherchées et les enfants réunifiés",
                        [
                            ("Rechercher les familles", "dossier", 400, 45),
                            ("Accompagner les réunifications", "réunification", 300, 90),
                        ],
                        ("Enfants réunifiés avec leur famille", "enfants", 300),
                    ),
                ],
                ("Enfants réunifiés encore en famille après six mois", "%", 0, 85),
            ),
            Outcome(
                "Les communautés gèrent pacifiquement leurs conflits",
                [
                    Output(
                        "Des comités de paix sont actifs",
                        [
                            ("Former les comités de paix", "comité", 15, 400),
                            ("Organiser des dialogues intercommunautaires", "dialogue", 30, 350),
                        ],
                        ("Conflits résolus par les comités de paix", "conflits", 120),
                    ),
                    Output(
                        "Les jeunes de communautés différentes mènent des activités communes",
                        [
                            ("Organiser des tournois sportifs pour la paix", "tournoi", 12, 700),
                            ("Animer des clubs de jeunes", "club", 20, 220),
                        ],
                        ("Jeunes participant aux activités de cohésion", "jeunes", 1200),
                    ),
                ],
                ("Habitants qui font confiance aux autres communautés", "%", 35, 60),
            ),
        ],
        lessons=[
            (
                "Les tournois de football rapprochent les jeunes",
                "À Sange, les équipes mixtes ont permis aux jeunes de communautés rivales de se "
                "parler pour la première fois.",
                "Composer les équipes avec les leaders de jeunes des deux communautés.",
                ["Sange", "cohésion sociale", "jeunes"],
            ),
            (
                "Former les familles d'accueil avant le placement",
                "Les placements préparés ont tenu plus longtemps à Kiliba.",
                "Ne placer aucun enfant sans visite préalable du travailleur social.",
                ["Kiliba", "protection", "enfance"],
            ),
        ],
        feedback=[
            ("hotline", "complaint", "Un enfant placé ne va plus à l'école à Kiliba."),
            ("community_meeting", "appreciation", "Le dialogue a apaisé le conflit de terres."),
            ("suggestion_box", "suggestion", "Former aussi les enseignants à la protection."),
            ("field_visit", "information", "Comment signaler un enfant séparé ?"),
        ],
        manager=1,
        meal=3,
    ),
    Spec(
        code="ENR-LU-08",
        title="Énergie solaire pour les centres de santé du Haut-Katanga",
        sector="Énergie (RSE)",
        donor="Partenaire privé (programme RSE)",
        zones=["Lubumbashi", "Kipushi", "Kasumbalesa"],
        targets=["Centres de santé ruraux", "Patients"],
        status="active",
        start=-5,
        months=18,
        context=(
            "Programme de responsabilité sociale d'une entreprise partenaire : les "
            "centres de santé "
            "ruraux du Haut-Katanga n'ont pas d'électricité la nuit, ce qui empêche les "
            "accouchements sûrs et la conservation des vaccins."
        ),
        goal="Améliorer la qualité des soins grâce à l'énergie solaire dans 20 centres de santé",
        outcomes=[
            Outcome(
                "Les centres de santé disposent d'une électricité fiable",
                [
                    Output(
                        "20 centres de santé sont équipés de systèmes solaires",
                        [
                            ("Réaliser les audits énergétiques", "centre", 20, 250),
                            ("Installer les systèmes solaires", "centre", 20, 6800),
                        ],
                        ("Centres équipés d'un système solaire fonctionnel", "centres", 20),
                    ),
                    Output(
                        "Les centres conservent les vaccins au froid",
                        [
                            ("Installer des réfrigérateurs solaires", "réfrigérateur", 20, 1900),
                            ("Former le personnel à la chaîne du froid", "agent", 60, 50),
                        ],
                        ("Centres avec réfrigérateur solaire fonctionnel", "centres", 20),
                    ),
                ],
                ("Heures d'électricité par jour dans les centres", "heures", 3, 24),
            ),
            Outcome(
                "Les installations sont entretenues durablement",
                [
                    Output(
                        "Des techniciens locaux assurent la maintenance",
                        [
                            ("Former des techniciens solaires", "technicien", 24, 300),
                            ("Constituer un stock de pièces de rechange", "lot", 4, 2200),
                        ],
                        ("Techniciens certifiés", "techniciens", 24),
                    ),
                    Output(
                        "Les comités de santé gèrent un fonds d'entretien",
                        [
                            ("Former les comités de santé", "comité", 20, 150),
                            (
                                "Accompagner la mise en place des fonds d'entretien",
                                "centre",
                                20,
                                100,
                            ),
                        ],
                        ("Comités avec un fonds d'entretien alimenté", "comités", 20),
                    ),
                ],
                ("Systèmes en panne plus de 7 jours", "%", 30, 5),
            ),
        ],
        lessons=[
            (
                "Associer le personnel soignant au choix de l'emplacement",
                "À Kipushi, le personnel a demandé l'éclairage de la salle d'accouchement en "
                "priorité, ce qui n'était pas prévu.",
                "Faire l'audit énergétique avec l'infirmier titulaire.",
                ["Kipushi", "énergie", "santé"],
            ),
        ],
        feedback=[
            ("community_meeting", "appreciation", "On peut enfin accoucher la nuit au centre."),
            ("hotline", "complaint", "Le centre de Kasumbalesa attend toujours son installation."),
            ("sms", "information", "Qui contacter en cas de panne du système ?"),
        ],
        manager=0,
        meal=2,
    ),
    Spec(
        code="SEC-MA-09",
        title="Sécurité alimentaire et nutrition à Masisi",
        sector="Nutrition",
        donor="Programme Terres Fertiles",
        zones=["Masisi", "Sake"],
        targets=["Ménages avec enfants de moins de 5 ans", "Femmes enceintes et allaitantes"],
        status="draft",
        start=2,
        months=24,
        context=(
            "Projet en préparation : à Masisi, un enfant sur trois souffre de malnutrition "
            "chronique. Le projet associera jardins potagers, éducation nutritionnelle et "
            "dépistage."
        ),
        goal="Améliorer l'état nutritionnel des enfants de moins de 5 ans à Masisi",
        outcomes=[
            Outcome(
                "Les ménages diversifient leur alimentation",
                [
                    Output(
                        "Les ménages cultivent des jardins potagers",
                        [
                            ("Distribuer des semences maraîchères", "ménage", 1500, 15),
                            ("Former aux techniques de jardinage", "séance", 90, 60),
                        ],
                        ("Ménages avec un jardin potager productif", "ménages", 1500),
                    ),
                    Output(
                        "Les mères appliquent les bonnes pratiques nutritionnelles",
                        [
                            ("Animer des démonstrations culinaires", "séance", 120, 45),
                            ("Former les groupes de soutien à l'allaitement", "groupe", 40, 150),
                        ],
                        ("Mères formées aux pratiques nutritionnelles", "mères", 2000),
                    ),
                ],
                ("Score de diversité alimentaire des ménages", "score", 3, 6),
            ),
            Outcome(
                "La malnutrition est dépistée et prise en charge",
                [
                    Output(
                        "Les relais dépistent la malnutrition",
                        [
                            ("Former les relais au dépistage", "relais", 80, 40),
                            ("Organiser le dépistage mensuel", "mois", 24, 250),
                        ],
                        ("Enfants dépistés", "enfants", 8000),
                    ),
                    Output(
                        "Les cas sont référés et suivis",
                        [
                            ("Approvisionner les centres en intrants", "lot", 8, 1800),
                            ("Suivre les enfants référés à domicile", "visite", 1500, 5),
                        ],
                        ("Enfants malnutris guéris", "enfants", 600),
                    ),
                ],
                ("Prévalence de la malnutrition aiguë", "%", 9, 5),
            ),
        ],
        lessons=[],
        feedback=[],
        manager=1,
        meal=3,
    ),
    Spec(
        code="GOV-KO-10",
        title="Gouvernance locale et redevabilité à Kolwezi",
        sector="Gouvernance",
        donor="Initiative Villes Transparentes",
        zones=["Kolwezi", "Fungurume"],
        targets=["Conseils locaux", "Organisations de la société civile", "Citoyens"],
        status="draft",
        start=4,
        months=18,
        context=(
            "Projet en préparation : les citoyens de Kolwezi connaissent mal l'usage des "
            "redevances minières versées aux entités locales. Le projet renforcera le budget "
            "participatif et le suivi citoyen."
        ),
        goal="Renforcer la redevabilité des entités locales de Kolwezi envers les citoyens",
        outcomes=[
            Outcome(
                "Les citoyens participent aux décisions budgétaires locales",
                [
                    Output(
                        "Des budgets participatifs sont organisés",
                        [
                            (
                                "Former les conseils locaux au budget participatif",
                                "conseil",
                                6,
                                900,
                            ),
                            ("Organiser les assemblées de quartier", "assemblée", 36, 250),
                        ],
                        ("Citoyens ayant participé aux assemblées", "personnes", 5000),
                    ),
                    Output(
                        "Les budgets locaux sont publiés",
                        [
                            ("Accompagner la publication des budgets", "entité", 6, 600),
                            ("Diffuser des émissions radio citoyennes", "émission", 48, 120),
                        ],
                        ("Entités ayant publié leur budget", "entités", 6),
                    ),
                ],
                ("Citoyens connaissant le budget de leur commune", "%", 8, 40),
            ),
            Outcome(
                "La société civile suit l'utilisation des fonds publics",
                [
                    Output(
                        "Les organisations de la société civile sont formées au suivi budgétaire",
                        [
                            (
                                "Former les organisations au suivi budgétaire",
                                "organisation",
                                20,
                                300,
                            ),
                            ("Équiper les cellules de veille citoyenne", "cellule", 10, 500),
                        ],
                        ("Organisations formées", "organisations", 20),
                    ),
                    Output(
                        "Des rapports de suivi citoyen sont publiés",
                        [
                            ("Réaliser les audits sociaux", "audit", 12, 800),
                            ("Organiser les restitutions publiques", "restitution", 12, 400),
                        ],
                        ("Rapports de suivi citoyen publiés", "rapports", 12),
                    ),
                ],
                ("Recommandations citoyennes suivies d'effet", "%", 0, 50),
            ),
        ],
        lessons=[],
        feedback=[],
        manager=0,
        meal=2,
    ),
]

# Retours des communautés communs à tous les projets en cours ou clôturés : (canal, catégorie,
# texte, sensible).
COMMON_FEEDBACK: list[tuple[str, str, str, bool]] = [
    ("sms", "information", "Comment rejoindre les prochaines activités du projet ?", False),
    (
        "community_meeting",
        "appreciation",
        "Merci pour la restitution des résultats au village.",
        False,
    ),
    ("suggestion_box", "complaint", "La liste des bénéficiaires a été affichée trop tard.", False),
    ("hotline", "fraud", "Un agent a demandé de l'argent pour inscrire une famille.", True),
]

"""Génère docs/business/Trasseo-modele-financier.xlsx (formules vivantes).

Usage : python docs/business/outils/modele_financier.py [chemin_sortie.xlsx]

Toutes les hypothèses sont dans la feuille « Hypothèses » (texte bleu = à modifier). Les feuilles
« Calc Bas / Moyen / Haut » recalculent le modèle mois par mois sur 60 mois pour chaque scénario ;
« Compte de résultat », « Trésorerie An 1 » et « Point mort » affichent le scénario choisi en
Hypothèses!C4. Relancer ce script écrase le fichier : modifiez plutôt les hypothèses dans Excel.
"""

from __future__ import annotations

import sys
from datetime import date

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as col
from openpyxl.worksheet.datavalidation import DataValidation

FONT = "Arial"
BLUE = Font(name=FONT, color="0000FF")
BLACK = Font(name=FONT, color="000000")
GREEN = Font(name=FONT, color="008000")
BOLD = Font(name=FONT, bold=True)
TITLE = Font(name=FONT, bold=True, size=14, color="0F5F58")
H2 = Font(name=FONT, bold=True, size=11, color="FFFFFF")
GREY = Font(name=FONT, color="808080", italic=True, size=9)
FILL_H = PatternFill("solid", fgColor="0F5F58")
FILL_SUB = PatternFill("solid", fgColor="EEF3F2")
FILL_KEY = PatternFill("solid", fgColor="FFFF00")
THIN = Side(style="thin", color="BBBBBB")
TOP = Border(top=THIN)

USD = '#,##0 "$";(#,##0 "$");"-"'
USD2 = '#,##0.00 "$";(#,##0.00 "$");"-"'
NUM = "#,##0;(#,##0);-"
NUM1 = "#,##0.0;(#,##0.0);-"
PCT = '0.0%;(0.0%);"-"'

YEARS = 5
MONTHS = 12 * YEARS
SCEN = ["Bas", "Moyen", "Haut"]
SCOL = {"Bas": "B", "Moyen": "C", "Haut": "D"}

wb = Workbook()


def style(c, font=BLACK, fmt=None, fill=None, bold=False):
    c.font = Font(name=FONT, color=font.color, bold=bold or font.bold, italic=font.italic,
                  size=font.size)
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    return c


def header(ws, row, text, width=8):
    for j in range(1, width + 1):
        ws.cell(row=row, column=j).fill = FILL_H
    c = ws.cell(row=row, column=1, value=text)
    c.font = H2
    return row + 1


# =============================================================================================
# Hypothèses
# =============================================================================================
hyp = wb.active
hyp.title = "Hypothèses"
hyp.column_dimensions["A"].width = 58
for letter in "BCDEFGH":
    hyp.column_dimensions[letter].width = 13
hyp.column_dimensions["I"].width = 90

H: dict[str, int] = {}  # clé -> ligne (valeurs par scénario en B/C/D)
Y: dict[str, int] = {}  # clé -> ligne (valeurs par année en C..G)

hyp["A1"] = "Trasséo — modèle financier : hypothèses"
hyp["A1"].font = TITLE
hyp["A2"] = (
    "Texte bleu = hypothèse à modifier. Fond jaune = à valider par Serge. Noir = calcul. "
    "Ne modifiez que les cellules bleues."
)
hyp["A2"].font = GREY
hyp["A4"] = "Scénario affiché (Compte de résultat, Trésorerie, Point mort)"
hyp["A4"].font = BOLD
style(hyp["C4"], BLUE, fill=FILL_KEY).value = "Moyen"
dv = DataValidation(type="list", formula1='"Bas,Moyen,Haut"', allow_blank=False)
hyp.add_data_validation(dv)
dv.add("C4")
hyp["A5"] = "Numéro du scénario affiché"
hyp["C5"] = '=MATCH(C4,{"Bas","Moyen","Haut"},0)'
style(hyp["C5"], BLACK, "0")
SCEN_IDX = "'Hypothèses'!$C$5"

row = 7
row = header(hyp, row, "Hypothèses par scénario", 9)
for j, t in enumerate(["Hypothèse", "Bas", "Moyen", "Haut", "Unité", "", "", "", "Source / commentaire"]):
    style(hyp.cell(row=row, column=j + 1, value=t), BOLD, fill=FILL_SUB)
row += 1


def section(title):
    global row
    style(hyp.cell(row=row, column=1, value=title), BOLD, fill=FILL_SUB)
    for j in range(2, 10):
        hyp.cell(row=row, column=j).fill = FILL_SUB
    row += 1


def inp(key, label, values, unit, fmt, note="", key_assumption=False):
    """values : nombre (commun aux trois scénarios, saisi en C) ou triplet (Bas, Moyen, Haut)."""
    global row
    H[key] = row
    hyp.cell(row=row, column=1, value=label).font = BLACK
    fill = FILL_KEY if key_assumption else None
    if isinstance(values, (tuple, list)):
        for j, v in enumerate(values):
            style(hyp.cell(row=row, column=2 + j, value=v), BLUE, fmt, fill)
    else:
        style(hyp.cell(row=row, column=3, value=values), BLUE, fmt, fill)
        style(hyp.cell(row=row, column=2, value=f"=C{row}"), BLACK, fmt)
        style(hyp.cell(row=row, column=4, value=f"=C{row}"), BLACK, fmt)
    hyp.cell(row=row, column=5, value=unit).font = GREY
    hyp.cell(row=row, column=9, value=note).font = GREY
    row += 1


section("Général")
inp("start", "Premier mois du modèle", date(2027, 1, 1), "date", "mmm yyyy",
    "Lancement commercial supposé en janvier 2027.", True)
inp("tva", "TVA facturée sur les abonnements", 0.0, "%", PCT,
    "Back-office > Factures : TVA 0 %, prix TTC. Taux normal RDC 16 % : à confirmer avec le "
    "conseil fiscal. Si 16 %, mettre 0,16 : le chiffre d'affaires net baisse d'autant.", True)
inp("annual", "Part des abonnés payant à l'année", (0.25, 0.35, 0.45), "%", PCT,
    "Prix annuel = 10 mois (2 mois offerts) dans backend/app/services/billing.py.")

section("Prix (repris du code, backend/app/services/billing.py)")
inp("p_solo_m", "Solo — prix mensuel", 12, "$/mois", USD, "Plan solo : 3 projets, 1 membre, 20 crédits/mois.")
inp("p_solo_a", "Solo — prix annuel", 120, "$/an", USD)
inp("p_team_m", "Équipe — prix mensuel", 59, "$/mois", USD, "Plan team : 15 projets, 15 membres, 100 crédits/mois.")
inp("p_team_a", "Équipe — prix annuel", 590, "$/an", USD)
inp("p_inst_m", "Institution — prix mensuel", 249, "$/mois", USD,
    "Plan institution : illimité, 500 crédits/mois, WhatsApp/SMS, SMTP propre.")
inp("p_inst_a", "Institution — prix annuel", 2490, "$/an", USD)
inp("p_addon_m", "Option Rédaction ProDoc — prix mensuel", 29, "$/mois", USD,
    "Pas encore fixé (Back-office > Abonnements > Prix des options affiche « Bientôt »). "
    "29 $ = exemple du code. À valider.", True)
inp("p_addon_a", "Option Rédaction ProDoc — prix annuel", 290, "$/an", USD, "À valider.", True)
inp("p_cr_solo", "Crédit IA supplémentaire — Solo", 2.0, "$/crédit", USD2, "Packs de 10, 50, 200 crédits.")
inp("p_cr_team", "Crédit IA supplémentaire — Équipe", 1.5, "$/crédit", USD2)
inp("p_cr_inst", "Crédit IA supplémentaire — Institution", 1.0, "$/crédit", USD2)

section("Acquisition et fidélisation")
inp("mult_new", "Multiplicateur des nouveaux abonnés (tableau par année ci-dessous = Moyen)",
    (0.5, 1.0, 1.6), "x", "0.00x")
inp("ramp", "Mois de montée en charge (an 1)", 6, "mois", "0",
    "Les ventes de l'an 1 montent progressivement jusqu'au mois indiqué.")
inp("churn_solo", "Résiliation mensuelle — Solo", (0.06, 0.04, 0.03), "%/mois", PCT,
    "Repères SaaS PME : 3 à 7 %/mois ; projets financés de durée limitée.")
inp("churn_team", "Résiliation mensuelle — Équipe", (0.035, 0.025, 0.018), "%/mois", PCT)
inp("churn_inst", "Résiliation mensuelle — Institution", (0.02, 0.012, 0.008), "%/mois", PCT)
inp("att_solo", "Part des Solo avec l'option Rédaction", (0.05, 0.10, 0.15), "%", PCT)
inp("att_org", "Part des Équipe/Institution avec l'option Rédaction", (0.15, 0.25, 0.35), "%", PCT)
inp("cr_solo", "Crédits supplémentaires achetés / compte / mois — Solo", (1, 2, 3), "crédits", NUM1)
inp("cr_team", "Crédits supplémentaires achetés / compte / mois — Équipe", (3, 5, 8), "crédits", NUM1)
inp("cr_inst", "Crédits supplémentaires achetés / compte / mois — Institution", (8, 15, 25), "crédits", NUM1)

inp("fix_adj", "Ajustement des recrutements et du marketing à partir de l'an 2", (0.7, 1.0, 1.15), "x",
    "0.00x", "Bas : on ralentit les embauches et le marketing si les ventes ne suivent pas ; "
    "Haut : on accélère.")

section("Contrats partenaires (grands comptes) et services de conseil")
inp("mult_b2b", "Multiplicateur contrats partenaires et missions (tableau = Moyen)", (0.5, 1.0, 1.4), "x", "0.00x")
inp("partner_val", "Valeur annuelle moyenne d'un contrat partenaire", (6000, 10000, 15000), "$/an", USD,
    "docs/juridique/contrat-partenaire.md : licence + SLA + accompagnement (agences UN, "
    "consortiums, bailleurs).", True)
inp("partner_setup", "Frais de mise en place par nouveau contrat partenaire", 2000, "$", USD,
    "Paramétrage, import des données, formation.")
inp("partner_churn", "Non-renouvellement annuel des contrats partenaires", (0.30, 0.20, 0.15), "%/an", PCT)
inp("mission_fee", "Honoraires moyens d'une mission de conseil", (5000, 8000, 10000), "$", USD,
    "Page /services : dispositif MEAL, rédaction de projets, évaluations, études d'impact, "
    "changement, formation.", True)

section("Coûts variables")
inp("ai_credit", "Coût IA moyen d'un crédit de génération", 0.20, "$/crédit", USD2,
    "Estimation : extraction Opus 5.5 (4 $/20 $ par M jetons) et TdR/rapports Sonnet 5.5 (2 $/10 $). "
    "À recaler avec app.scripts.ai_report après les projets réels (docs/ia/mesure-lot-0.md).", True)
inp("ai_assist", "Coût IA moyen d'un appel assistant", 0.005, "$/appel", '0.000 "$"',
    "Haiku 5.5 : tri d'un retour mesuré à ~0,0001 $ ; marge de prudence.")
inp("util_cr", "Taux d'utilisation des crédits compris", (0.6, 0.5, 0.5), "%", PCT,
    "Bas = clients plus gros consommateurs (prudent).")
inp("util_as", "Taux d'utilisation des appels assistant compris", 0.3, "%", PCT)
inp("inc_solo", "Crédits compris — Solo", 20, "crédits/mois", NUM, "billing.py")
inp("inc_team", "Crédits compris — Équipe", 100, "crédits/mois", NUM)
inp("inc_inst", "Crédits compris — Institution", 500, "crédits/mois", NUM)
inp("inc_addon", "Crédits compris — option Rédaction", 40, "crédits/mois", NUM, "Exemple du code. À valider.")
inp("as_solo", "Appels assistant compris — Solo", 100, "appels/mois", NUM)
inp("as_team", "Appels assistant compris — Équipe", 500, "appels/mois", NUM)
inp("as_inst", "Appels assistant compris — Institution", 2000, "appels/mois", NUM)
inp("msg", "Messagerie WhatsApp/SMS par compte Institution", 20, "$/mois", USD,
    "Meta Cloud API + SMS de repli ; dépend du volume de plaintes.")
inp("host_acc", "Hébergement et stockage par compte payant", 1.0, "$/mois", USD)
inp("pay_fee", "Frais de paiement (mobile money, carte, banque)", 0.035, "% encaissé", PCT)
inp("partner_cost", "Coût de service des contrats partenaires", 0.20, "% du CA", PCT, "Support dédié, SLA.")
inp("mission_cost", "Coûts directs des missions de conseil", 0.55, "% du CA", PCT,
    "Consultants associés, per diem, transport terrain.")
inp("comm", "Commission commerciale sur nouveaux contrats partenaires", 0.10, "% an 1", PCT)
inp("consult_lag", "Délai d'encaissement des missions de conseil", 2, "mois", "0",
    "Les abonnements sont supposés encaissés le mois même (prudent : le paiement annuel d'avance "
    "améliorerait la trésorerie).")

section("Charges, impôts, investissements")
inp("social", "Charges sociales employeur", 0.165, "% du brut", PCT,
    "CNSS 13 % (pensions 5 %, prestations familiales 6,5 %, risques 1,5 %) + INPP jusqu'à 3 % + "
    "ONEM ~0,5 %. À confirmer avec le comptable.")
inp("raise", "Hausse annuelle des salaires", 0.05, "%/an", PCT)
inp("infl", "Hausse annuelle des frais généraux", 0.05, "%/an", PCT)
inp("is", "Impôt sur les sociétés (IBP)", 0.30, "% du bénéfice", PCT,
    "RDC : 30 % ; minimum 1 % du chiffre d'affaires (lois 23/052-053, en vigueur 2026). "
    "Le régime des PME peut s'appliquer au début : à vérifier.")
inp("is_min", "Impôt minimum", 0.01, "% du CA", PCT)
inp("capex_fte", "Matériel par nouveau poste (ordinateur, téléphone)", 1200, "$/poste", USD)
inp("dep", "Durée d'amortissement du matériel", 36, "mois", "0")

section("Financement")
inp("capital", "Apport des associés (capital et comptes courants)", 30000, "$", USD,
    "À valider : montant réellement disponible chez LED Initiatives SARL.", True)
inp("raise_amt", "Levée de fonds / subvention d'innovation", 150000, "$", USD,
    "À valider : business angels, fonds d'amorçage, subvention (ex. programmes d'innovation des "
    "bailleurs). Mettre 0 pour voir le besoin brut.", True)
inp("raise_m", "Mois de la levée (1 = premier mois)", 3, "mois", "0", "", True)

# --- Tableaux par année -----------------------------------------------------------------------
row += 1
row = header(hyp, row, "Hypothèses par année (scénario Moyen ; Bas et Haut via les multiplicateurs)", 9)
style(hyp.cell(row=row, column=1, value="Hypothèse"), BOLD, fill=FILL_SUB)
style(hyp.cell(row=row, column=2, value="Unité"), BOLD, fill=FILL_SUB)
for k in range(YEARS):
    c = hyp.cell(row=row, column=3 + k, value=f'="An "&{k + 1}&" ("&(YEAR($C${H["start"]})+{k})&")"')
    style(c, BOLD, fill=FILL_SUB)
style(hyp.cell(row=row, column=9, value="Source / commentaire"), BOLD, fill=FILL_SUB)
YEAR_HDR = row
row += 1


def yinp(key, label, values, unit, fmt, note="", key_assumption=False, formula=False):
    global row
    Y[key] = row
    hyp.cell(row=row, column=1, value=label).font = BOLD if formula else BLACK
    hyp.cell(row=row, column=2, value=unit).font = GREY
    for k, v in enumerate(values):
        font = BLACK if formula else BLUE
        style(hyp.cell(row=row, column=3 + k, value=v), font, fmt,
              FILL_KEY if key_assumption else None)
    hyp.cell(row=row, column=9, value=note).font = GREY
    row += 1


def ysection(title):
    global row
    style(hyp.cell(row=row, column=1, value=title), BOLD, fill=FILL_SUB)
    for j in range(2, 10):
        hyp.cell(row=row, column=j).fill = FILL_SUB
    row += 1


ysection("Nouveaux abonnés payants par mois (après essai de 14 jours)")
yinp("new_solo", "Solo", [6, 12, 18, 25, 30], "comptes/mois", NUM1,
     "Consultants MEAL indépendants, petites associations.", True)
yinp("new_team", "Équipe", [3, 6, 10, 14, 18], "comptes/mois", NUM1,
     "ONG nationales et internationales en RDC puis Afrique francophone.", True)
yinp("new_inst", "Institution", [0.3, 0.7, 1.2, 1.8, 2.5], "comptes/mois", NUM1,
     "Grandes ONG internationales, programmes multi-pays.", True)
ysection("Grands comptes et conseil")
yinp("new_partner", "Nouveaux contrats partenaires", [1, 3, 5, 7, 9], "contrats/an", NUM1, "", True)
yinp("missions", "Missions de conseil (LED Initiatives)", [4, 7, 10, 12, 14], "missions/an", NUM1, "", True)

ysection("Équipe (équivalents temps plein) et salaires bruts mensuels")
ROLES = [
    ("Direction générale (Serge)", 1500, [1, 1, 1, 1, 1]),
    ("Développeur·se full-stack senior", 1500, [1, 1, 1, 1, 1]),
    ("Développeur·se full-stack", 1000, [0, 1, 1, 2, 2]),
    ("Expert·e MEAL / produit", 1200, [0.5, 1, 1, 1, 2]),
    ("Support et réussite client", 700, [0.5, 1, 1, 2, 3]),
    ("Commercial·e et partenariats", 1000, [0.5, 1, 1, 2, 2]),
    ("Marketing et communication", 800, [0, 0.5, 1, 1, 1]),
    ("Administration et finances", 700, [0.5, 0.5, 1, 1, 1]),
]
style(hyp.cell(row=row, column=1, value="Poste"), BOLD)
style(hyp.cell(row=row, column=2, value="Brut $/mois"), BOLD)
row += 1
role_rows = []
for name, salary, fte in ROLES:
    hyp.cell(row=row, column=1, value=name).font = BLACK
    style(hyp.cell(row=row, column=2, value=salary), BLUE, USD, FILL_KEY)
    for k, v in enumerate(fte):
        style(hyp.cell(row=row, column=3 + k, value=v), BLUE, NUM1)
    hyp.cell(row=row, column=9, value="ETP par année ; salaire brut de l'an 1, à valider.").font = GREY
    role_rows.append(row)
    row += 1
first_r, last_r = role_rows[0], role_rows[-1]
yinp("fte", "Effectif total (ETP)", [f"=SUM({col(3 + k)}{first_r}:{col(3 + k)}{last_r})" for k in range(YEARS)],
     "ETP", NUM1, formula=True)
yinp("payroll", "Masse salariale chargée mensuelle",
     [f"=SUMPRODUCT($B${first_r}:$B${last_r},{col(3 + k)}{first_r}:{col(3 + k)}{last_r})"
      f"*(1+$C${H['raise']})^{k}*(1+$C${H['social']})" for k in range(YEARS)],
     "$/mois", USD, "Brut × ETP × hausse annuelle × (1 + charges sociales).", formula=True)
yinp("capex", "Achats de matériel (nouveaux postes)",
     [f"=MAX(0,{col(3 + k)}{row - 2}-{'0' if k == 0 else col(2 + k) + str(row - 2)})*$C${H['capex_fte']}"
      for k in range(YEARS)], "$/an", USD, "Payés en janvier de chaque année.", formula=True)

ysection("Frais fixes mensuels")
yinp("mkt", "Marketing (campagnes, salons, contenus, déplacements commerciaux)",
     [800, 1500, 2500, 3500, 4500], "$/mois", USD, "", True)
yinp("events", "Webinaires et conférences régionales",
     [500, 1000, 1250, 1500, 1750], "$/mois", USD,
     "Moyenne mensuelle. An 1 : un webinaire par mois et une conférence régionale (Goma) ; an 2 : webinaires "
     "et deux conférences (Kinshasa, Lubumbashi) ; ensuite pays voisins (Burundi, Rwanda, Congo).", True)
yinp("host_fix", "Hébergement de base (serveurs, sauvegardes, base démo)",
     [200, 300, 450, 600, 800], "$/mois", USD)
OVERHEADS = [
    ("Bureaux (Kinshasa, Goma)", 500),
    ("Internet, énergie, téléphone", 250),
    ("Comptabilité, juridique, assurances", 350),
    ("Déplacements et missions internes", 300),
    ("Logiciels et services (e-mail, domaine, outils)", 150),
]
oh_rows = []
for name, v in OVERHEADS:
    hyp.cell(row=row, column=1, value=name).font = BLACK
    hyp.cell(row=row, column=2, value="$/mois an 1").font = GREY
    style(hyp.cell(row=row, column=3, value=v), BLUE, USD)
    oh_rows.append(row)
    row += 1
yinp("overheads", "Frais généraux (avec hausse annuelle)",
     [f"=SUM($C${oh_rows[0]}:$C${oh_rows[-1]})*(1+$C${H['infl']})^{k}" for k in range(YEARS)],
     "$/mois", USD, formula=True)

hyp.freeze_panes = "B9"


def h(key, s):
    """Référence absolue vers l'hypothèse `key` pour le scénario `s`."""
    return f"'Hypothèses'!${SCOL[s]}${H[key]}"


def yr(key):
    """Plage C..G de l'hypothèse annuelle `key`."""
    return f"'Hypothèses'!$C${Y[key]}:$G${Y[key]}"


# =============================================================================================
# Feuilles de calcul par scénario
# =============================================================================================
FC = 3  # première colonne des mois (C)
LC = FC + MONTHS - 1
CALC_ROWS: dict[str, int] = {}
ANN_ROWS: dict[str, int] = {}
ANN_FC = 3  # colonnes annuelles C..G


def build_calc(s: str):
    ws = wb.create_sheet(f"Calc {s}")
    ws.column_dimensions["A"].width = 48
    ws.column_dimensions["B"].width = 12
    for j in range(FC, LC + 1):
        ws.column_dimensions[col(j)].width = 10
    ws["A1"] = f"Calcul mensuel — scénario {s}"
    ws["A1"].font = TITLE
    ws["A2"] = "Aucune saisie ici : tout vient de la feuille Hypothèses."
    ws["A2"].font = GREY
    R: dict[str, int] = {}
    r = 4

    def line(key, label, f, fmt=USD, bold=False, unit=""):
        nonlocal r
        R[key] = r
        ws.cell(row=r, column=1, value=label).font = BOLD if bold else BLACK
        ws.cell(row=r, column=2, value=unit).font = GREY
        for j in range(FC, LC + 1):
            c = ws.cell(row=r, column=j, value=f(j))
            style(c, BLACK, fmt, bold=bold)
            if bold:
                c.border = TOP
        r += 1

    def sub(title):
        nonlocal r
        for j in range(1, LC + 1):
            ws.cell(row=r, column=j).fill = FILL_SUB
        style(ws.cell(row=r, column=1, value=title), BOLD, fill=FILL_SUB)
        r += 1

    def c(key, j):
        return f"{col(j)}{R[key]}"

    def prev(key, j):
        return "0" if j == FC else f"{col(j - 1)}{R[key]}"

    line("m", "Mois n°", lambda j: j - FC + 1, "0")
    line("y", "Année n°", lambda j: f"=INT(({c('m', j)}-1)/12)+1", "0")
    line("date", "Mois", lambda j: f"=EDATE({h('start', s)},{c('m', j)}-1)", "mmm yy")
    line("ramp", "Montée en charge", lambda j: f"=IF({c('y', j)}=1,MIN(1,{c('m', j)}/{h('ramp', s)}),1)", PCT)
    ws.freeze_panes = ws.cell(row=r, column=FC)

    plans = [("solo", "Solo"), ("team", "Équipe"), ("inst", "Institution")]
    sub("Abonnés payants")
    for p, name in plans:
        R[f"end_{p}"] = r + 2  # référencée par la ligne des résiliations
        line(f"new_{p}", f"Nouveaux — {name}",
             lambda j, p=p: f"=INDEX({yr('new_' + p)},{c('y', j)})*{h('mult_new', s)}*{c('ramp', j)}", NUM1)
        line(f"lost_{p}", f"Résiliations — {name}",
             lambda j, p=p: f"={prev('end_' + p, j)}*{h('churn_' + p, s)}", NUM1)
        line(f"end_{p}", f"Abonnés fin de mois — {name}",
             lambda j, p=p: f"={prev('end_' + p, j)}+{c('new_' + p, j)}-{c('lost_' + p, j)}", NUM1, True)
    line("accounts", "Total comptes payants",
         lambda j: f"={c('end_solo', j)}+{c('end_team', j)}+{c('end_inst', j)}", NUM1, True)
    line("addon_n", "Comptes avec l'option Rédaction",
         lambda j: f"={c('end_solo', j)}*{h('att_solo', s)}+({c('end_team', j)}+{c('end_inst', j)})*{h('att_org', s)}",
         NUM1)
    line("credits_sold", "Crédits supplémentaires vendus",
         lambda j: "=" + "+".join(f"{c('end_' + p, j)}*{h('cr_' + p, s)}" for p, _ in plans), NUM)
    line("partner_new", "Nouveaux contrats partenaires",
         lambda j: f"=INDEX({yr('new_partner')},{c('y', j)})*{h('mult_b2b', s)}/12", "0.00")
    line("partner_n", "Contrats partenaires actifs",
         lambda j: f"={prev('partner_n', j)}*(1-{h('partner_churn', s)}/12)+{c('partner_new', j)}", "0.00")
    line("missions", "Missions de conseil",
         lambda j: f"=INDEX({yr('missions')},{c('y', j)})*{h('mult_b2b', s)}/12", "0.00")

    def price(m, a):
        return f"((1-{h('annual', s)})*{h(m, s)}+{h('annual', s)}*{h(a, s)}/12)/(1+{h('tva', s)})"

    sub("Chiffre d'affaires (hors TVA)")
    for p, name in plans:
        line(f"rev_{p}", f"Abonnements — {name}",
             lambda j, p=p: f"={c('end_' + p, j)}*{price('p_' + p + '_m', 'p_' + p + '_a')}")
    line("rev_addon", "Option Rédaction ProDoc", lambda j: f"={c('addon_n', j)}*{price('p_addon_m', 'p_addon_a')}")
    line("rev_credits", "Crédits IA supplémentaires",
         lambda j: "=(" + "+".join(f"{c('end_' + p, j)}*{h('cr_' + p, s)}*{h('p_cr_' + p, s)}" for p, _ in plans)
         + f")/(1+{h('tva', s)})")
    line("rev_saas", "Sous-total logiciel (SaaS)",
         lambda j: f"=SUM({col(j)}{R['rev_solo']}:{col(j)}{R['rev_credits']})", USD, True)
    line("rev_partner", "Contrats partenaires (licence + mise en place)",
         lambda j: f"={c('partner_n', j)}*{h('partner_val', s)}/12+{c('partner_new', j)}*{h('partner_setup', s)}")
    line("rev_consult", "Services de conseil", lambda j: f"={c('missions', j)}*{h('mission_fee', s)}")
    line("rev", "Chiffre d'affaires total",
         lambda j: f"={c('rev_saas', j)}+{c('rev_partner', j)}+{c('rev_consult', j)}", USD, True)
    line("mrr", "Revenu récurrent mensuel (MRR, SaaS + partenaires hors mise en place)",
         lambda j: f"={c('rev_saas', j)}-{c('rev_credits', j)}+{c('partner_n', j)}*{h('partner_val', s)}/12")

    sub("Coûts variables")
    line("c_ai", "IA (Anthropic) : crédits compris, assistant, option, crédits vendus",
         lambda j: "=" + "+".join(
             f"{c('end_' + p, j)}*({h('inc_' + p, s)}*{h('util_cr', s)}*{h('ai_credit', s)}"
             f"+{h('as_' + p, s)}*{h('util_as', s)}*{h('ai_assist', s)})" for p, _ in plans)
         + f"+{c('addon_n', j)}*{h('inc_addon', s)}*{h('util_cr', s)}*{h('ai_credit', s)}"
         + f"+{c('credits_sold', j)}*{h('ai_credit', s)}")
    line("c_msg", "Messagerie WhatsApp / SMS", lambda j: f"={c('end_inst', j)}*{h('msg', s)}")
    line("c_host", "Hébergement variable", lambda j: f"={c('accounts', j)}*{h('host_acc', s)}")
    line("c_pay", "Frais de paiement", lambda j: f"=({c('rev_saas', j)}+{c('rev_partner', j)})*{h('pay_fee', s)}")
    line("c_partner", "Service des contrats partenaires", lambda j: f"={c('rev_partner', j)}*{h('partner_cost', s)}")
    line("c_consult", "Coûts directs des missions", lambda j: f"={c('rev_consult', j)}*{h('mission_cost', s)}")
    line("c_comm", "Commissions commerciales",
         lambda j: f"={c('partner_new', j)}*{h('partner_val', s)}*{h('comm', s)}")
    line("cv", "Total coûts variables",
         lambda j: f"=SUM({col(j)}{R['c_ai']}:{col(j)}{R['c_comm']})", USD, True)
    line("gm", "Marge brute", lambda j: f"={c('rev', j)}-{c('cv', j)}", USD, True)
    line("gm_pct", "Taux de marge brute", lambda j: f"=IF({c('rev', j)}=0,0,{c('gm', j)}/{c('rev', j)})", PCT)

    sub("Charges fixes")
    adj = lambda j: f"IF({c('y', j)}=1,1,{h('fix_adj', s)})"  # noqa: E731
    line("f_pay", "Salaires et charges sociales", lambda j: f"=INDEX({yr('payroll')},{c('y', j)})*{adj(j)}")
    line("f_mkt", "Marketing", lambda j: f"=INDEX({yr('mkt')},{c('y', j)})*{adj(j)}")
    line("f_evt", "Webinaires et conférences régionales",
         lambda j: f"=INDEX({yr('events')},{c('y', j)})*{adj(j)}")
    line("f_host", "Hébergement de base", lambda j: f"=INDEX({yr('host_fix')},{c('y', j)})")
    line("f_oh", "Frais généraux", lambda j: f"=INDEX({yr('overheads')},{c('y', j)})")
    line("cf", "Total charges fixes", lambda j: f"=SUM({col(j)}{R['f_pay']}:{col(j)}{R['f_oh']})", USD, True)
    line("ebitda", "EBITDA (excédent brut d'exploitation)", lambda j: f"={c('gm', j)}-{c('cf', j)}", USD, True)
    line("capex", "Investissements matériel",
         lambda j: f"=IF(MOD({c('m', j)}-1,12)=0,INDEX({yr('capex')},{c('y', j)}),0)")
    line("dep", "Amortissements",
         lambda j: f"=SUM({col(max(FC, j - 35))}{R['capex']}:{col(j)}{R['capex']})/{h('dep', s)}")
    line("ebit", "Résultat d'exploitation", lambda j: f"={c('ebitda', j)}-{c('dep', j)}", USD, True)
    line("stay_pos", "Mois à partir duquel l'EBITDA reste positif (aide)",
         lambda j: f"=IF(COUNTIF({col(j)}{R['ebitda']}:{col(LC)}{R['ebitda']},\"<=0\")=0,{c('m', j)},999)", "0")

    sub("Trésorerie")
    line("cash_in_ops", "Encaissements d'exploitation",
         lambda j: f"={c('rev_saas', j)}+{c('rev_partner', j)}"
                   f"+IF({c('m', j)}>{h('consult_lag', s)},OFFSET({c('rev_consult', j)},0,-{h('consult_lag', s)}),0)")
    line("cash_out_ops", "Décaissements d'exploitation", lambda j: f"={c('cv', j)}+{c('cf', j)}")
    # La ligne « impôt payé » se réfère au bloc annuel construit plus bas (ligne connue ensuite).
    R["tax_paid"] = r
    r += 1
    line("cfo", "Flux de trésorerie avant financement",
         lambda j: f"={c('cash_in_ops', j)}-{c('cash_out_ops', j)}-{c('capex', j)}-{c('tax_paid', j)}", USD, True)
    line("fin", "Financement (apport + levée)",
         lambda j: f"=IF({c('m', j)}=1,{h('capital', s)},0)+IF({c('m', j)}={h('raise_m', s)},{h('raise_amt', s)},0)")
    line("cash_nofin", "Trésorerie cumulée sans financement",
         lambda j: f"={prev('cash_nofin', j)}+{c('cfo', j)}")
    line("cash", "Trésorerie fin de mois", lambda j: f"={prev('cash', j)}+{c('cfo', j)}+{c('fin', j)}", USD, True)

    # --- Bloc annuel ---------------------------------------------------------------------------
    r += 1
    for j in range(1, ANN_FC + YEARS):
        ws.cell(row=r, column=j).fill = FILL_H
    ws.cell(row=r, column=1, value=f"Synthèse annuelle — scénario {s}").font = H2
    for k in range(YEARS):
        cc = ws.cell(row=r, column=ANN_FC + k, value=f"=\"An {k + 1} (\"&(YEAR({h('start', s)})+{k})&\")\"")
        cc.font = H2
    ANN_HDR = r
    r += 1
    A: dict[str, int] = {}
    yrow = f"${col(FC)}${R['y']}:${col(LC)}${R['y']}"

    def ann(key, label, f, fmt=USD, bold=False):
        nonlocal r
        A[key] = r
        ws.cell(row=r, column=1, value=label).font = BOLD if bold else BLACK
        for k in range(YEARS):
            cc = ws.cell(row=r, column=ANN_FC + k, value=f(k))
            style(cc, BLACK, fmt, bold=bold)
            if bold:
                cc.border = TOP
        r += 1

    def total(src):
        return lambda k: f"=SUMIF({yrow},{k + 1},${col(FC)}${R[src]}:${col(LC)}${R[src]})"

    def eoy(src):
        return lambda k: f"={col(FC + 12 * (k + 1) - 1)}{R[src]}"

    def a(key, k):
        return f"{col(ANN_FC + k)}{A[key]}"

    ann("end_solo", "Abonnés Solo (fin d'année)", eoy("end_solo"), NUM)
    ann("end_team", "Abonnés Équipe (fin d'année)", eoy("end_team"), NUM)
    ann("end_inst", "Abonnés Institution (fin d'année)", eoy("end_inst"), NUM)
    ann("accounts", "Total comptes payants (fin d'année)", eoy("accounts"), NUM, True)
    ann("partner_n", "Contrats partenaires actifs (fin d'année)", eoy("partner_n"), NUM1)
    ann("arr", "Revenu récurrent annuel (ARR = MRR de décembre × 12)",
        lambda k: f"={col(FC + 12 * (k + 1) - 1)}{R['mrr']}*12", USD, True)
    for key, label in [("rev_solo", "Abonnements Solo"), ("rev_team", "Abonnements Équipe"),
                       ("rev_inst", "Abonnements Institution"), ("rev_addon", "Option Rédaction ProDoc"),
                       ("rev_credits", "Crédits IA supplémentaires")]:
        ann(key, label, total(key))
    ann("rev_saas", "Sous-total logiciel (SaaS)", total("rev_saas"), USD, True)
    ann("rev_partner", "Contrats partenaires", total("rev_partner"))
    ann("rev_consult", "Services de conseil", total("rev_consult"))
    ann("rev", "Chiffre d'affaires total", total("rev"), USD, True)
    ann("growth", "Croissance du chiffre d'affaires",
        lambda k: "=0" if k == 0 else f"=IF({a('rev', k - 1)}=0,0,{a('rev', k)}/{a('rev', k - 1)}-1)", PCT)
    ann("c_ai", "Coûts IA", total("c_ai"))
    ann("c_other", "Autres coûts variables",
        lambda k: f"=SUMIF({yrow},{k + 1},${col(FC)}${R['cv']}:${col(LC)}${R['cv']})-{a('c_ai', k)}")
    ann("cv", "Total coûts variables", total("cv"), USD, True)
    ann("gm", "Marge brute", total("gm"), USD, True)
    ann("gm_pct", "Taux de marge brute", lambda k: f"=IF({a('rev', k)}=0,0,{a('gm', k)}/{a('rev', k)})", PCT)
    ann("f_pay", "Salaires et charges sociales", total("f_pay"))
    ann("f_mkt", "Marketing", total("f_mkt"))
    ann("f_evt", "Webinaires et conférences régionales", total("f_evt"))
    ann("f_host", "Hébergement de base", total("f_host"))
    ann("f_oh", "Frais généraux", total("f_oh"))
    ann("cf", "Total charges fixes", total("cf"), USD, True)
    ann("ebitda", "EBITDA", total("ebitda"), USD, True)
    ann("ebitda_pct", "Marge d'EBITDA", lambda k: f"=IF({a('rev', k)}=0,0,{a('ebitda', k)}/{a('rev', k)})", PCT)
    ann("dep", "Amortissements", total("dep"))
    ann("ebit", "Résultat d'exploitation", total("ebit"), USD, True)
    ann("tax", "Impôt sur les sociétés (30 %, minimum 1 % du CA)",
        lambda k: f"=MAX({a('ebit', k)}*{h('is', s)},{a('rev', k)}*{h('is_min', s)})")
    ann("net", "Résultat net", lambda k: f"={a('ebit', k)}-{a('tax', k)}", USD, True)
    ann("net_cum", "Résultat net cumulé",
        lambda k: f"={a('net', k)}" if k == 0 else f"={col(ANN_FC + k - 1)}{r}+{a('net', k)}")
    ann("capex", "Investissements matériel", total("capex"))
    ann("fin", "Financement reçu", total("fin"))
    ann("cash", "Trésorerie fin d'année", eoy("cash"), USD, True)
    ann("fte", "Effectif (ETP)",
        lambda k: f"=INDEX({yr('fte')},{k + 1})*" + ("1" if k == 0 else h("fix_adj", s)), NUM1)
    ann("rev_fte", "Chiffre d'affaires par ETP",
        lambda k: f"=IF({a('fte', k)}=0,0,{a('rev', k)}/{a('fte', k)})")

    # Ligne « impôt payé » : l'impôt de l'année N est payé en avril de l'année N+1.
    ws.cell(row=R["tax_paid"], column=1, value="Impôt sur les sociétés payé (avril N+1)").font = BLACK
    for j in range(FC, LC + 1):
        f = (f"=IF(AND(MOD({c('m', j)}-1,12)=3,{c('y', j)}>1),"
             f"INDEX(${col(ANN_FC)}${A['tax']}:${col(ANN_FC + YEARS - 1)}${A['tax']},{c('y', j)}-1),0)")
        style(ws.cell(row=R["tax_paid"], column=j, value=f), BLACK, USD)

    # --- Indicateurs clés ------------------------------------------------------------------------
    r += 1
    for j in range(1, ANN_FC + YEARS):
        ws.cell(row=r, column=j).fill = FILL_H
    ws.cell(row=r, column=1, value="Indicateurs clés").font = H2
    r += 1
    mrow = f"${col(FC)}${R['m']}:${col(LC)}${R['m']}"

    def kpi(key, label, f, fmt):
        nonlocal r
        A[key] = r
        ws.cell(row=r, column=1, value=label).font = BLACK
        style(ws.cell(row=r, column=ANN_FC, value=f), BLACK, fmt, bold=True)
        r += 1

    rng = lambda key: f"${col(FC)}${R[key]}:${col(LC)}${R[key]}"  # noqa: E731
    kpi("be_month", "Point mort : mois à partir duquel l'EBITDA reste positif (999 = jamais sur 5 ans)",
        f"=MIN({rng('stay_pos')})", "0")
    kpi("be_date", "Point mort : date",
        f"=IF({col(ANN_FC)}{r - 1}=999,\"au-delà de 5 ans\",TEXT(EDATE({h('start', s)},{col(ANN_FC)}{r - 1}-1),\"mm/yyyy\"))",
        "@")
    kpi("need", "Besoin de financement (creux de trésorerie sans apport ni levée)",
        f"=MAX(0,-MIN({rng('cash_nofin')}))", USD)
    kpi("need_month", "Mois du creux de trésorerie (sans financement)",
        f"=INDEX({mrow},MATCH(MIN({rng('cash_nofin')}),{rng('cash_nofin')},0))", "0")
    kpi("min_cash", "Trésorerie la plus basse (avec financement prévu)", f"=MIN({rng('cash')})", USD)
    kpi("ok_cash", "Le financement prévu suffit-il ?",
        f"=IF({col(ANN_FC)}{r - 1}>=0,\"Oui\",\"Non : augmenter l'apport ou la levée\")", "@")
    arpa_m = FC + 23  # décembre de l'an 2
    kpi("arpa", "Revenu moyen par compte payant (déc. an 2, SaaS)",
        f"=IF({col(arpa_m)}{R['accounts']}=0,0,{col(arpa_m)}{R['rev_saas']}/{col(arpa_m)}{R['accounts']})", USD2)
    kpi("ai_share", "Coûts IA en % du CA logiciel (sur 5 ans)",
        f"=IF(SUM({rng('rev_saas')})=0,0,SUM({rng('c_ai')})/SUM({rng('rev_saas')}))", PCT)
    CALC_ROWS.update({f"{k}": v for k, v in R.items()})
    ANN_ROWS.update(A)
    return ws, ANN_HDR


calc_ws = {}
for s in SCEN:
    calc_ws[s] = build_calc(s)


def pick(sheet_ref_fn):
    """CHOOSE sur le scénario affiché."""
    return "=CHOOSE(" + SCEN_IDX + "," + ",".join(sheet_ref_fn(s) for s in SCEN) + ")"


# =============================================================================================
# Compte de résultat (scénario affiché)
# =============================================================================================
pl = wb.create_sheet("Compte de résultat", 1)
pl.column_dimensions["A"].width = 52
for k in range(YEARS):
    pl.column_dimensions[col(2 + k)].width = 15
pl["A1"] = "Compte de résultat prévisionnel sur 5 ans (USD)"
pl["A1"].font = TITLE
pl["A2"] = '="Scénario affiché : "&\'Hypothèses\'!C4&" (changer en Hypothèses!C4)"'
pl["A2"].font = GREY
r = 4
for j in range(1, 2 + YEARS):
    pl.cell(row=r, column=j).fill = FILL_H
pl.cell(row=r, column=1, value="Poste").font = H2
for k in range(YEARS):
    cc = pl.cell(row=r, column=2 + k, value=f"=\"An {k + 1} (\"&(YEAR('Hypothèses'!$C${H['start']})+{k})&\")\"")
    cc.font = H2
r += 1
PL_LINES = [
    ("end_solo", NUM, False), ("end_team", NUM, False), ("end_inst", NUM, False), ("accounts", NUM, True),
    ("partner_n", NUM1, False), ("arr", USD, True), None,
    ("rev_solo", USD, False), ("rev_team", USD, False), ("rev_inst", USD, False), ("rev_addon", USD, False),
    ("rev_credits", USD, False), ("rev_saas", USD, True), ("rev_partner", USD, False),
    ("rev_consult", USD, False), ("rev", USD, True), ("growth", PCT, False), None,
    ("c_ai", USD, False), ("c_other", USD, False), ("cv", USD, True), ("gm", USD, True), ("gm_pct", PCT, False),
    None, ("f_pay", USD, False), ("f_mkt", USD, False), ("f_evt", USD, False), ("f_host", USD, False), ("f_oh", USD, False),
    ("cf", USD, True), ("ebitda", USD, True), ("ebitda_pct", PCT, False), ("dep", USD, False),
    ("ebit", USD, True), ("tax", USD, False), ("net", USD, True), ("net_cum", USD, False), None,
    ("capex", USD, False), ("fin", USD, False), ("cash", USD, True), ("fte", NUM1, False), ("rev_fte", USD, False),
]
calc0 = calc_ws["Bas"][0]
for item in PL_LINES:
    if item is None:
        r += 1
        continue
    key, fmt, bold = item
    ar = ANN_ROWS[key]
    pl.cell(row=r, column=1, value=calc0.cell(row=ar, column=1).value).font = BOLD if bold else BLACK
    for k in range(YEARS):
        cl = col(ANN_FC + k)
        cc = pl.cell(row=r, column=2 + k, value=pick(lambda s, cl=cl, ar=ar: f"'Calc {s}'!{cl}{ar}"))
        style(cc, GREEN, fmt, bold=bold)
        if bold:
            cc.border = TOP
    r += 1
r += 1
pl.cell(row=r, column=1, value="Indicateurs clés").font = BOLD
r += 1
for key, fmt in [("be_date", "@"), ("need", USD), ("need_month", "0"), ("min_cash", USD), ("ok_cash", "@"),
                 ("arpa", USD2), ("ai_share", PCT)]:
    ar = ANN_ROWS[key]
    pl.cell(row=r, column=1, value=calc0.cell(row=ar, column=1).value).font = BLACK
    style(pl.cell(row=r, column=2, value=pick(lambda s, ar=ar: f"'Calc {s}'!{col(ANN_FC)}{ar}")), GREEN, fmt,
          bold=True)
    r += 1
pl.freeze_panes = "B5"

# =============================================================================================
# Trésorerie An 1 (mensuelle)
# =============================================================================================
tr = wb.create_sheet("Trésorerie An 1", 2)
tr.column_dimensions["A"].width = 46
for k in range(13):
    tr.column_dimensions[col(2 + k)].width = 11
tr["A1"] = "Plan de trésorerie mensuel — année 1 (USD)"
tr["A1"].font = TITLE
tr["A2"] = '="Scénario affiché : "&\'Hypothèses\'!C4'
tr["A2"].font = GREY
r = 4
for j in range(1, 15):
    tr.cell(row=r, column=j).fill = FILL_H
tr.cell(row=r, column=1, value="Mois").font = H2
for k in range(12):
    cc = tr.cell(row=r, column=2 + k, value=f"='Calc Moyen'!{col(FC + k)}{CALC_ROWS['date']}")
    style(cc, H2, "mmm yy")
tr.cell(row=r, column=14, value="Total an 1").font = H2
r += 1
TR_LINES = [
    ("accounts", "Comptes payants (fin de mois)", NUM1, False, False),
    ("rev", "Chiffre d'affaires (facturé)", USD, False, True),
    ("cash_in_ops", "Encaissements d'exploitation", USD, True, True),
    ("cv", "Coûts variables", USD, False, True),
    ("f_pay", "Salaires et charges sociales", USD, False, True),
    ("f_mkt", "Marketing", USD, False, True),
    ("f_evt", "Webinaires et conférences régionales", USD, False, True),
    ("f_host", "Hébergement de base", USD, False, True),
    ("f_oh", "Frais généraux", USD, False, True),
    ("capex", "Investissements matériel", USD, False, True),
    ("tax_paid", "Impôt payé", USD, False, True),
    ("cfo", "Flux avant financement", USD, True, True),
    ("fin", "Apport et levée", USD, False, True),
    ("cash", "Trésorerie fin de mois", USD, True, False),
]
for key, label, fmt, bold, tot in TR_LINES:
    rr = CALC_ROWS[key]
    tr.cell(row=r, column=1, value=label).font = BOLD if bold else BLACK
    for k in range(12):
        cl = col(FC + k)
        cc = tr.cell(row=r, column=2 + k, value=pick(lambda s, cl=cl, rr=rr: f"'Calc {s}'!{cl}{rr}"))
        style(cc, GREEN, fmt, bold=bold)
    if tot:
        style(tr.cell(row=r, column=14, value=f"=SUM(B{r}:M{r})"), BLACK, fmt, bold=True)
    r += 1
tr.freeze_panes = "B5"
cash_row_tr = r - 1
ch = LineChart()
ch.title = "Trésorerie fin de mois — an 1"
ch.y_axis.title = "USD"
ch.add_data(Reference(tr, min_col=1, max_col=13, min_row=cash_row_tr), titles_from_data=True, from_rows=True)
ch.set_categories(Reference(tr, min_col=2, max_col=13, min_row=4))
ch.height, ch.width = 8, 22
ch.roundedCorners = False
ch.legend = None
ch.x_axis.delete = False
ch.y_axis.delete = False
ch.x_axis.number_format = "mmm yy"
tr.add_chart(ch, f"A{r + 2}")

# =============================================================================================
# Point mort
# =============================================================================================
pm = wb.create_sheet("Point mort", 3)
pm.column_dimensions["A"].width = 70
pm.column_dimensions["B"].width = 16
pm.column_dimensions["C"].width = 60
pm["A1"] = "Point mort"
pm["A1"].font = TITLE
pm["A2"] = '="Scénario affiché : "&\'Hypothèses\'!C4'
pm["A2"].font = GREY
pm["A4"] = "Année de référence des charges fixes"
style(pm["B4"], BLUE, "0").value = 2
pm["C4"] = "1 à 5 : les charges fixes de cette année servent au calcul."
pm["C4"].font = GREY
r = 6
pm.cell(row=r, column=1, value="Charges fixes mensuelles de l'année choisie").font = BLACK
style(pm.cell(row=r, column=2, value="=" + pick(
    lambda s: f"INDEX('Calc {s}'!${col(ANN_FC)}${ANN_ROWS['cf']}:${col(ANN_FC + 4)}${ANN_ROWS['cf']},$B$4)")[1:]
    + "/12"), GREEN, USD)
pm.cell(row=r, column=3, value="Salaires, marketing, webinaires et conférences, hébergement de base, frais généraux.").font = GREY
r += 1
pm.cell(row=r, column=1, value="Taux de marge brute de l'année choisie").font = BLACK
style(pm.cell(row=r, column=2, value=pick(
    lambda s: f"INDEX('Calc {s}'!${col(ANN_FC)}${ANN_ROWS['gm_pct']}:${col(ANN_FC + 4)}${ANN_ROWS['gm_pct']},$B$4)")),
    GREEN, PCT)
r += 1
pm.cell(row=r, column=1, value="Chiffre d'affaires mensuel nécessaire pour couvrir les charges").font = BOLD
style(pm.cell(row=r, column=2, value="=IF(B7=0,0,B6/B7)"), BLACK, USD, fill=FILL_SUB, bold=True)
r += 1
pm.cell(row=r, column=1, value="Soit un chiffre d'affaires annuel de").font = BLACK
style(pm.cell(row=r, column=2, value="=B8*12"), BLACK, USD)
r += 2
pm.cell(row=r, column=1, value="Marge par compte et par mois (prix mensuel moyen − IA − hébergement − paiement)").font = BOLD
r += 1
sc = "C"  # marges calculées sur les hypothèses du scénario Moyen


def margin_formula(p):
    hp = lambda k: f"'Hypothèses'!${sc}${H[k]}"  # noqa: E731
    price = f"((1-{hp('annual')})*{hp('p_' + p + '_m')}+{hp('annual')}*{hp('p_' + p + '_a')}/12)/(1+{hp('tva')})"
    ai = (f"({hp('inc_' + p)}*{hp('util_cr')}*{hp('ai_credit')}+{hp('as_' + p)}*{hp('util_as')}*{hp('ai_assist')})")
    msg = f"-{hp('msg')}" if p == "inst" else ""
    return f"={price}*(1-{hp('pay_fee')})-{ai}-{hp('host_acc')}{msg}"


pm_rows = {}
for p, name in [("solo", "Solo"), ("team", "Équipe"), ("inst", "Institution")]:
    pm.cell(row=r, column=1, value=f"Marge par compte {name} (scénario Moyen)").font = BLACK
    style(pm.cell(row=r, column=2, value=margin_formula(p)), BLACK, USD2)
    pm_rows[p] = r
    r += 1
r += 1
pm.cell(row=r, column=1, value="Nombre de comptes nécessaires pour couvrir les charges fixes, si on ne vend que…").font = BOLD
r += 1
for p, name in [("solo", "Solo"), ("team", "Équipe"), ("inst", "Institution")]:
    pm.cell(row=r, column=1, value=f"… des comptes {name}").font = BLACK
    style(pm.cell(row=r, column=2, value=f"=IF(B{pm_rows[p]}<=0,0,B6/B{pm_rows[p]})"), BLACK, NUM)
    r += 1
r += 1
pm.cell(row=r, column=1, value="Point mort du scénario affiché (EBITDA durablement positif)").font = BOLD
style(pm.cell(row=r, column=2, value=pick(lambda s: f"'Calc {s}'!{col(ANN_FC)}{ANN_ROWS['be_date']}")), GREEN, "@",
      fill=FILL_SUB, bold=True)
r += 1
pm.cell(row=r, column=1, value="Comptes payants au point mort").font = BLACK
style(pm.cell(row=r, column=2, value=pick(
    lambda s: f"IF('Calc {s}'!{col(ANN_FC)}{ANN_ROWS['be_month']}=999,0,INDEX('Calc {s}'!${col(FC)}${CALC_ROWS['accounts']}:${col(LC)}${CALC_ROWS['accounts']},'Calc {s}'!{col(ANN_FC)}{ANN_ROWS['be_month']}))")),
    GREEN, NUM)

# =============================================================================================
# Scénarios
# =============================================================================================
sc_ws = wb.create_sheet("Scénarios", 4)
sc_ws.column_dimensions["A"].width = 46
for k in range(2, 17):
    sc_ws.column_dimensions[col(k)].width = 13
sc_ws["A1"] = "Comparaison des scénarios Bas / Moyen / Haut"
sc_ws["A1"].font = TITLE
sc_ws["A2"] = "Les trois scénarios sont calculés en permanence ; seules les hypothèses en B/C/D diffèrent."
sc_ws["A2"].font = GREY
r = 4
for j in range(1, 2 + 3 * YEARS):
    sc_ws.cell(row=r, column=j).fill = FILL_H
sc_ws.cell(row=r, column=1, value="Indicateur").font = H2
r += 1
sc_ws.cell(row=r, column=1, value="Année").font = BOLD
for k in range(YEARS):
    for i, s in enumerate(SCEN):
        cc = sc_ws.cell(row=r, column=2 + k * 3 + i, value=f"An {k + 1} — {s}")
        style(cc, BOLD, fill=FILL_SUB)
r += 1
SC_LINES = [("accounts", NUM), ("arr", USD), ("rev", USD), ("gm_pct", PCT), ("cf", USD), ("ebitda", USD),
            ("net", USD), ("cash", USD), ("fte", NUM1)]
sc_rows = {}
for key, fmt in SC_LINES:
    ar = ANN_ROWS[key]
    sc_ws.cell(row=r, column=1, value=calc0.cell(row=ar, column=1).value).font = BLACK
    for k in range(YEARS):
        for i, s in enumerate(SCEN):
            cc = sc_ws.cell(row=r, column=2 + k * 3 + i, value=f"='Calc {s}'!{col(ANN_FC + k)}{ar}")
            style(cc, GREEN, fmt)
    sc_rows[key] = r
    r += 1
r += 1
for j in range(1, 5):
    sc_ws.cell(row=r, column=j).fill = FILL_H
sc_ws.cell(row=r, column=1, value="Indicateurs clés").font = H2
for i, s in enumerate(SCEN):
    sc_ws.cell(row=r, column=2 + i, value=s).font = H2
r += 1
for key, fmt in [("be_date", "@"), ("need", USD), ("need_month", "0"), ("min_cash", USD), ("ok_cash", "@"),
                 ("arpa", USD2), ("ai_share", PCT)]:
    ar = ANN_ROWS[key]
    sc_ws.cell(row=r, column=1, value=calc0.cell(row=ar, column=1).value).font = BLACK
    for i, s in enumerate(SCEN):
        style(sc_ws.cell(row=r, column=2 + i, value=f"='Calc {s}'!{col(ANN_FC)}{ar}"), GREEN, fmt)
    r += 1

# Tableau compact pour le graphique : CA par année et scénario
r += 1
chart_top = r
sc_ws.cell(row=r, column=1, value="Chiffre d'affaires (USD)").font = BOLD
for i, s in enumerate(SCEN):
    sc_ws.cell(row=r, column=2 + i, value=s).font = BOLD
r += 1
for k in range(YEARS):
    sc_ws.cell(row=r, column=1, value=f"An {k + 1}").font = BLACK
    for i, s in enumerate(SCEN):
        style(sc_ws.cell(row=r, column=2 + i, value=f"='Calc {s}'!{col(ANN_FC + k)}{ANN_ROWS['rev']}"), GREEN, USD)
    r += 1
bc = BarChart()
bc.type = "col"
bc.title = "Chiffre d'affaires par scénario"
bc.y_axis.title = "USD"
bc.add_data(Reference(sc_ws, min_col=2, max_col=4, min_row=chart_top, max_row=chart_top + YEARS), titles_from_data=True)
bc.set_categories(Reference(sc_ws, min_col=1, min_row=chart_top + 1, max_row=chart_top + YEARS))
bc.height, bc.width = 8, 18
bc.roundedCorners = False
bc.legend.overlay = False
bc.x_axis.delete = False
bc.y_axis.delete = False
sc_ws.add_chart(bc, f"F{chart_top}")

# =============================================================================================
# Utilisation des fonds (24 premiers mois)
# =============================================================================================
uf = wb.create_sheet("Utilisation des fonds", 5)
uf.column_dimensions["A"].width = 58
for k in range(2, 6):
    uf.column_dimensions[col(k)].width = 15
uf["A1"] = "Utilisation des fonds sur les 24 premiers mois (USD)"
uf["A1"].font = TITLE
uf["A2"] = '="Scénario affiché : "&\'Hypothèses\'!C4'
uf["A2"].font = GREY
uf["A3"] = ("Dépenses des années 1 et 2 hors coûts variables (IA, messagerie, frais de paiement, coûts des "
            "missions), qui sont couverts par les ventes. L'apport et la levée financent ces postes en priorité.")
uf["A3"].font = GREY
uf["A3"].alignment = Alignment(wrap_text=True)
uf.row_dimensions[3].height = 30
r = 5
for j in range(1, 6):
    uf.cell(row=r, column=j).fill = FILL_H
for j, t in enumerate(["Poste", "An 1", "An 2", "24 mois", "Part"], start=1):
    uf.cell(row=r, column=j, value=t).font = H2
r += 1
ADJ = pick(lambda s: h("fix_adj", s))[1:]


def role_cost(idx, k):
    rr = role_rows[idx]
    yc = col(3 + k)
    grow = "" if k == 0 else f"*(1+'Hypothèses'!$C${H['raise']})*{ADJ}"
    return f"'Hypothèses'!$B${rr}*'Hypothèses'!{yc}${rr}*12{grow}*(1+'Hypothèses'!$C${H['social']})"


def calc_year(key, k):
    return pick(lambda s, k=k: f"'Calc {s}'!{col(ANN_FC + k)}{ANN_ROWS[key]}")[1:]


def calc_months(key, k):
    a0, a1 = col(FC + 12 * k), col(FC + 12 * k + 11)
    return pick(lambda s: f"SUM('Calc {s}'!{a0}{CALC_ROWS[key]}:{a1}{CALC_ROWS[key]})")[1:]


UF_LINES = [
    ("Salaires — produit, technique et MEAL", lambda k: "+".join(role_cost(i, k) for i in (1, 2, 3))),
    ("Salaires — direction et administration", lambda k: "+".join(role_cost(i, k) for i in (0, 7))),
    ("Commercialisation et partenariats (salaire commercial·e, commissions)",
     lambda k: role_cost(5, k) + "+" + calc_months("c_comm", k)),
    ("Support et réussite client (salaires)", lambda k: role_cost(4, k)),
    ("Marketing (salaire, campagnes, contenus, salons)",
     lambda k: role_cost(6, k) + "+" + calc_year("f_mkt", k)),
    ("Webinaires et conférences régionales", lambda k: calc_year("f_evt", k)),
    ("Hébergement, frais généraux et matériel",
     lambda k: calc_year("f_host", k) + "+" + calc_year("f_oh", k) + "+" + calc_year("capex", k)),
]
first_uf = r
for label, f in UF_LINES:
    uf.cell(row=r, column=1, value=label).font = BLACK
    for k in range(2):
        style(uf.cell(row=r, column=2 + k, value="=" + f(k)), BLACK, USD)
    style(uf.cell(row=r, column=4, value=f"=B{r}+C{r}"), BLACK, USD, bold=True)
    r += 1
last_uf = r - 1
for j in range(1, 6):
    uf.cell(row=r, column=j).border = TOP
uf.cell(row=r, column=1, value="Total des dépenses à financer").font = BOLD
for k, cl in enumerate("BCD"):
    style(uf.cell(row=r, column=2 + k, value=f"=SUM({cl}{first_uf}:{cl}{last_uf})"), BLACK, USD, bold=True)
tot_uf = r
for rr in range(first_uf, last_uf + 1):
    style(uf.cell(row=rr, column=5, value=f"=IF($D${tot_uf}=0,0,D{rr}/$D${tot_uf})"), BLACK, PCT)
r += 2
uf.cell(row=r, column=1,
        value="Part des postes prioritaires (salaires, commercialisation, support, partenariats, marketing, "
              "webinaires et conférences)").font = BOLD
uf.cell(row=r, column=1).alignment = Alignment(wrap_text=True)
uf.row_dimensions[r].height = 30
style(uf.cell(row=r, column=5, value=f"=SUM(E{first_uf}:E{last_uf - 1})"), BLACK, PCT, bold=True)
r += 1
uf.cell(row=r, column=1, value="Apport + levée prévus").font = BLACK
style(uf.cell(row=r, column=4, value=pick(lambda s: f"({h('capital', s)}+{h('raise_amt', s)})")), GREEN, USD)
fund_r = r
r += 1
uf.cell(row=r, column=1, value="Ventes des 24 premiers mois qui complètent le financement").font = BLACK
style(uf.cell(row=r, column=4, value=f"=D{tot_uf}-D{fund_r}"), BLACK, USD)
r += 2
uf.cell(row=r, column=1, value="Répartition de l'apport et de la levée (au prorata des dépenses)").font = BOLD
r += 1
for rr in range(first_uf, last_uf + 1):
    uf.cell(row=r, column=1, value=f"=A{rr}").font = BLACK
    style(uf.cell(row=r, column=4, value=f"=E{rr}*$D${fund_r}"), BLACK, USD)
    style(uf.cell(row=r, column=5, value=f"=E{rr}"), BLACK, PCT)
    r += 1
uf.freeze_panes = "B6"

# =============================================================================================
# Concurrence
# =============================================================================================
co = wb.create_sheet("Concurrence", 6)
co.column_dimensions["A"].width = 22
co.column_dimensions["B"].width = 44
co.column_dimensions["C"].width = 30
co.column_dimensions["D"].width = 50
co["A1"] = "Prix publics des concurrents (relevés en décembre 2026)"
co["A1"].font = TITLE
co["A2"] = "Repères pour situer les prix de Trasséo ; à revérifier avant toute communication."
co["A2"].font = GREY
r = 4
for j, t in enumerate(["Outil", "Prix public", "Positionnement", "Source"]):
    co.cell(row=r, column=j + 1, value=t).font = H2
    co.cell(row=r, column=j + 1).fill = FILL_H
r += 1
COMP = [
    ("ActivityInfo", "Solo dès 545 €/an (1 utilisateur) ; Programme dès 3 700 €/an (5 complets + 15 "
     "basiques) ; utilisateur supplémentaire 55–75 €/an", "Suivi d'indicateurs humanitaire (clusters)",
     "activityinfo.org/about/pricing"),
    ("KoboToolbox", "Community gratuit (ONG, 5 000 soumissions/mois) ; Professional 129–159 $/mois ; "
     "Teams 249–289 $/mois", "Collecte de données ; pas de cadre logique ni de rapports bailleurs",
     "kobotoolbox.org/pricing"),
    ("TolaData", "Tarif ONG : 49 €/mois (2 utilisateurs), 109 € (5), 199 € (10), 469 € (25) ; "
     "Lite 69 €/mois ; Essential 499 €/mois (20 utilisateurs)", "Suivi de programmes et indicateurs",
     "toladata.com/pricing"),
    ("LogAlto", "Clé en main 50 $/mois (1 utilisateur), 500 $/mois (10), anglais seulement, sans rapports ; "
     "configurée 20 000 $ d'installation + 20 000 à 35 000 $/an", "Suivi-évaluation de projets (bailleurs, ONG)",
     "logalto.com/en/pricing"),
    ("DevResults", "33 800 $ d'installation + 28 000 $/an (programme jusqu'à 5 M$), utilisateurs illimités",
     "Suivi-évaluation de portefeuilles (USAID, Banque mondiale, ONU)", "devresults.com/plans"),
    ("Trasséo", "Solo 12 $/mois ; Équipe 59 $/mois (15 membres) ; Institution 249 $/mois (illimité) ; "
     "−2 mois à l'année", "Cycle MEAL complet + IA, français, hors ligne, WhatsApp, mobile money",
     "backend/app/services/billing.py"),
]
for line_ in COMP:
    for j, v in enumerate(line_):
        cc = co.cell(row=r, column=j + 1, value=v)
        cc.font = BOLD if line_[0] == "Trasséo" else BLACK
        cc.alignment = Alignment(wrap_text=True, vertical="top")
    r += 1

# =============================================================================================
# Lisez-moi
# =============================================================================================
rd = wb.create_sheet("Lisez-moi", 0)
rd.column_dimensions["A"].width = 120
TXT = [
    ("Trasséo — modèle financier sur 5 ans (USD)", TITLE),
    ("LED Initiatives SARL (LedInX). Généré par docs/business/outils/modele_financier.py ; à lire avec "
     "docs/business/business-plan-trasseo.md.", GREY),
    ("", BLACK),
    ("Comment l'utiliser", BOLD),
    ("1. Feuille « Hypothèses » : modifiez uniquement le texte bleu. Les cellules jaunes sont à valider "
     "(capital, levée, salaires, prix de l'option Rédaction, volumes de ventes, coût IA).", BLACK),
    ("2. Choisissez le scénario affiché en Hypothèses!C4 (Bas, Moyen, Haut).", BLACK),
    ("3. « Compte de résultat » : P&L annuel, ARR, marge, EBITDA, impôt, trésorerie de fin d'année.", BLACK),
    ("4. « Trésorerie An 1 » : plan de trésorerie mois par mois de la première année.", BLACK),
    ("5. « Point mort » : chiffre d'affaires et nombre de comptes nécessaires, date du point mort.", BLACK),
    ("6. « Scénarios » : les trois scénarios côte à côte (calculés en permanence).", BLACK),
    ("7. « Calc Bas / Moyen / Haut » : calcul détaillé sur 60 mois. Aucune saisie à y faire.", BLACK),
    ("8. « Utilisation des fonds » : dépenses des 24 premiers mois par poste et répartition de l'apport et "
     "de la levée.", BLACK),
    ("9. « Concurrence » : prix publics des outils comparables.", BLACK),
    ("", BLACK),
    ("Codes couleur", BOLD),
    ("Bleu = hypothèse saisie · Noir = calcul · Vert = lien vers une autre feuille · Fond jaune = à valider.", BLACK),
    ("", BLACK),
    ("Principales simplifications", BOLD),
    ("• Les abonnements sont encaissés le mois où ils sont reconnus (le paiement annuel d'avance, plus "
     "favorable, n'est pas compté).", BLACK),
    ("• Les prix sont ceux du code (TVA 0 %, prix TTC). Si la TVA de 16 % s'applique, saisissez-la : le "
     "chiffre d'affaires net baisse à prix affiché constant.", BLACK),
    ("• Le coût IA est une estimation en attendant la mesure réelle (docs/ia/mesure-lot-0.md).", BLACK),
    ("• L'impôt sur les sociétés de l'année N est payé en avril N+1 ; minimum 1 % du chiffre d'affaires.", BLACK),
    ("• Pas de TVA déductible, de crédit fournisseur ni de remboursement d'emprunt.", BLACK),
]
for i, (t, f) in enumerate(TXT, start=1):
    cc = rd.cell(row=i, column=1, value=t)
    cc.font = f
    cc.alignment = Alignment(wrap_text=True)

for ws in wb.worksheets:
    ws.sheet_view.showGridLines = False
    for rr in ws.iter_rows():
        for cell in rr:
            if cell.font and cell.font.name != FONT:
                cell.font = Font(name=FONT, bold=cell.font.bold, italic=cell.font.italic,
                                 color=cell.font.color, size=cell.font.size)

hyp[f"C{H['ai_credit']}"].comment = Comment(
    "Ordre de grandeur : une génération de TdR ≈ 20 000 jetons d'entrée + 8 000 de sortie sur Sonnet 5.5 "
    "≈ 0,12 $ ; une extraction de cadre logique ≈ 50 000 + 5 000 sur Opus 5.5 ≈ 0,30 $.", "Trasséo")

out = sys.argv[1] if len(sys.argv) > 1 else "docs/business/Trasseo-modele-financier.xlsx"
wb.save(out)
print(out)

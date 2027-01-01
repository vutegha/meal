/**
 * Référencement du site public : titre et description de chaque page, en français et en
 * anglais. Repris à la construction (scripts/prerender.mjs écrit une page HTML complète par
 * adresse, lue par Google sans JavaScript) et dans le navigateur (titre de l'onglet quand on
 * passe d'une page à l'autre).
 *
 * Règles de rédaction : titre de 60 signes au plus, description de 155 signes au plus ; la
 * marque s'écrit « Trasséo » ; les fonctions d'IA sont présentées comme une proposition faite
 * à l'utilisateur.
 */

/** Adresse publique de référence du site (balises canonical, sitemap, données structurées). */
export const SITE_URL = "https://traceo.ledinitiatives.com";

export type SeoLanguage = "fr" | "en";

export interface PageSeo {
  title: string;
  description: string;
}

/** Pages publiques à indexer, dans l'ordre du sitemap. */
export const SEO_PAGES: Record<string, Record<SeoLanguage, PageSeo>> = {
  "/": {
    fr: {
      title: "Trasséo · Logiciel MEAL de suivi-évaluation pour ONG",
      description:
        "Cadre logique, indicateurs, budget, collecte hors ligne, plaintes et leçons apprises : le suivi-évaluation (MEAL) de vos projets dans Trasséo.",
    },
    en: {
      title: "Trasséo · MEAL software for NGOs and companies",
      description:
        "Logframe, indicators, budget, offline data collection, feedback and lessons learned: Trasséo brings your project monitoring and evaluation (MEAL) into one tool.",
    },
  },
  "/fonctionnalites": {
    fr: {
      title: "Fonctionnalités · Trasséo, suivi-évaluation de projets",
      description:
        "Cadre logique, indicateurs, TdR, collecte mobile hors ligne, rapports aux bailleurs, plaintes : toutes les fonctionnalités de Trasséo.",
    },
    en: {
      title: "Features · Trasséo, project monitoring and evaluation",
      description:
        "Logframe, indicators, terms of reference, offline mobile data collection, donor reports, complaints handling: every Trasséo feature.",
    },
  },
  "/tarifs": {
    fr: {
      title: "Formules · Trasséo, logiciel MEAL pour ONG",
      description:
        "Formules Trasséo pour consultants, ONG et entreprises : Solo, Pro, Équipe et Organisation, gratuites pendant le lancement, toutes fonctionnalités comprises.",
    },
    en: {
      title: "Plans · Trasséo, MEAL software for NGOs",
      description:
        "Trasséo plans for consultants, NGOs and companies: Solo, Pro, Team and Organisation, free during the launch, every feature included.",
    },
  },
  "/securite": {
    fr: {
      title: "Sécurité et hébergement · Trasséo",
      description:
        "Hébergement, chiffrement, contrôle des accès, protection des données personnelles, usage de l'IA et engagements de service de Trasséo.",
    },
    en: {
      title: "Security and hosting · Trasséo",
      description:
        "Hosting, encryption, access control, personal data protection, AI use and service commitments at Trasséo.",
    },
  },
  "/pour-qui": {
    fr: {
      title: "Pour qui ? · Trasséo pour ONG, bailleurs et entreprises",
      description:
        "Chargés MEAL, coordinateurs de projets, ONG locales et internationales, bailleurs, entreprises : comment Trasséo s'adapte à votre façon de suivre vos projets.",
    },
    en: {
      title: "Who is it for? · Trasséo for NGOs, donors and companies",
      description:
        "MEAL officers, project coordinators, local and international NGOs, donors and companies: how Trasséo fits the way you monitor your projects.",
    },
  },
  "/services": {
    fr: {
      title: "Services de conseil MEAL · LED Initiatives et Trasséo",
      description:
        "Dispositif MEAL sur mesure, rédaction de projets, évaluations, études d'impact, formation et conduite du changement, en RDC et à distance. Demandez un devis.",
    },
    en: {
      title: "MEAL consulting services · LED Initiatives and Trasséo",
      description:
        "Tailored MEAL systems, proposal writing, evaluations, impact studies, training and change management, in the DRC and remotely. Request a quote.",
    },
  },
  "/confidentialite": {
    fr: {
      title: "Politique de confidentialité · Trasséo",
      description:
        "Comment Trasséo protège les données personnelles des utilisateurs et des personnes suivies dans les projets.",
    },
    en: {
      title: "Privacy policy · Trasséo",
      description:
        "How Trasséo protects the personal data of its users and of the people followed in projects.",
    },
  },
  "/mentions-legales": {
    fr: {
      title: "Mentions légales · Trasséo",
      description: "Éditeur, hébergement et contact du site Trasséo.",
    },
    en: {
      title: "Legal notice · Trasséo",
      description: "Publisher, hosting and contact details of the Trasséo website.",
    },
  },
  "/conditions-generales": {
    fr: {
      title: "Conditions générales · Trasséo",
      description: "Conditions générales d'utilisation et de vente de la plateforme Trasséo.",
    },
    en: {
      title: "Terms and conditions · Trasséo",
      description: "Terms of use and sale of the Trasséo platform.",
    },
  },
  "/licence": {
    fr: {
      title: "Licence d'utilisation · Trasséo",
      description: "Licence d'utilisation du logiciel Trasséo.",
    },
    en: {
      title: "Licence · Trasséo",
      description: "Licence for the use of the Trasséo software.",
    },
  },
};

/** Métadonnées d'une adresse publique, ou rien pour les pages de l'application. */
export function pageSeo(path: string, language: string): PageSeo | null {
  const page = SEO_PAGES[path.replace(/(.)\/$/, "$1")];
  if (!page) return null;
  return page[language === "en" ? "en" : "fr"];
}

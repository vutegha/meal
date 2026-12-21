import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import { fr } from "./fr";

/** Langues de l'interface ; le français est la langue par défaut. */
export const LANGUAGES = ["fr", "en", "sw", "ln", "pt"] as const;
export type Language = (typeof LANGUAGES)[number];
export const DEFAULT_LANGUAGE: Language = "fr";
/** Langues proposées partout (site public, espaces, back-office) : français et anglais
 * seulement depuis le lancement (choix de Serge, 21 décembre 2026). Les traductions swahili,
 * lingala et portugais restent dans le code, non proposées tant qu'elles ne sont pas relues ;
 * les questionnaires de collecte gardent leurs propres langues (`FORM_LANGUAGES`). */
export const SITE_LANGUAGES: readonly Language[] = ["fr", "en"];
export const OFFERED_LANGUAGES = SITE_LANGUAGES;
/** Nom de chaque langue dans sa propre langue, pour le sélecteur. */
export const LANGUAGE_NAMES: Record<Language, string> = {
  fr: "Français",
  en: "English",
  sw: "Kiswahili",
  ln: "Lingála",
  pt: "Português",
};
/** Langue de repli pour les textes non traduits. */
const FALLBACKS: Record<string, Language[]> = { pt: ["en", "fr"], default: ["fr"] };

const STORAGE_KEY = "wemeal.language";

export function isLanguage(value: unknown): value is Language {
  return typeof value === "string" && (LANGUAGES as readonly string[]).includes(value);
}

/** Langue choisie sur cet appareil (sinon le français). */
export function storedLanguage(): Language {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    return isLanguage(saved) ? saved : DEFAULT_LANGUAGE;
  } catch {
    return DEFAULT_LANGUAGE;
  }
}

/** Traduction hors composant React (messages d'erreur du client de l'API). */
export function translate(key: string, options?: Record<string, unknown>): string {
  return i18n.t(key, options);
}

/** Langue affichée en ce moment (celle envoyée à l'API dans Accept-Language). */
export function currentLanguage(): Language {
  return isLanguage(i18n.language) ? i18n.language : DEFAULT_LANGUAGE;
}

// Seul le français, langue par défaut, part avec l'application. L'anglais est un fichier à
// part, chargé seulement si on le demande (`setLanguage("en")`).
void i18n.use(initReactI18next).init({
  resources: { fr: { translation: fr } },
  lng: DEFAULT_LANGUAGE,
  fallbackLng: FALLBACKS,
  interpolation: { escapeValue: false },
});

const loaders: Record<string, () => Promise<Record<string, unknown>>> = {
  en: () => import("./en").then((m) => m.en),
  sw: () => import("./sw").then((m) => m.sw),
  ln: () => import("./ln").then((m) => m.ln),
  pt: () => import("./pt").then((m) => m.pt),
};

/** Change la langue de l'interface et la retient sur l'appareil. */
export async function setLanguage(lng: string): Promise<void> {
  // Langue non proposée (ancien choix en swahili, lingala ou portugais) : le français.
  const language = isLanguage(lng) && OFFERED_LANGUAGES.includes(lng) ? lng : DEFAULT_LANGUAGE;
  // La langue et ses langues de repli (le portugais se replie sur l'anglais).
  for (const code of [language, ...(FALLBACKS[language] ?? [])])
    if (!i18n.hasResourceBundle(code, "translation") && loaders[code])
      i18n.addResourceBundle(code, "translation", await loaders[code](), true, true);
  await i18n.changeLanguage(language);
  if (typeof document !== "undefined") document.documentElement.lang = language;
  try {
    localStorage.setItem(STORAGE_KEY, language);
  } catch {
    // stockage indisponible (navigation privée) : la langue vaut pour cette visite
  }
}

/** Au démarrage : la langue retenue sur l'appareil, chargée avant le premier affichage. */
export async function initLanguage(): Promise<void> {
  // `?lang=en` : adresse de la version anglaise des pages publiques (liens hreflang lus par
  // Google). Elle prime sur la langue retenue et devient celle de l'appareil.
  let requested: string | null = null;
  try {
    requested = new URLSearchParams(window.location.search).get("lang");
  } catch {
    // hors navigateur
  }
  if (isLanguage(requested)) {
    await setLanguage(requested).catch(() => undefined);
    return;
  }
  const language = storedLanguage();
  if (language !== DEFAULT_LANGUAGE) await setLanguage(language).catch(() => undefined);
}

export default i18n;

import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import { fr } from "./fr";

/** Langues de l'interface ; le français est la langue par défaut. */
export const LANGUAGES = ["fr", "en"] as const;
export type Language = (typeof LANGUAGES)[number];
export const DEFAULT_LANGUAGE: Language = "fr";
/** Nom de chaque langue dans sa propre langue, pour le sélecteur. */
export const LANGUAGE_NAMES: Record<Language, string> = { fr: "Français", en: "English" };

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
  fallbackLng: DEFAULT_LANGUAGE,
  interpolation: { escapeValue: false },
});

const loaders: Record<string, () => Promise<Record<string, unknown>>> = {
  en: () => import("./en").then((m) => m.en),
};

/** Change la langue de l'interface et la retient sur l'appareil. */
export async function setLanguage(lng: string): Promise<void> {
  const language = isLanguage(lng) ? lng : DEFAULT_LANGUAGE;
  if (!i18n.hasResourceBundle(language, "translation") && loaders[language])
    i18n.addResourceBundle(language, "translation", await loaders[language](), true, true);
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

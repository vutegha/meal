import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { currentLanguage, type Language, LANGUAGE_NAMES, LANGUAGES, setLanguage } from "@/i18n";
import { api, type Me } from "@/lib/api";
import { meQuery } from "@/lib/queries";
import { tokenStore } from "@/lib/tokens";
import { cn } from "@/lib/utils";

/**
 * Choix de la langue de l'interface (FR / EN, et SW / LN / PT pour les écrans de terrain). Retenu sur l'appareil et, pour une personne
 * connectée, dans son profil : elle retrouve sa langue sur ses autres appareils, et ses e-mails
 * et reçus partent dans cette langue.
 */
export function LanguageSwitcher({
  tone = "light",
  className,
  languages = LANGUAGES,
}: {
  tone?: "light" | "dark";
  className?: string;
  // Le site public et le back-office n'existent qu'en français et en anglais.
  languages?: readonly Language[];
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const active = currentLanguage();

  const choose = async (language: Language) => {
    if (language === active) return;
    await setLanguage(language);
    // Textes venus du serveur (sections intégrées, messages d'état) : à relire dans la langue.
    void queryClient.invalidateQueries();
    if (!tokenStore.get()) return;
    try {
      const me = await api.updateMe({ language });
      queryClient.setQueryData<Me>(meQuery.queryKey, me);
    } catch {
      // Hors ligne : la langue vaut sur cet appareil, le profil suivra au prochain choix.
    }
  };

  return (
    <div
      role="group"
      aria-label={t("language.label")}
      className={cn(
        "inline-flex items-center rounded-md border p-0.5 text-xs font-semibold",
        tone === "dark" ? "border-slate-700" : "border-slate-200 bg-white",
        className,
      )}
    >
      {languages.map((language) => (
        <button
          key={language}
          type="button"
          lang={language}
          title={LANGUAGE_NAMES[language]}
          aria-label={LANGUAGE_NAMES[language]}
          aria-pressed={language === active}
          onClick={() => void choose(language)}
          className={cn(
            "rounded px-2 py-1 uppercase transition-colors",
            language === active
              ? tone === "dark"
                ? "bg-slate-700 text-white"
                : "bg-brand-700 text-white"
              : tone === "dark"
                ? "text-slate-400 hover:text-white"
                : "text-slate-600 hover:bg-slate-100",
          )}
        >
          {language}
        </button>
      ))}
    </div>
  );
}

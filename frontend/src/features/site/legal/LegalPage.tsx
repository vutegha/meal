import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { publisherQuery } from "@/lib/publisher";

import { SiteLayout } from "../SiteLayout";
import { fillPublisher } from "./fill";
import { LegalMarkdown } from "./markdown";

type LegalDocument = "mentions-legales" | "cgu" | "licence";

// Un fichier Markdown par langue : `legal/<langue>/<document>.md`, chargé à la demande. Une
// langue sans traduction retombe sur le français, qui fait foi.
const sources = import.meta.glob<string>("./*/*.md", { query: "?raw", import: "default" });

async function loadDocument(document: LegalDocument, language: string) {
  const translated = sources[`./${language}/${document}.md`];
  if (translated) return { text: await translated(), language };
  return { text: await sources[`./fr/${document}.md`](), language: "fr" };
}

/** Texte juridique du site public (mentions légales, CGU, licence d'utilisation). */
export function LegalPage({ document }: { document: LegalDocument }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? i18n.language ?? "fr";
  const [loaded, setLoaded] = useState<{ key: string; text: string; language: string }>();
  const key = `${language}/${document}`;
  const publisher = useQuery(publisherQuery);

  useEffect(() => {
    let active = true;
    void loadDocument(document, language).then((result) => {
      if (active) setLoaded({ key, ...result });
    });
    return () => {
      active = false;
    };
  }, [document, language, key]);

  const current = loaded?.key === key && !publisher.isPending ? loaded : undefined;
  return (
    <SiteLayout>
      <article className="mx-auto max-w-3xl px-4 py-14">
        {current && current.language !== language && (
          <p className="mb-6 rounded-md bg-slate-100 p-3 text-sm text-slate-600">
            {t("site.legal.frenchOnly")}
          </p>
        )}
        {current ? (
          <LegalMarkdown source={fillPublisher(current.text, publisher.data)} />
        ) : (
          <p className="text-slate-500">{t("common.loading")}</p>
        )}
      </article>
    </SiteLayout>
  );
}

export function LegalNoticePage() {
  return <LegalPage document="mentions-legales" />;
}

export function TermsPage() {
  return <LegalPage document="cgu" />;
}

export function LicencePage() {
  return <LegalPage document="licence" />;
}

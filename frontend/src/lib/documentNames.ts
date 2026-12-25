import type { TFunction } from "i18next";

import type { DocumentKey } from "./api";

/** « le rapport d'activité et la liste de présence » : documents nommés dans une phrase. */
export const documentNames = (t: TFunction, keys: DocumentKey[], language: string) =>
  new Intl.ListFormat(language, { type: "conjunction" }).format(
    keys.map((key) => t(`expectedDocs.inSentence.${key}`)),
  );

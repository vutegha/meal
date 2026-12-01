import { Link } from "@tanstack/react-router";
import { Fragment, type ReactNode } from "react";

import { parseBlocks } from "./parse";

/**
 * Rendu d'un texte juridique écrit dans un Markdown réduit : titres `#` à `###`, paragraphes,
 * listes `- ` et `1. `, tableaux simples, `**gras**`, liens `[texte](/chemin)` et passages
 * `[à compléter]`, surlignés tant qu'ils restent dans le texte. Les textes viennent du dépôt,
 * jamais d'un utilisateur : pas d'HTML brut, donc rien à assainir.
 */

const INLINE = /(\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\)|\[[^\]]+\]|`[^`]+`)/g;

export function Inline({ text }: { text: string }) {
  const parts = text.split(INLINE).filter(Boolean);
  return (
    <>
      {parts.map((part, index) => {
        let node: ReactNode = part;
        const link = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(part);
        if (part.startsWith("**") && part.endsWith("**")) {
          node = <strong className="font-semibold text-slate-900">{part.slice(2, -2)}</strong>;
        } else if (link) {
          const [, label, href] = link;
          node = href.startsWith("/") ? (
            <Link to={href} className="font-medium text-brand-700 hover:underline">
              {label}
            </Link>
          ) : (
            <a href={href} className="font-medium text-brand-700 hover:underline">
              {label}
            </a>
          );
        } else if (part.startsWith("[") && part.endsWith("]")) {
          node = (
            <mark className="rounded bg-mango-100 px-1 text-ink" data-placeholder>
              {part}
            </mark>
          );
        } else if (part.startsWith("`") && part.endsWith("`")) {
          node = part.slice(1, -1);
        }
        return <Fragment key={index}>{node}</Fragment>;
      })}
    </>
  );
}

export function LegalMarkdown({ source }: { source: string }) {
  return (
    <div className="space-y-4 leading-relaxed text-slate-700">
      {parseBlocks(source).map((block, index) => {
        switch (block.kind) {
          case "heading":
            if (block.level === 1)
              return (
                <h1 key={index} className="text-3xl font-bold tracking-tight text-slate-900">
                  <Inline text={block.text} />
                </h1>
              );
            if (block.level === 2)
              return (
                <h2 key={index} className="pt-6 text-xl font-semibold text-slate-900">
                  <Inline text={block.text} />
                </h2>
              );
            return (
              <h3 key={index} className="pt-2 font-semibold text-slate-900">
                <Inline text={block.text} />
              </h3>
            );
          case "list": {
            const Tag = block.ordered ? "ol" : "ul";
            return (
              <Tag
                key={index}
                className={`space-y-1 pl-6 ${block.ordered ? "list-decimal" : "list-disc"}`}
              >
                {block.items.map((item, n) => (
                  <li key={n}>
                    <Inline text={item} />
                  </li>
                ))}
              </Tag>
            );
          }
          case "table":
            return (
              <div key={index} className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-sm">
                  <thead>
                    <tr>
                      {block.head.map((cell, n) => (
                        <th key={n} className="border-b border-slate-300 p-2 font-semibold">
                          <Inline text={cell} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, r) => (
                      <tr key={r}>
                        {row.map((cell, n) => (
                          <td key={n} className="border-b border-slate-200 p-2 align-top">
                            <Inline text={cell} />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          default:
            return (
              <p key={index}>
                <Inline text={block.text} />
              </p>
            );
        }
      })}
    </div>
  );
}

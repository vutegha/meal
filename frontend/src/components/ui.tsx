/**
 * Composants de formulaire de l'application, assemblés à partir des primitives shadcn/ui de
 * `components/ui/` (mêmes conventions : `cn`, variantes `cva`).
 */
import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";
import { useId } from "react";

import { Button as BaseButton, type ButtonProps } from "./ui/button";
import { Card as BaseCard, CardTitle } from "./ui/card";
import { Input, NativeSelect } from "./ui/input";
import { Label } from "./ui/label";
import { cn } from "@/lib/utils";

export { Badge } from "./ui/badge";

export function Field({
  label,
  hint,
  error,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string; error?: string }) {
  const id = useId();
  const errorId = `${id}-error`;
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        {...props}
      />
      {error && (
        <p id={errorId} role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      {hint && <p className="text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function Select({
  label,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { label: string; children: ReactNode }) {
  const id = useId();
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{label}</Label>
      <NativeSelect id={id} {...props}>
        {children}
      </NativeSelect>
    </div>
  );
}

const VARIANTS = {
  primary: "default",
  ghost: "ghost",
  outline: "outline",
  danger: "destructive",
} as const;

export function Button({
  variant = "primary",
  ...props
}: Omit<ButtonProps, "variant"> & { variant?: keyof typeof VARIANTS }) {
  return <BaseButton variant={VARIANTS[variant]} {...props} />;
}

export function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <BaseCard>
      {title && <CardTitle>{title}</CardTitle>}
      {children}
    </BaseCard>
  );
}

/** Choix d'un fichier : un bouton traduit plutôt que le contrôle du navigateur (« Choose File »
 * en anglais sur certains systèmes). */
export function FileButton({
  label,
  accept,
  disabled,
  multiple = false,
  onFile,
  onFiles,
}: {
  label: string;
  accept?: string;
  disabled?: boolean;
  /** Plusieurs fichiers d'un coup (ex. .shp + .dbf + .prj) : reçus par `onFiles`. */
  multiple?: boolean;
  onFile?: (file: File) => void;
  onFiles?: (files: File[]) => void;
}) {
  return (
    <label
      className={cn(
        "inline-flex cursor-pointer items-center rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 shadow-sm hover:bg-slate-50 focus-within:ring-2 focus-within:ring-brand-500/30",
        disabled && "cursor-not-allowed opacity-50",
      )}
    >
      {label}
      <input
        type="file"
        accept={accept}
        disabled={disabled}
        multiple={multiple}
        className="sr-only"
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          if (files.length && onFiles) onFiles(files);
          else if (files[0] && onFile) onFile(files[0]);
          event.target.value = "";
        }}
      />
    </label>
  );
}

export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-sm text-red-700">
      {error instanceof Error ? error.message : String(error)}
    </p>
  );
}

/** Pagination d'une liste longue : « 51–100 sur 3 000 », page précédente et suivante. */
export function Pager({
  total,
  offset,
  limit,
  onChange,
  labels,
}: {
  total: number;
  offset: number;
  limit: number;
  onChange: (offset: number) => void;
  labels: { range: string; previous: string; next: string };
}) {
  if (total <= limit && offset === 0) return null;
  return (
    <nav className="mt-3 flex items-center gap-3 text-sm text-slate-600" aria-label={labels.range}>
      <span className="flex-1">{labels.range}</span>
      <Button
        variant="ghost"
        disabled={offset === 0}
        onClick={() => onChange(Math.max(0, offset - limit))}
      >
        {labels.previous}
      </Button>
      <Button
        variant="ghost"
        disabled={offset + limit >= total}
        onClick={() => onChange(offset + limit)}
      >
        {labels.next}
      </Button>
    </nav>
  );
}

/** En-tête d'une page : surtitre, titre, présentation et actions, posés sur le fond de la page. */
export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
  children,
}: {
  eyebrow?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <p className="text-xs font-semibold tracking-wider text-brand-700 uppercase">{eyebrow}</p>
        )}
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 sm:text-[1.75rem]">
          {title}
        </h1>
        {description && (
          <div className="mt-1.5 max-w-2xl text-sm leading-relaxed text-slate-600">
            {description}
          </div>
        )}
        {children}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

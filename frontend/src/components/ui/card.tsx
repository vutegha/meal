import type { HTMLAttributes } from "react";

import { cn } from "@/lib/utils";

export function Card({ className, ...props }: HTMLAttributes<HTMLElement>) {
  return (
    <section
      className={cn(
        "rounded-xl border border-slate-200/80 bg-white p-5 shadow-[0_1px_2px_rgba(23,36,42,0.04),0_1px_3px_rgba(23,36,42,0.06)] sm:p-6",
        className,
      )}
      {...props}
    />
  );
}

export function CardTitle({ className, ...props }: HTMLAttributes<HTMLHeadingElement>) {
  return (
    <h2
      className={cn("mb-4 text-base font-semibold tracking-tight text-slate-900", className)}
      {...props}
    />
  );
}

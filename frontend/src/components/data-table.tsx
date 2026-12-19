/**
 * One list component for every table in the app.
 *
 * It measures its OWN width (a CSS container query), not the screen's, so it
 * behaves the same whether the sidebar is open or closed:
 *   narrower than ~42rem  -> a stacked card list (easy to read and tap on phones)
 *   wider                 -> a real table; less important columns appear only
 *                            when there is room ("hideBelow").
 */
import Link from "next/link";
import { ChevronRight } from "lucide-react";

import { cn } from "@/lib/utils";

export type Column<T> = {
  key: string;
  header: React.ReactNode;
  cell: (row: T) => React.ReactNode;
  /** Hide this column when the table is narrower than this. */
  hideBelow?: "md" | "lg";
  align?: "left" | "right";
  className?: string;
};

const HIDE = { md: "hidden @4xl/table:table-cell", lg: "hidden @5xl/table:table-cell" };

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  mobileRow,
  rowHref,
  caption,
  footer,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  /** How one row looks as a card on narrow widths. */
  mobileRow: (row: T) => React.ReactNode;
  /** Makes the whole row a link. */
  rowHref?: (row: T) => string | undefined;
  caption: string;
  footer?: React.ReactNode;
}) {
  return (
    <div className="@container/table min-w-0">
      {/* Narrow: card list */}
      <ul className="divide-y @2xl/table:hidden" aria-label={caption}>
        {rows.map((row) => {
          const href = rowHref?.(row);
          return (
            <li key={rowKey(row)}>
              {href ? (
                <Link
                  href={href}
                  className="flex items-center gap-3 px-4 py-3.5 transition-colors hover:bg-muted/60 focus-visible:bg-muted/60 focus-visible:outline-none sm:px-5"
                >
                  <div className="min-w-0 flex-1">{mobileRow(row)}</div>
                  <ChevronRight className="size-4 shrink-0 text-subtle-foreground" aria-hidden />
                </Link>
              ) : (
                <div className="px-4 py-3.5 sm:px-5">{mobileRow(row)}</div>
              )}
            </li>
          );
        })}
      </ul>

      {/* Wide: table */}
      <div className="hidden overflow-x-auto @2xl/table:block">
        <table className="w-full border-collapse text-left text-sm">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="border-b bg-muted/50">
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  className={cn(
                    "px-4 py-2.5 text-xs font-semibold tracking-wide whitespace-nowrap text-muted-foreground uppercase first:pl-5 last:pr-5",
                    col.align === "right" && "text-right",
                    col.hideBelow && HIDE[col.hideBelow],
                    col.className,
                  )}
                >
                  {col.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y">
            {rows.map((row) => {
              const href = rowHref?.(row);
              return (
                <tr key={rowKey(row)} className={cn("transition-colors hover:bg-muted/40", href && "relative")}>
                  {columns.map((col, i) => (
                    <td
                      key={col.key}
                      className={cn(
                        "px-4 py-3 align-middle first:pl-5 last:pr-5",
                        col.align === "right" && "text-right",
                        col.hideBelow && HIDE[col.hideBelow],
                        col.className,
                      )}
                    >
                      {href && i === 0 ? (
                        // The first cell's link stretches over the whole row (see "after:" classes).
                        <Link
                          href={href}
                          className="outline-none after:absolute after:inset-0 focus-visible:after:ring-[3px] focus-visible:after:ring-ring/40 focus-visible:after:ring-inset"
                        >
                          {col.cell(row)}
                        </Link>
                      ) : (
                        <div className={cn(href && "relative z-10 w-fit", col.align === "right" && "ml-auto")}>
                          {col.cell(row)}
                        </div>
                      )}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {footer}
    </div>
  );
}

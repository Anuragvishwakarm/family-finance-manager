"use client";

/**
 * Reports (design 2.12 / 2.13). Pick a report and a period; the page shows the
 * same numbers that go into the PDF, Excel and CSV files, because the server
 * builds one report object and every format renders it.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChartColumn, Download, FileSpreadsheet, FileText, Hash, Sheet } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";

import { DataTable, type Column } from "@/components/data-table";
import { FormField } from "@/components/form-field";
import { PageHeader, Section } from "@/components/layout/page-header";
import { Segmented } from "@/components/money/segmented";
import { StatCard } from "@/components/stat-card";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import {
  reportApi,
  type ExportFormat,
  type ExportJob,
  type ReportCell,
  type ReportKind,
  type ReportParams,
  type ReportSection,
  type ReportSpec,
} from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { formatINR, monthLabel, monthRange, moneyKeys, shiftMonth, shortDate, todayISO } from "@/lib/money";
import { cn } from "@/lib/utils";

type Period = "month" | "last-month" | "fy" | "last-fy" | "custom";

export default function ReportsPage() {
  return (
    <Suspense fallback={<ListSkeleton />}>
      <Reports />
    </Suspense>
  );
}

/** Start and end of the financial year that contains `iso` (India: April to March). */
function fyRange(iso: string, startMonth: number, back = 0) {
  const [y, m] = iso.split("-").map(Number);
  const startYear = (m >= startMonth ? y : y - 1) - back;
  const from = `${startYear}-${String(startMonth).padStart(2, "0")}-01`;
  const { to } = monthRange(shiftMonth(from, 11));
  return { from, to };
}

function fyLabel(from: string) {
  const y = Number(from.slice(0, 4));
  return from.slice(5, 7) === "01" ? String(y) : `FY ${y}-${String(y + 1).slice(2)}`;
}

/** How one value reads on screen. Blank stays blank (e.g. savings % with no income). */
export function showCell(value: ReportCell, kind: ReportKind, whole = false) {
  if (value === null || value === "") return "–";
  if (kind === "money") {
    if (typeof value === "string" && Number.isNaN(Number(value))) return value;
    const n = Number(value);
    return n < 0 ? `−${formatINR(-n, { whole })}` : formatINR(n, { whole });
  }
  if (kind === "percent") return `${Number(value) < 0 ? "\u2212" : ""}${Math.abs(Number(value)).toFixed(1)}%`;
  if (kind === "date") return /^\d{4}-\d{2}-\d{2}$/.test(String(value)) ? shortDate(String(value)) : String(value);
  if (kind === "month") return /^\d{4}-\d{2}/.test(String(value)) ? monthLabel(String(value), "short") : String(value);
  return String(value);
}

/** Year-long reports open on the financial year; the rest on this month. */
function defaultPeriod(key: string): Period {
  return ["yearly", "support-yearly", "loans", "projects"].includes(key) ? "fy" : "month";
}

const NUMERIC: ReportKind[] = ["money", "int", "percent"];

function Reports() {
  const { householdId, household, can } = useHousehold();
  const params = useSearchParams();
  const qc = useQueryClient();
  const today = todayISO(household?.timezone);
  const fyStart = household?.fy_start_month ?? 4;

  const [key, setKey] = useState(params.get("report") ?? "monthly");
  const [period, setPeriod] = useState<Period>(() => defaultPeriod(params.get("report") ?? "monthly"));
  const [custom, setCustom] = useState(() => monthRange(today));
  const [flow, setFlow] = useState<"expense" | "income">("expense");
  const [by, setBy] = useState<"month" | "date">("month");
  const [opening, setOpening] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const catalog = useQuery({ queryKey: moneyKeys.reportCatalog(householdId), queryFn: () => reportApi.catalog(householdId) });
  const specs = useMemo(() => (catalog.data ?? []).filter((s) => s.available), [catalog.data]);
  const spec: ReportSpec | undefined = specs.find((s) => s.key === key) ?? specs[0];

  const pick = (next: string) => {
    setKey(next);
    setPeriod(defaultPeriod(next));
  };

  const range =
    period === "month"
      ? monthRange(today)
      : period === "last-month"
        ? monthRange(shiftMonth(today, -1))
        : period === "fy"
          ? fyRange(today, fyStart)
          : period === "last-fy"
            ? fyRange(today, fyStart, 1)
            : custom;

  const options: Record<string, string> = {};
  if (spec?.options.includes("flow")) options.flow = flow;
  if (spec?.options.includes("by")) options.by = by;
  if (spec?.options.includes("opening") && opening.trim()) options.opening = opening.trim();
  const query: ReportParams = { ...range, ...options };
  const validRange = range.from && range.to && range.from <= range.to;

  const report = useQuery({
    queryKey: moneyKeys.report(householdId, spec?.key ?? "", query),
    queryFn: () => reportApi.get(householdId, spec!.key, query),
    enabled: Boolean(spec) && Boolean(validRange),
  });

  const exportsQuery = useQuery({
    queryKey: moneyKeys.exports(householdId),
    queryFn: () => reportApi.exports(householdId),
    enabled: can("report.export"),
  });

  const make = useMutation({
    mutationFn: (format: ExportFormat) =>
      reportApi.createExport(householdId, { report_type: spec!.key, format, ...range, options }),
    onSuccess: (job) => {
      qc.invalidateQueries({ queryKey: moneyKeys.exports(householdId) });
      if (job.status === "DONE" && job.download_url) {
        setNotice(null);
        window.location.assign(job.download_url);
      } else {
        setNotice("This report is large, so we are making the file in the background. The bell will tell you when it is ready.");
      }
    },
  });

  const groups = useMemo(() => {
    const out = new Map<string, ReportSpec[]>();
    for (const s of specs) out.set(s.group, [...(out.get(s.group) ?? []), s]);
    return [...out.entries()];
  }, [specs]);

  const periodOptions = [
    { value: "month" as const, label: monthLabel(today, "short") },
    { value: "last-month" as const, label: monthLabel(shiftMonth(today, -1), "short") },
    { value: "fy" as const, label: fyLabel(fyRange(today, fyStart).from) },
    { value: "last-fy" as const, label: fyLabel(fyRange(today, fyStart, 1).from) },
    { value: "custom" as const, label: "Custom" },
  ];

  const r = report.data;

  return (
    <>
      <PageHeader
        title="Reports"
        description="See where the money came from and where it went, for any period. What you see here is exactly what goes into the PDF, Excel or CSV file."
        actions={
          can("report.export") && spec ? (
            <>
              {(["PDF", "XLSX", "CSV"] as const).map((f) => (
                <Button key={f} variant={f === "PDF" ? "default" : "outline"} disabled={make.isPending || !validRange} onClick={() => make.mutate(f)}>
                  {f === "PDF" ? <FileText aria-hidden /> : f === "XLSX" ? <FileSpreadsheet aria-hidden /> : <Sheet aria-hidden />}
                  {f === "XLSX" ? "Excel" : f}
                </Button>
              ))}
            </>
          ) : undefined
        }
      />

      {notice && (
        <p role="status" className="rounded-md border border-info/30 bg-info-soft px-4 py-3 text-sm text-foreground">
          {notice}
        </p>
      )}
      {make.isError && <ErrorState error={make.error} onRetry={() => make.reset()} />}

      {catalog.isPending ? (
        <ListSkeleton rows={3} />
      ) : catalog.isError ? (
        <ErrorState error={catalog.error} onRetry={() => catalog.refetch()} />
      ) : !spec ? (
        <Card>
          <EmptyState icon={ChartColumn} title="No reports for your role" description="Ask an admin for permission to see reports." />
        </Card>
      ) : (
        <>
          <Card className="flex flex-col gap-4 p-4 sm:p-5">
            <div className="grid-auto-fit gap-4 [--min:15rem]">
              <FormField id="report" label="Report" hint={spec.description}>
                <NativeSelect id="report" value={spec.key} onChange={(e) => pick(e.target.value)}>
                  {groups.map(([group, items]) => (
                    <optgroup key={group} label={group}>
                      {items.map((s) => (
                        <option key={s.key} value={s.key}>
                          {s.title}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </NativeSelect>
              </FormField>
              {spec.options.includes("opening") && (
                <FormField id="opening" label="Money in hand at the start" optional hint="Cash and bank balance on the first day.">
                  <Input id="opening" inputMode="decimal" placeholder="0" value={opening} onChange={(e) => setOpening(e.target.value.replace(/[^\d.]/g, ""))} />
                </FormField>
              )}
            </div>
            <div className="flex flex-col gap-3 lg:flex-row lg:flex-wrap lg:items-end">
              <div className="flex min-w-0 flex-col gap-1.5">
                <span className="text-sm font-medium">Period</span>
                <Segmented label="Period" value={period} onChange={setPeriod} options={periodOptions} />
              </div>
              {spec.options.includes("flow") && (
                <div className="flex flex-col gap-1.5">
                  <span className="text-sm font-medium">Show</span>
                  <Segmented label="Show" value={flow} onChange={setFlow} options={[{ value: "expense", label: "Spending" }, { value: "income", label: "Income" }]} />
                </div>
              )}
              {spec.options.includes("by") && (
                <div className="flex flex-col gap-1.5">
                  <span className="text-sm font-medium">Count money</span>
                  <Segmented label="Count money" value={by} onChange={setBy} options={[{ value: "month", label: "For the month it was meant for" }, { value: "date", label: "On the date it moved" }]} />
                </div>
              )}
            </div>
            {period === "custom" && (
              <div className="grid-auto-fit gap-4 [--min:12rem]">
                <FormField id="from" label="From">
                  <Input id="from" type="date" value={custom.from} max={custom.to} onChange={(e) => setCustom({ ...custom, from: e.target.value })} />
                </FormField>
                <FormField id="to" label="To" error={validRange ? undefined : "The end date must be on or after the start date."}>
                  <Input id="to" type="date" value={custom.to} min={custom.from} onChange={(e) => setCustom({ ...custom, to: e.target.value })} />
                </FormField>
              </div>
            )}
          </Card>

          {report.isPending && validRange ? (
            <ListSkeleton rows={5} />
          ) : report.isError ? (
            <ErrorState error={report.error} onRetry={() => report.refetch()} />
          ) : r ? (
            <>
              <p className="text-sm text-muted-foreground" aria-live="polite">
                <span className="font-semibold text-foreground">{r.title}</span> · {shortDate(r.from)} to {shortDate(r.to)}
              </p>
              {r.summary.length > 0 && (
                <div className="grid-auto-fit gap-3 [--min:9.5rem] sm:gap-4 md:[--min:12rem]">
                  {r.summary.map((f) => (
                    <StatCard key={f.label} label={f.label} value={<span className="whitespace-nowrap">{showCell(f.value, f.kind, true)}</span>} hint={f.hint || undefined} icon={f.kind === "money" ? ChartColumn : Hash} />
                  ))}
                </div>
              )}
              {r.sections.map((s) => (
                <ReportTable key={s.title} section={s} />
              ))}
              {r.row_count === 0 && r.sections.length === 0 && (
                <Card>
                  <EmptyState icon={ChartColumn} title="Nothing in this period" description="Try a longer period." />
                </Card>
              )}
              {r.notes.length > 0 && (
                <ul className="flex flex-col gap-1 text-xs leading-relaxed text-muted-foreground">
                  {r.notes.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              )}
            </>
          ) : null}

          {can("report.export") && (exportsQuery.data?.length ?? 0) > 0 && (
            <div id="exports" className={cn(params.get("exports") && "scroll-mt-20")}>
              <RecentExports jobs={exportsQuery.data!} />
            </div>
          )}
        </>
      )}
    </>
  );
}

function ReportTable({ section }: { section: ReportSection }) {
  const cols = section.columns;
  const textCols = cols.filter((c) => !NUMERIC.includes(c.kind));
  const numCols = cols.filter((c) => NUMERIC.includes(c.kind));
  const title = textCols[0] ?? cols[0];
  const main = numCols.find((c) => c.kind === "money") ?? numCols[0];
  const rest = cols.filter((c) => c !== title && c !== main);

  const columns: Column<Record<string, ReportCell>>[] = cols.map((c, i) => ({
    key: c.key,
    header: c.label,
    align: NUMERIC.includes(c.kind) ? "right" : "left",
    hideBelow: i >= 6 ? "lg" : i >= 4 ? "md" : undefined,
    className: cn(NUMERIC.includes(c.kind) && "tabular-nums whitespace-nowrap", c.kind === "date" && "whitespace-nowrap"),
    cell: (row) =>
      isTotal(row) ? <strong>{row[c.key] === null && i === 0 ? "Total" : showCell(row[c.key] ?? null, c.kind)}</strong> : showCell(row[c.key] ?? null, c.kind),
  }));

  const rows = [
    ...section.rows.map((row, i): Record<string, ReportCell> => ({ ...row, __i: i })),
    ...(section.total ? [{ ...section.total, __i: -1 }] : []),
  ];
  const isTotal = (row: Record<string, ReportCell>) => row.__i === -1;

  return (
    <Section title={section.title} description={section.note || undefined}>
      <Card className="overflow-hidden">
        {rows.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground sm:p-5">Nothing in this period.</p>
        ) : (
          <DataTable
            caption={section.title}
            rows={rows}
            columns={columns}
            rowKey={(row) => String(row.__i)}
            mobileRow={(row) => (
              <div className={cn("flex flex-col gap-1", isTotal(row) && "font-semibold")}>
                <div className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0 truncate font-medium">{showCell(row[title.key] ?? null, title.kind)}</span>
                  {main && <span className="shrink-0 font-semibold tabular-nums">{showCell(row[main.key] ?? null, main.kind)}</span>}
                </div>
                {rest.length > 0 && (
                  <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
                    {rest
                      .filter((c) => row[c.key] !== null && row[c.key] !== "")
                      .map((c) => (
                        <span key={c.key}>
                          {c.label}: <span className="tabular-nums">{showCell(row[c.key] ?? null, c.kind)}</span>
                        </span>
                      ))}
                  </div>
                )}
              </div>
            )}
          />
        )}
      </Card>
    </Section>
  );
}

function RecentExports({ jobs }: { jobs: ExportJob[] }) {
  return (
    <Section title="Your recent files" description="Download links work for 15 minutes after this page loads. Files are kept for 7 days.">
      <Card className="overflow-hidden">
        <ul className="divide-y">
          {jobs.slice(0, 8).map((j) => (
            <li key={j.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 sm:px-5">
              <div className="min-w-0 flex-1">
                <div className="truncate font-medium">
                  {j.title} <span className="font-normal text-muted-foreground">· {j.format === "XLSX" ? "Excel" : j.format}</span>
                </div>
                <div className="text-xs text-muted-foreground">
                  {String(j.params.from ?? "") && `${shortDate(String(j.params.from))} to ${shortDate(String(j.params.to))} · `}
                  {j.status === "DONE" ? `${j.row_count} lines` : j.status === "FAILED" ? j.error || "Could not be made" : j.status_label}
                </div>
              </div>
              {j.status === "DONE" && j.download_url ? (
                <Button asChild variant="outline" size="sm">
                  <a href={j.download_url}>
                    <Download aria-hidden /> Download
                  </a>
                </Button>
              ) : (
                <span className="text-xs font-medium text-muted-foreground">{j.status_label}</span>
              )}
            </li>
          ))}
        </ul>
      </Card>
    </Section>
  );
}

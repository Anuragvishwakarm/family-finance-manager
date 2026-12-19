"use client";

/** Loans & EMI: every loan with what is still owed, and this month's EMIs. */
import { useQuery } from "@tanstack/react-query";
import { CalendarClock, ChevronRight, Landmark, Plus, Receipt, TrendingDown } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PageHeader, Section } from "@/components/layout/page-header";
import { LoanIcon, LoanStatusBadge, RepaidBar, rate } from "@/components/money/loan-bits";
import { AddLoanDialog } from "@/components/money/loan-form";
import { StatCard } from "@/components/stat-card";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { loanApi, type Loan } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { formatINR, moneyKeys, shortDate } from "@/lib/money";

export default function LoansPage() {
  const { householdId, can } = useHousehold();
  const router = useRouter();
  const base = `/${householdId}`;
  const [adding, setAdding] = useState(false);
  const loans = useQuery({ queryKey: moneyKeys.loans(householdId), queryFn: () => loanApi.list(householdId) });
  const summary = useQuery({ queryKey: moneyKeys.loanSummary(householdId), queryFn: () => loanApi.summary(householdId) });
  const s = summary.data;
  const active = loans.data?.filter((l) => l.status === "ACTIVE") ?? [];
  const closed = loans.data?.filter((l) => l.status !== "ACTIVE") ?? [];

  return (
    <>
      <PageHeader
        title="Loans & EMI"
        description="Home, car and personal loans. Paying an EMI records the interest as an expense and the principal as debt repaid."
        actions={
          can("loan.manage") && (
            <Button onClick={() => setAdding(true)}>
              <Plus aria-hidden /> Add loan
            </Button>
          )
        }
      />

      {(loans.data?.length ?? 0) > 0 && (
        <div className="grid-auto-fit gap-3 [--min:9.5rem] sm:gap-4 md:[--min:12rem]">
          <StatCard label="Still owed" value={formatINR(s?.outstanding, { whole: true })} hint={`${s?.active_count ?? 0} active loan${s?.active_count === 1 ? "" : "s"}`} icon={Landmark} loading={summary.isPending} />
          <StatCard
            label="EMIs this month"
            value={formatINR(s?.emi_this_month, { whole: true })}
            hint={s ? `${formatINR(s.paid_this_month, { whole: true })} paid${s.overdue_count ? `, ${s.overdue_count} overdue` : ""}` : undefined}
            icon={CalendarClock}
            loading={summary.isPending}
            tone={s?.overdue_count ? "warning" : "info"}
          />
          <StatCard label="Interest paid this FY" value={formatINR(s?.interest_paid_fy, { whole: true })} hint="Counted as an expense" icon={Receipt} loading={summary.isPending} tone="warning" />
          <StatCard label="Principal repaid this FY" value={formatINR(s?.principal_paid_fy, { whole: true })} hint="Debt reduced, not an expense" icon={TrendingDown} loading={summary.isPending} tone="success" />
        </div>
      )}

      {loans.isPending ? (
        <Card>
          <ListSkeleton />
        </Card>
      ) : loans.isError ? (
        <Card className="p-4 sm:p-5">
          <ErrorState error={loans.error} onRetry={() => loans.refetch()} />
        </Card>
      ) : loans.data.length === 0 ? (
        <Card>
          <EmptyState
            icon={Landmark}
            title="No loans yet"
            description="Add a home, car or personal loan, even one you have been paying for years. You only need what is still owed today."
            action={
              can("loan.manage") && (
                <Button onClick={() => setAdding(true)}>
                  <Plus aria-hidden /> Add loan
                </Button>
              )
            }
          />
        </Card>
      ) : (
        <>
          {active.length > 0 && <LoanList loans={active} base={base} />}
          {closed.length > 0 && (
            <Section title="Closed loans">
              <LoanList loans={closed} base={base} />
            </Section>
          )}
        </>
      )}

      <Dialog open={adding} onOpenChange={setAdding}>
        {adding && (
          <AddLoanDialog
            onCancel={() => setAdding(false)}
            onDone={(loan) => {
              setAdding(false);
              router.push(`${base}/loans/${loan.id}`);
            }}
          />
        )}
      </Dialog>
    </>
  );
}

function LoanList({ loans, base }: { loans: Loan[]; base: string }) {
  return (
    <Card className="overflow-hidden">
      <ul className="divide-y">
        {loans.map((loan) => {
          const f = loan.figures;
          const next = f.next_installment;
          return (
            <li key={loan.id}>
              <Link
                href={`${base}/loans/${loan.id}`}
                className="flex items-center gap-3 px-4 py-4 transition-colors hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none sm:gap-4 sm:px-5"
              >
                <LoanIcon type={loan.loan_type} />
                <div className="flex min-w-0 flex-1 flex-col gap-2">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                    <span className="min-w-0">
                      <span className="block truncate font-semibold">{loan.label}</span>
                      <span className="block truncate text-xs text-muted-foreground">
                        {rate(loan.annual_rate)} {loan.interest_method === "FLAT" ? "flat" : "reducing"} · EMI {formatINR(loan.emi_amount)}
                        {loan.account_last4 && ` · ••${loan.account_last4}`}
                        {loan.borrower_name && ` · ${loan.borrower_name}`}
                      </span>
                    </span>
                    {loan.status === "ACTIVE" ? (
                      <span className="ml-auto text-right">
                        <span className="block font-heading text-lg font-semibold tabular-nums">{formatINR(f.outstanding, { whole: true })}</span>
                        <span className="block text-xs text-muted-foreground">still owed</span>
                      </span>
                    ) : (
                      <LoanStatusBadge loan={loan} />
                    )}
                  </div>
                  {loan.status === "ACTIVE" && (
                    <>
                      <RepaidBar percent={f.percent_repaid} label={`${loan.label} repaid`} />
                      <div className="flex flex-wrap justify-between gap-x-4 gap-y-1 text-xs text-muted-foreground">
                        <span>{f.percent_repaid}% repaid · {f.remaining_count} EMIs left</span>
                        {next && <span>Next EMI {shortDate(next.due_date)}</span>}
                      </div>
                    </>
                  )}
                </div>
                <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              </Link>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

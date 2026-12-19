"use client";

/**
 * Privacy notice (India's Digital Personal Data Protection Act, 2023).
 * Plain language on purpose: people must understand what they agree to.
 * The Grievance Officer's details come from the server (settings), so they are
 * changed in one place.
 */
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ShieldCheck, Wallet } from "lucide-react";
import Link from "next/link";

import { privacyApi } from "@/lib/api";

const SECTIONS: { title: string; body: React.ReactNode }[] = [
  {
    title: "What we collect",
    body: (
      <ul>
        <li>Your name, email address and (if you add it) phone number, to run your account.</li>
        <li>
          What you and your family record: income, expenses, bills, budgets, loans, home projects,
          money sent to or received from family, and notes.
        </li>
        <li>
          Security records: when you log in, from which internet address, and what was changed
          (the activity log). These protect you if something goes wrong.
        </li>
      </ul>
    ),
  },
  {
    title: "Why we use it",
    body: (
      <p>
        Only to give you the app: show totals and reports, send the reminders you switch on, and
        keep your account safe. We do not sell your data, show you advertising, or use it to judge
        your credit. The app records money; it never moves money.
      </p>
    ),
  },
  {
    title: "Who can see it",
    body: (
      <ul>
        <li>The people in your household, according to the permissions your Household Admin sets.</li>
        <li>
          Family Finance staff see only names, counts and plans, never amounts. If you ask for help,
          they can look inside only after your Household Admin approves. That access is read-only,
          lasts at most 72 hours, and every page they open is listed in your Activity log.
        </li>
        <li>
          Service providers who host the app for us (servers, database, email), under contract and
          only to run the app.
        </li>
      </ul>
    ),
  },
  {
    title: "Where it is kept, and for how long",
    body: (
      <p>
        On servers in India, encrypted while stored and while travelling over the internet. We keep
        it while your account or household exists. After you delete it, it is erased 30 days later.
        Security and activity records are kept for up to 3 years, as the law and good security
        practice require; they hold what happened, not a copy of your money records.
      </p>
    ),
  },
  {
    title: "Your rights",
    body: (
      <ul>
        <li>
          <strong>See and download your data.</strong> Profile → Download my data. A Household Admin
          can download everything in the household from Settings.
        </li>
        <li>
          <strong>Correct it.</strong> Edit your profile or any entry you are allowed to change.
        </li>
        <li>
          <strong>Delete it.</strong> Profile → Delete my account, or (Household Admin) Settings →
          Delete household. You have 30 days to change your mind.
        </li>
        <li>
          <strong>Withdraw consent.</strong> Deleting your account withdraws it; we then stop using your
          data, apart from records the law requires us to keep.
        </li>
        <li>
          <strong>Complain.</strong> Write to our Grievance Officer (below). If you are not satisfied,
          you may approach the Data Protection Board of India.
        </li>
      </ul>
    ),
  },
  {
    title: "Children",
    body: (
      <p>
        Accounts are for adults (18 and over). Children can be listed as family people without a login;
        an adult in the household manages what is recorded about them.
      </p>
    ),
  },
];

export default function PrivacyPage() {
  const legal = useQuery({ queryKey: ["legal"], queryFn: privacyApi.legal, staleTime: Infinity });
  const officer = legal.data?.grievance_officer;

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b bg-card">
        <div className="mx-auto flex h-(--topbar-height) max-w-3xl items-center gap-2.5 px-(--gutter)">
          <span className="flex size-9 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Wallet className="size-5" aria-hidden />
          </span>
          <span className="font-heading text-[17px] font-bold">Family Finance</span>
          <Link href="/login" className="ml-auto inline-flex items-center gap-1.5 text-sm font-semibold text-primary">
            <ArrowLeft className="size-4" aria-hidden /> Back
          </Link>
        </div>
      </header>
      <main className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-(--gutter) py-10">
        <div className="flex flex-col gap-3">
          <ShieldCheck className="size-10 text-primary" aria-hidden />
          <h1 className="text-display font-bold tracking-tight">Privacy notice</h1>
          <p className="text-[15px] leading-relaxed text-muted-foreground">
            How Family Finance Manager looks after your family&apos;s information, in plain words.
            {legal.data && <> Version {legal.data.privacy_version}.</>}
          </p>
        </div>
        {SECTIONS.map((s) => (
          <section key={s.title} className="flex flex-col gap-2">
            <h2 className="font-heading text-lg font-semibold">{s.title}</h2>
            <div className="text-[15px] leading-relaxed text-foreground/90 [&_li]:mt-1.5 [&_ul]:list-disc [&_ul]:pl-5">
              {s.body}
            </div>
          </section>
        ))}
        <section className="flex flex-col gap-2 rounded-lg border bg-card p-5" aria-labelledby="grievance">
          <h2 id="grievance" className="font-heading text-lg font-semibold">
            Grievance Officer
          </h2>
          <p className="text-[15px] leading-relaxed">
            {officer ? (
              <>
                {officer.name}
                <br />
                <a href={`mailto:${officer.email}`} className="font-semibold text-primary underline-offset-2 hover:underline">
                  {officer.email}
                </a>
                {officer.address && (
                  <>
                    <br />
                    {officer.address}
                  </>
                )}
              </>
            ) : (
              "Loading…"
            )}
          </p>
        </section>
      </main>
    </div>
  );
}

import Link from "next/link";
import { HeartHandshake, LockKeyhole, ReceiptText, Wallet } from "lucide-react";

/**
 * Layout for login, sign-up, email and invitation screens.
 *   Phones and tablets: one centred column.
 *   Laptop and up: a brand panel on the left, the form on the right.
 */
export function AuthShell({
  title,
  subtitle,
  icon,
  children,
}: {
  title: string;
  subtitle?: React.ReactNode;
  icon?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="grid min-h-dvh flex-1 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] 2xl:grid-cols-2">
      <BrandPanel />
      <main className="flex min-w-0 flex-col items-center justify-center px-(--gutter) py-10 sm:py-14">
        <div className="flex w-full max-w-[min(100%,28rem)] flex-col gap-6">
          <div className="flex items-center gap-2.5 font-heading text-lg font-bold lg:hidden">
            <span className="flex size-9 items-center justify-center rounded-md bg-primary text-primary-foreground shadow-card">
              <Wallet className="size-5" aria-hidden />
            </span>
            Family Finance
          </div>
          <div className="flex flex-col gap-3">
            {icon}
            <h1 className="text-display font-bold tracking-tight">{title}</h1>
            {subtitle && <p className="text-[15px] leading-relaxed text-muted-foreground">{subtitle}</p>}
          </div>
          {children}
          <Link href="/privacy" className="self-center text-xs font-medium text-muted-foreground underline-offset-2 hover:underline">
            Privacy notice
          </Link>
        </div>
      </main>
    </div>
  );
}

function BrandPanel() {
  const points = [
    { icon: ReceiptText, text: "Income, expenses, bills and EMIs in one place" },
    { icon: HeartHandshake, text: "Built for Indian families, including support for parents" },
    { icon: LockKeyhole, text: "Private: only people you invite can see your household" },
  ];
  return (
    <aside className="relative hidden overflow-hidden bg-primary text-primary-foreground lg:flex lg:flex-col lg:justify-between lg:p-[clamp(2.5rem,4vw,5rem)]">
      <div
        aria-hidden
        className="pointer-events-none absolute -top-1/4 -right-1/4 size-[70vmin] rounded-full bg-white/[0.06]"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute -bottom-1/3 -left-1/5 size-[60vmin] rounded-full bg-black/[0.08]"
      />
      <div className="relative flex items-center gap-2.5 font-heading text-xl font-bold">
        <span className="flex size-10 items-center justify-center rounded-md bg-white/15">
          <Wallet className="size-5" aria-hidden />
        </span>
        Family Finance
      </div>
      <div className="relative flex max-w-lg flex-col gap-8">
        <p className="font-heading text-[clamp(1.75rem,1.2rem+1.4vw,2.75rem)] leading-tight font-bold">
          Your family&apos;s money, clear and calm.
        </p>
        <ul className="flex flex-col gap-4">
          {points.map(({ icon: Icon, text }) => (
            <li key={text} className="flex items-start gap-3 text-[15px] text-white/90">
              <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-white/15">
                <Icon className="size-4" aria-hidden />
              </span>
              <span className="pt-1">{text}</span>
            </li>
          ))}
        </ul>
      </div>
      <p className="relative text-sm text-white/70">Made for households in India · ₹ INR · April–March financial year</p>
    </aside>
  );
}

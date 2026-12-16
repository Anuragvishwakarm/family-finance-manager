import { Wallet } from "lucide-react";

/** Centered, phone-first layout used by login, sign-up and email screens. */
export function AuthShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-6 px-5 py-10">
      <div className="flex items-center gap-2 font-heading text-lg font-bold text-primary">
        <span className="flex size-9 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
          <Wallet className="size-5" aria-hidden />
        </span>
        Family Finance
      </div>
      <div>
        <h1 className="text-[28px] font-bold leading-tight">{title}</h1>
        {subtitle && <p className="mt-2 text-[15px] leading-relaxed text-muted-foreground">{subtitle}</p>}
      </div>
      {children}
    </main>
  );
}

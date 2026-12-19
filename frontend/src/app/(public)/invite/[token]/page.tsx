"use client";

/** Where an invitation email link lands. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link as LinkIcon, MailOpen } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useEffect } from "react";

import { AuthShell } from "@/components/auth-shell";
import { InlineError } from "@/components/error-text";
import { FullPageSpinner } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { invitationApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/household";
import { forgetInvite, rememberInvite } from "@/lib/pending-invite";

export default function InvitePage() {
  return (
    <Suspense fallback={<FullPageSpinner />}>
      <Invite />
    </Suspense>
  );
}

function Invite() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { status, user, logout } = useAuth();
  const preview = useQuery({ queryKey: ["invitation", token], queryFn: () => invitationApi.preview(token), retry: false });
  const accept = useMutation({
    mutationFn: () => invitationApi.accept(token),
    onSuccess: (household) => {
      forgetInvite();
      queryClient.invalidateQueries({ queryKey: ["households"] });
      router.replace(`/${household.id}`);
    },
  });

  useEffect(() => {
    if (preview.data?.status === "PENDING") rememberInvite(token);
  }, [preview.data, token]);

  if (preview.isPending || status === "loading") return <FullPageSpinner />;

  if (preview.isError) {
    return (
      <AuthShell
        icon={<LinkIcon className="size-10 text-muted-foreground" aria-hidden />}
        title="This invitation link doesn't work" subtitle="Check you opened the whole link from the email, or ask for a new invitation.">
        <Button asChild variant="outline" size="lg">
          <Link href="/">Go to Family Finance</Link>
        </Button>
      </AuthShell>
    );
  }

  const inv = preview.data;
  const next = encodeURIComponent(`/invite/${token}`);
  const email = encodeURIComponent(inv.email);

  if (inv.status !== "PENDING") {
    const reason = {
      ACCEPTED: "This invitation has already been used.",
      REVOKED: "This invitation was cancelled.",
      EXPIRED: "This invitation has expired. Ask the person who invited you to send it again.",
    }[inv.status];
    return (
      <AuthShell title={`Invitation to ${inv.household_name}`} subtitle={reason}>
        <Button asChild variant="outline" size="lg">
          <Link href="/">Go to Family Finance</Link>
        </Button>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title={`Join ${inv.household_name}`}
      subtitle={
        <>
          <strong className="text-foreground">{inv.invited_by_name}</strong> invited you as{" "}
          <strong className="text-foreground">{inv.role_name}</strong>.
        </>
      }
    >
      <Card className="flex items-start gap-3 p-4 text-sm leading-relaxed text-muted-foreground sm:p-5">
        <MailOpen className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
        <p>
          Sent to <strong className="text-foreground">{inv.email}</strong>. The link works until{" "}
          {formatDate(inv.expires_at)}.
        </p>
      </Card>

      {status === "anonymous" && (
        <div className="flex flex-col gap-3">
          <Button asChild size="lg">
            <Link href={`/register?email=${email}&next=${next}`}>Create an account to join</Link>
          </Button>
          <Button asChild variant="outline">
            <Link href={`/login?email=${email}&next=${next}`}>I already have an account</Link>
          </Button>
        </div>
      )}

      {status === "authenticated" && user && user.email !== inv.email.toLowerCase() && (
        <div className="flex flex-col gap-3">
          <p className="text-sm">
            You are logged in as <strong>{user.email}</strong>, but this invitation is for{" "}
            <strong>{inv.email}</strong>.
          </p>
          <Button variant="outline" onClick={() => logout()}>
            Log out and use {inv.email}
          </Button>
        </div>
      )}

      {status === "authenticated" && user && user.email === inv.email.toLowerCase() && !user.is_email_verified && (
        <div className="flex flex-col gap-3">
          <p className="text-sm">Verify your email first. Then come back to this link.</p>
          <Button asChild variant="outline">
            <Link href={`/check-email?email=${email}`}>Send the verification link again</Link>
          </Button>
        </div>
      )}

      {status === "authenticated" && user && user.email === inv.email.toLowerCase() && user.is_email_verified && (
        <div className="flex flex-col gap-3">
          <InlineError error={accept.error} />
          <Button size="lg" disabled={accept.isPending} onClick={() => accept.mutate()}>
            {accept.isPending ? "Joining…" : `Join ${inv.household_name}`}
          </Button>
        </div>
      )}
    </AuthShell>
  );
}

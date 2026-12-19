"use client";

/**
 * The front door. Sends you where you need to go:
 *   not logged in        -> /login
 *   email not verified   -> /check-email
 *   no household yet     -> /onboarding
 *   otherwise            -> your first household
 */
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { FullPageSpinner } from "@/components/states";
import { householdApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { takePendingInvite } from "@/lib/pending-invite";

export default function Home() {
  const router = useRouter();
  const { status, user } = useAuth();
  const verified = status === "authenticated" && !!user?.is_email_verified;
  const households = useQuery({
    queryKey: ["households"],
    queryFn: householdApi.mine,
    enabled: verified,
  });

  useEffect(() => {
    if (status === "anonymous") router.replace("/login");
    else if (status === "authenticated" && !user?.is_email_verified)
      router.replace(`/check-email?email=${encodeURIComponent(user?.email ?? "")}`);
    else if (status === "authenticated") {
      const invite = takePendingInvite();
      if (invite) router.replace(`/invite/${invite}`);
      else if (households.data)
        router.replace(households.data.length ? `/${households.data[0].id}` : "/onboarding");
    }
  }, [status, user, households.data, router]);

  return <FullPageSpinner />;
}

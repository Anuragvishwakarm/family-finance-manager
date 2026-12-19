"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";

import { householdApi } from "@/lib/api";

/** The household in the current URL, loaded once and shared by every screen. */
export function useHousehold() {
  const { householdId } = useParams<{ householdId: string }>();
  const query = useQuery({
    queryKey: ["household", householdId],
    queryFn: () => householdApi.get(householdId),
  });
  const permissions = new Set(query.data?.my_permissions ?? []);
  return {
    householdId,
    household: query.data,
    query,
    /** Does the current member have this permission switch? */
    can: (code: string) => permissions.has(code),
  };
}

export const keys = {
  members: (id: string) => ["household", id, "members"] as const,
  member: (id: string, memberId: string) => ["household", id, "member", memberId] as const,
  roles: (id: string) => ["household", id, "roles"] as const,
  invitations: (id: string) => ["household", id, "invitations"] as const,
  people: (id: string) => ["household", id, "people"] as const,
  settings: (id: string) => ["household", id, "settings"] as const,
  audit: (id: string, page: number) => ["household", id, "audit", page] as const,
};

export function formatDate(iso: string) {
  return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" }).format(
    new Date(iso),
  );
}

export function formatDateTime(iso: string) {
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  }).format(new Date(iso));
}

export const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

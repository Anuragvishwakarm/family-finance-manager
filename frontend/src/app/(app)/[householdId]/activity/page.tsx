"use client";

/** The household's activity log: who changed what, and when. */
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, History } from "lucide-react";
import { useState } from "react";

import { activityDetail, activityLabel } from "@/components/activity-labels";
import { DataTable } from "@/components/data-table";
import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { householdApi, type AuditEntry } from "@/lib/api";
import { formatDateTime, keys, useHousehold } from "@/lib/household";

export default function ActivityPage() {
  const { householdId } = useHousehold();
  const [page, setPage] = useState(1);
  const log = useQuery({
    queryKey: keys.audit(householdId, page),
    queryFn: () => householdApi.auditLogs(householdId, page),
    placeholderData: keepPreviousData,
  });

  const who = (e: AuditEntry) => e.actor_name ?? "System";

  return (
    <>
      <PageHeader
        title="Activity"
        description="A permanent record of important changes. Entries cannot be edited or deleted."
      />
      <Card className="overflow-hidden">
        {log.isPending ? (
          <ListSkeleton rows={6} />
        ) : log.isError ? (
          <div className="p-4 sm:p-5">
            <ErrorState error={log.error} onRetry={() => log.refetch()} />
          </div>
        ) : log.data.results.length === 0 ? (
          <EmptyState icon={History} title="Nothing has happened yet" description="Changes to members, roles and settings will show up here." />
        ) : (
          <DataTable
            caption="Activity log"
            rows={log.data.results}
            rowKey={(e) => String(e.id)}
            columns={[
              {
                key: "who",
                header: "Who",
                cell: (e) => (
                  <span className="flex items-center gap-3">
                    <Avatar name={who(e)} size="sm" />
                    <span className="font-semibold whitespace-nowrap">{who(e)}</span>
                  </span>
                ),
              },
              { key: "what", header: "What", cell: (e) => activityLabel(e.action) },
              {
                key: "detail",
                header: "Details",
                hideBelow: "md",
                cell: (e) => <span className="text-muted-foreground">{activityDetail(e) || "—"}</span>,
              },
              {
                key: "when",
                header: "When",
                align: "right",
                cell: (e) => (
                  <time className="whitespace-nowrap text-muted-foreground" dateTime={e.created_at}>
                    {formatDateTime(e.created_at)}
                  </time>
                ),
              },
            ]}
            mobileRow={(e) => (
              <div className="flex items-start gap-3">
                <Avatar name={who(e)} size="sm" />
                <div className="min-w-0 flex-1 text-sm">
                  <p>
                    <span className="font-semibold">{who(e)}</span> {activityLabel(e.action)}
                  </p>
                  {activityDetail(e) && (
                    <p className="truncate text-xs text-muted-foreground">{activityDetail(e)}</p>
                  )}
                  <time className="mt-0.5 block text-xs text-subtle-foreground" dateTime={e.created_at}>
                    {formatDateTime(e.created_at)}
                  </time>
                </div>
              </div>
            )}
            footer={
              <div className="flex items-center justify-between gap-2 border-t px-4 py-3 sm:px-5">
                <Button variant="outline" size="sm" disabled={page === 1 || log.isFetching} onClick={() => setPage(page - 1)}>
                  <ChevronLeft aria-hidden /> Newer
                </Button>
                <span className="text-xs text-muted-foreground">Page {page}</span>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={!log.data.next || log.isFetching}
                  onClick={() => setPage(page + 1)}
                >
                  Older <ChevronRight aria-hidden />
                </Button>
              </div>
            }
          />
        )}
      </Card>
    </>
  );
}

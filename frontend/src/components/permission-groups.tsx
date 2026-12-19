"use client";

/**
 * The permission switches, grouped by module. Groups sit side by side when
 * there is room (auto-fit grid) and stack on narrow screens.
 */
import { Switch } from "@/components/ui/switch";
import type { PermissionInfo } from "@/lib/api";
import { groupPermissions } from "@/lib/permission-groups";

export function PermissionGroups({
  catalog,
  idPrefix,
  isOn,
  onToggle,
  disabled,
  note,
}: {
  catalog: PermissionInfo[];
  idPrefix: string;
  isOn: (code: string) => boolean;
  onToggle: (code: string, value: boolean) => void;
  disabled?: boolean;
  note?: (code: string) => React.ReactNode;
}) {
  return (
    <div className="grid-auto-fit gap-x-6 gap-y-5 [--min:19rem]">
      {groupPermissions(catalog).map((group) => (
        <fieldset key={group.module} className="min-w-0 rounded-md border p-3 sm:px-4">
          <legend className="px-1 text-xs font-semibold tracking-wide text-muted-foreground uppercase">{group.title}</legend>
          <ul className="divide-y">
            {group.items.map((p) => (
              <li key={p.code} className="flex min-h-12 items-center justify-between gap-3 py-1.5">
                <label htmlFor={`${idPrefix}-${p.code}`} className="min-w-0 text-sm leading-snug">
                  {p.description}
                  {note?.(p.code)}
                </label>
                <Switch
                  id={`${idPrefix}-${p.code}`}
                  checked={isOn(p.code)}
                  disabled={disabled}
                  onCheckedChange={(value) => onToggle(p.code, value)}
                />
              </li>
            ))}
          </ul>
        </fieldset>
      ))}
    </div>
  );
}

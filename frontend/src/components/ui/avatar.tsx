import { cn } from "@/lib/utils";

const SIZES = { sm: "size-8 text-xs", md: "size-10 text-sm", lg: "size-12 text-base", xl: "size-16 text-xl" };

/** Round initials badge for a person or household. */
function Avatar({
  name,
  size = "md",
  square = false,
  className,
}: {
  name: string;
  size?: keyof typeof SIZES;
  square?: boolean;
  className?: string;
}) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
  return (
    <span
      aria-hidden
      className={cn(
        "flex shrink-0 items-center justify-center bg-secondary font-heading font-bold text-secondary-foreground",
        square ? "rounded-md" : "rounded-full",
        SIZES[size],
        className,
      )}
    >
      {initials || "?"}
    </span>
  );
}

export { Avatar };

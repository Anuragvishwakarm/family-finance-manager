"use client";

/**
 * "Ask for help": a small chat that answers how-to questions about the app
 * from the built-in help topics (backend apps/assistant). No AI service and no
 * family data: it only explains how to use the app and links to the page.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, MessageCircleQuestion, SendHorizontal, X } from "lucide-react";
import { Dialog as DialogPrimitive } from "radix-ui";
import { useRouter } from "next/navigation";
import { Fragment, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { assistantApi, type HelpAnswer, type HelpTopicRef } from "@/lib/api";
import { cn } from "@/lib/utils";

type Msg = { id: number; from: "you" | "help"; text: string; topic?: HelpTopicRef | null; related?: HelpTopicRef[] };

const WELCOME =
  "Hi! I can help you use Family Finance. Ask a question like \"How do I add a bill?\" or pick a topic below.";

/** Answers use **bold** for button and page names; everything else is plain text. */
function Rich({ text }: { text: string }) {
  return (
    <>
      {text.split("**").map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : <Fragment key={i}>{part}</Fragment>))}
    </>
  );
}

export function HelpChat({ householdId }: { householdId: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [msgs, setMsgs] = useState<Msg[]>([{ id: 0, from: "help", text: WELCOME }]);
  const nextId = useRef(1);
  const listRef = useRef<HTMLDivElement>(null);

  const starters = useQuery({
    queryKey: ["household", householdId, "assistant"],
    queryFn: () => assistantApi.suggestions(householdId),
    enabled: open,
    staleTime: Infinity,
  });

  const push = (m: Omit<Msg, "id">) => setMsgs((all) => [...all, { ...m, id: nextId.current++ }]);

  const ask = useMutation({
    mutationFn: (q: string) => assistantApi.ask(householdId, q),
    onSuccess: (a: HelpAnswer) => push({ from: "help", text: a.answer, topic: a.topic, related: a.related }),
    onError: () => push({ from: "help", text: "Sorry, I couldn't answer just now. Please try again in a minute." }),
  });

  const send = (q: string) => {
    const question = q.trim();
    if (!question || ask.isPending) return;
    push({ from: "you", text: question });
    setText("");
    ask.mutate(question);
  };

  const go = (t: HelpTopicRef) => {
    setOpen(false);
    router.push(`/${householdId}${t.link}`);
  };

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [msgs, ask.isPending]);

  const chips = (items: HelpTopicRef[]) => (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {items.map((t) => (
        <button
          key={t.id}
          type="button"
          onClick={() => send(t.title)}
          className="rounded-full border bg-card px-3 py-1.5 text-left text-xs font-medium transition-colors hover:border-primary hover:text-primary focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none"
        >
          {t.title}
        </button>
      ))}
    </div>
  );

  return (
    <DialogPrimitive.Root open={open} onOpenChange={setOpen}>
      <DialogPrimitive.Trigger asChild>
        <button
          type="button"
          aria-label="Ask for help"
          className="fixed right-4 bottom-4 z-40 flex h-12 items-center gap-2 rounded-full bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-overlay transition-transform hover:scale-[1.03] focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none sm:right-6 sm:bottom-6 print:hidden"
        >
          <MessageCircleQuestion className="size-5" aria-hidden />
          <span className="hidden sm:inline">Help</span>
        </button>
      </DialogPrimitive.Trigger>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/30 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0 sm:bg-transparent" />
        <DialogPrimitive.Content
          aria-describedby={undefined}
          className={cn(
            "fixed inset-x-0 bottom-0 z-50 flex h-[85dvh] flex-col rounded-t-2xl border bg-background shadow-overlay outline-none",
            "sm:inset-x-auto sm:right-6 sm:bottom-6 sm:h-[min(36rem,calc(100dvh-3rem))] sm:w-[24rem] sm:rounded-2xl",
            "data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:slide-in-from-bottom-4",
          )}
        >
          <div className="flex items-center gap-3 border-b px-4 py-3">
            <span className="flex size-9 items-center justify-center rounded-full bg-primary/10 text-primary">
              <MessageCircleQuestion className="size-5" aria-hidden />
            </span>
            <div className="min-w-0 flex-1">
              <DialogPrimitive.Title className="text-sm font-semibold">Help</DialogPrimitive.Title>
              <p className="text-xs text-muted-foreground">How to use Family Finance</p>
            </div>
            <DialogPrimitive.Close className="flex size-10 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none">
              <X className="size-5" aria-hidden />
              <span className="sr-only">Close help</span>
            </DialogPrimitive.Close>
          </div>

          <div ref={listRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-4" aria-live="polite">
            {msgs.map((m) => (
              <div key={m.id} className={cn("flex", m.from === "you" ? "justify-end" : "justify-start")}>
                <div
                  className={cn(
                    "max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed",
                    m.from === "you" ? "rounded-br-sm bg-primary text-primary-foreground" : "rounded-bl-sm bg-muted",
                  )}
                >
                  <p>
                    <Rich text={m.text} />
                  </p>
                  {m.topic && (
                    <Button size="sm" variant="outline" className="mt-2 bg-card" onClick={() => go(m.topic!)}>
                      Open {m.topic.title.toLowerCase()} <ArrowRight aria-hidden />
                    </Button>
                  )}
                  {m.related && m.related.length > 0 && (
                    <>
                      {m.topic && <p className="mt-3 text-xs text-muted-foreground">Related:</p>}
                      {chips(m.related)}
                    </>
                  )}
                  {m.id === 0 && starters.data && chips(starters.data.suggestions)}
                </div>
              </div>
            ))}
            {ask.isPending && (
              <div className="flex">
                <div className="rounded-2xl rounded-bl-sm bg-muted px-3.5 py-2.5 text-sm text-muted-foreground">Looking…</div>
              </div>
            )}
          </div>

          <form
            className="flex gap-2 border-t p-3"
            onSubmit={(e) => {
              e.preventDefault();
              send(text);
            }}
          >
            <Input
              aria-label="Your question"
              placeholder="Ask how to do something…"
              maxLength={500}
              value={text}
              onChange={(e) => setText(e.target.value)}
              className="flex-1"
            />
            <Button type="submit" size="icon" aria-label="Send" disabled={!text.trim() || ask.isPending}>
              <SendHorizontal aria-hidden />
            </Button>
          </form>
          <p className="px-4 pb-3 text-[11px] text-muted-foreground">Answers come from the app&apos;s help pages. Your money data is never used.</p>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

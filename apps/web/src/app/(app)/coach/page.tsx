"use client";

import { ArrowLeft, HeartHandshake, Info, Loader2, MessageSquarePlus, Send, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { PremiumUpsell } from "@/components/premium/premium-gate";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  aiKeys,
  type ChatMessage,
  createConversation,
  deleteConversation,
  sendCoachMessage,
  useAIStatus,
  useConversation,
  useConversations,
} from "@/lib/api/ai";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { useEntitlement } from "@/lib/api/premium";
import { cn } from "@/lib/utils";
import { useQueryClient } from "@tanstack/react-query";

const SUGGESTIONS = [
  "How much protein did I eat this week?",
  "How is my leg press progressing?",
  "What can I eat for dinner to reach my protein target?",
  "Am I on track with my weight?",
];

type ConversationData = Schemas["ConversationDetail"];

function withoutQuestion(messages: ChatMessage[], question: string): ChatMessage[] {
  const last = messages.at(-1);
  return last && last.role === "user" && last.text === question ? messages.slice(0, -1) : messages;
}

interface Pending {
  question: string;
  answer: string;
  checking: string[];
  error: string | null;
}

export default function CoachPage() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading FitCoach" />}>
      <Coach />
    </Suspense>
  );
}

function Coach() {
  const params = useSearchParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const conversationId = params.get("c");
  const conversations = useConversations();
  const conversation = useConversation(conversationId);
  const status = useAIStatus();
  const coach = useEntitlement("ai_coach");
  const [pending, setPending] = useState<Pending | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => () => abort.current?.abort(), []);

  const quota = status.data?.quotas.find((q) => q.feature === "coach");
  const demo = status.data?.coach_provider === "mock";
  const busy = pending !== null && pending.error === null;

  async function send(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    setPending({ question, answer: "", checking: [], error: null });
    let id = conversationId;
    try {
      if (!id) {
        id = (await createConversation()).id;
        router.replace(`/coach?c=${id}`);
      }
      abort.current = new AbortController();
      let reply: ChatMessage | null = null;
      for await (const event of sendCoachMessage(id, question, abort.current.signal)) {
        if (event.type === "delta") {
          setPending((p) => p && { ...p, answer: p.answer + event.text });
        } else if (event.type === "tool") {
          setPending((p) => p && { ...p, checking: [...p.checking, event.label] });
        } else if (event.type === "error") {
          setPending((p) => p && { ...p, error: event.message });
        } else {
          reply = event.message;
        }
      }
      if (reply) {
        // Show the finished exchange from the cache straight away, then refresh from the server.
        const asked: ChatMessage = {
          id: `local-${reply.id}`,
          role: "user",
          text: question,
          tools_used: [],
          safety: reply.safety,
          created_at: reply.created_at,
        };
        queryClient.setQueryData<ConversationData>(aiKeys.conversation(id), (old) =>
          old ? { ...old, messages: [...withoutQuestion(old.messages, question), asked, reply!] } : old,
        );
        setPending(null);
      }
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: aiKeys.conversation(id) }),
        queryClient.invalidateQueries({ queryKey: aiKeys.conversations }),
        queryClient.invalidateQueries({ queryKey: aiKeys.status }),
      ]);
      setPending(null);
    } catch (e) {
      if ((e as Error).name === "AbortError") return;
      setPending((p) => p && { ...p, error: errorMessage(e) });
    }
  }

  async function remove(id: string) {
    try {
      await deleteConversation(id);
      await queryClient.invalidateQueries({ queryKey: aiKeys.conversations });
      if (id === conversationId) router.replace("/coach");
      toast.success("Conversation deleted");
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setDeleting(null);
    }
  }

  const saved = conversation.data?.messages ?? [];
  // The question in flight is shown in the pending block; don't show the saved copy twice.
  const messages = pending ? withoutQuestion(saved, pending.question) : saved;
  const title = conversation.data?.conversation.title ?? "New conversation";

  return (
    <div className="grid gap-6 lg:grid-cols-[16rem_1fr]">
      <aside
        aria-labelledby="conversations-heading"
        className={cn("grid content-start gap-3", conversationId && "hidden lg:grid")}
      >
        <div className="flex items-center justify-between gap-2">
          <h2 id="conversations-heading" className="text-2xl">
            Conversations
          </h2>
        </div>
        <Link href="/coach" className={buttonVariants({ variant: "outline" })}>
          <MessageSquarePlus aria-hidden /> New conversation
        </Link>
        {conversations.data && conversations.data.length > 0 ? (
          <ul className="grid gap-1">
            {conversations.data.map((c) => (
              <li key={c.id} className="group flex items-center gap-1">
                <Link
                  href={`/coach?c=${c.id}`}
                  aria-current={c.id === conversationId ? "page" : undefined}
                  className={cn(
                    "min-w-0 flex-1 truncate rounded-lg px-3 py-2 text-sm hover:bg-muted",
                    c.id === conversationId && "bg-accent font-semibold",
                  )}
                >
                  {c.title}
                </Link>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Delete conversation: ${c.title}`}
                  onClick={() => setDeleting(c.id)}
                >
                  <Trash2 aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">Your conversations appear here.</p>
        )}
      </aside>

      <section aria-labelledby="chat-heading" className="grid min-h-[70dvh] grid-rows-[auto_1fr_auto] gap-4">
        <header className="grid gap-1">
          {conversationId && (
            <Link href="/coach" className="flex items-center gap-1 text-sm text-primary lg:hidden">
              <ArrowLeft className="size-4" aria-hidden /> All conversations
            </Link>
          )}
          <h1 id="chat-heading" className="text-3xl md:text-4xl">
            {conversationId ? title : "FitCoach"}
          </h1>
          <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
            <Info className="size-4 shrink-0" aria-hidden />
            General fitness guidance, not medical advice. Answers use only your own FitTrack data.
          </p>
          {demo && (
            <p className="text-sm font-semibold text-brinjal">
              Demo mode: replies come from a simple script, not an AI model.
            </p>
          )}
        </header>

        <div className="min-h-0">
          {conversationId && conversation.isPending ? (
            <PageSkeleton label="Loading conversation" />
          ) : conversation.error ? (
            <ErrorState message={errorMessage(conversation.error)} onRetry={() => conversation.refetch()} />
          ) : messages.length === 0 && !pending ? (
            coach.allowed || coach.loading ? (
              <Suggestions onPick={send} />
            ) : (
              <PremiumUpsell
                title="Ask FitCoach with Premium"
                description="FitCoach answers questions about your own meals, workouts and progress by looking up your logs, like how your protein is going or whether your leg press is improving."
              />
            )
          ) : (
            <Thread messages={messages} pending={pending} />
          )}
        </div>

        <Composer
          onSend={send}
          busy={busy}
          remaining={quota?.remaining}
          limit={quota?.daily_limit}
          needsVerification={status.data?.requires_verified_email ?? false}
          locked={!coach.loading && !coach.allowed}
        />
      </section>

      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete this conversation?"
        description="The messages are removed for good. Your food, workout and progress logs aren't affected."
        confirmLabel="Delete conversation"
        onConfirm={() => deleting && remove(deleting)}
      />
    </div>
  );
}

function Suggestions({ onPick }: { onPick: (text: string) => void }) {
  return (
    <div className="grid content-start gap-3">
      <p className="text-lg">
        Ask about your meals, training or progress. FitCoach looks up your logs before answering.
      </p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {SUGGESTIONS.map((s) => (
          <li key={s}>
            <button
              type="button"
              onClick={() => onPick(s)}
              className="h-full w-full rounded-xl border bg-card p-4 text-left hover:border-primary focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
            >
              {s}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Thread({ messages, pending }: { messages: ChatMessage[]; pending: Pending | null }) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Block body on purpose: newer browsers return a Promise here, which React would treat as
    // a cleanup function.
    end.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [messages.length, pending]);

  return (
    <div className="grid gap-4">
      <div role="log" aria-label="Messages" aria-live="polite">
        <ol className="grid gap-4">
          {messages.map((m) => (
            <Bubble key={m.id} message={m} />
          ))}
        </ol>
      </div>
      {pending && (
        <ol className="grid gap-4" aria-busy={pending.error === null}>
          <li className="justify-self-end">
            <p className="max-w-prose rounded-2xl rounded-br-sm bg-leaf-soft px-4 py-3 whitespace-pre-wrap">
              {pending.question}
            </p>
          </li>
          <li className="grid max-w-prose gap-2">
            {pending.checking.length > 0 && (
              <p className="text-sm text-muted-foreground">Checked: {pending.checking.join(", ")}</p>
            )}
            {pending.error ? (
              <p role="alert" className="rounded-2xl border border-destructive/40 bg-destructive/5 px-4 py-3">
                {pending.error}
              </p>
            ) : pending.answer ? (
              <p className="rounded-2xl rounded-bl-sm border bg-card px-4 py-3 whitespace-pre-wrap">
                {pending.answer}
              </p>
            ) : (
              <p className="flex items-center gap-2 text-muted-foreground" role="status">
                <Loader2 className="size-4 animate-spin motion-reduce:animate-none" aria-hidden />
                {pending.checking.length > 0 ? "Looking at your data…" : "Thinking…"}
              </p>
            )}
          </li>
        </ol>
      )}
      <div ref={end} />
    </div>
  );
}

function Bubble({ message }: { message: ChatMessage }) {
  if (message.role === "user") {
    return (
      <li className="justify-self-end">
        <p className="max-w-prose rounded-2xl rounded-br-sm bg-leaf-soft px-4 py-3 whitespace-pre-wrap">
          <span className="sr-only">You: </span>
          {message.text}
        </p>
      </li>
    );
  }
  return (
    <li className="grid max-w-prose gap-2">
      {message.tools_used.length > 0 && (
        <p className="text-sm text-muted-foreground">Checked: {message.tools_used.join(", ")}</p>
      )}
      <div
        className={cn(
          "rounded-2xl rounded-bl-sm border bg-card px-4 py-3 whitespace-pre-wrap",
          message.safety && "border-turmeric/70 bg-turmeric-soft/40",
        )}
      >
        <span className="sr-only">FitCoach: </span>
        {message.safety && <HeartHandshake className="mb-1 size-5 text-turmeric" aria-hidden />}
        {message.text}
      </div>
    </li>
  );
}

function Composer({
  onSend,
  busy,
  remaining,
  limit,
  needsVerification,
  locked = false,
}: {
  onSend: (text: string) => void;
  busy: boolean;
  remaining?: number;
  limit?: number;
  needsVerification: boolean;
  locked?: boolean;
}) {
  const [text, setText] = useState("");
  const out = remaining === 0;
  const disabled = busy || out || needsVerification || locked;

  function submit(event?: React.FormEvent) {
    event?.preventDefault();
    if (!text.trim() || disabled) return;
    onSend(text);
    setText("");
  }

  return (
    <form onSubmit={submit} className="grid gap-1.5">
      <div className="flex items-end gap-2 rounded-2xl border bg-surface p-2 focus-within:ring-3 focus-within:ring-ring/50">
        <label htmlFor="coach-input" className="sr-only">
          Message FitCoach
        </label>
        <textarea
          id="coach-input"
          rows={2}
          maxLength={2000}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) submit(e);
          }}
          placeholder={
            needsVerification
              ? "Verify your email to chat with FitCoach"
              : "Ask about your food, training or progress"
          }
          disabled={disabled}
          className="max-h-40 min-h-12 flex-1 resize-none bg-transparent px-2 py-1.5 text-base outline-none"
        />
        <Button type="submit" size="icon" aria-label="Send" disabled={disabled || !text.trim()}>
          {busy ? <Loader2 className="animate-spin" aria-hidden /> : <Send aria-hidden />}
        </Button>
      </div>
      {limit !== undefined && remaining !== undefined && (
        <p className="text-sm text-muted-foreground">
          {out
            ? `You've used today's ${limit} messages. They reset at midnight.`
            : `${remaining} of ${limit} messages left today. Enter to send, Shift+Enter for a new line.`}
        </p>
      )}
    </form>
  );
}

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, ErrorText } from "@/components/ui";
import { WithMentions } from "@/features/projects/CommentThread";
import { MentionInput } from "@/features/projects/MentionInput";
import { chatApi, type ChatMessage, type ProjectPerson, type ReportReason } from "@/lib/api";
import { byDay, type ChatGroup, firstNew, flatten, splitLinks } from "@/lib/chat";
import { canWriteTasks, mentionedIds } from "@/lib/mentions";
import { chatMessagesQuery, chatPeopleQuery, chatUnreadQuery, meQuery } from "@/lib/queries";
import { initials } from "@/lib/schedule";
import { useOnline } from "@/lib/useOnline";
import { cn } from "@/lib/utils";

import { BlockedPeople, MessageMenu, ReportedMessages } from "./ChatModeration";
import { useCurrentOrg } from "./useCurrentOrg";

/** À moins de cette distance du bas, un nouveau message fait défiler la discussion. */
const NEAR_BOTTOM = 120;

/** Discussion de groupe : une seule conversation pour tous les membres de l'organisation. */
export function ChatPage() {
  const { orgId } = useCurrentOrg();
  // Changer d'espace repart d'une discussion neuve (brouillon et repère de lecture compris).
  return <Conversation key={orgId} orgId={orgId} />;
}

function Conversation({ orgId }: { orgId: string }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const online = useOnline();
  const { org, role } = useCurrentOrg();
  const { data: me } = useQuery(meQuery);
  const myId = me?.id ?? "";
  const chat = useInfiniteQuery(chatMessagesQuery(orgId));
  const people = useQuery(chatPeopleQuery(orgId));
  const messages = useMemo(() => flatten(chat.data), [chat.data]);
  const latest = chat.data?.pages[0];

  // Repère « Nouveaux messages » : figé à l'ouverture (de la dernière lecture au dernier message
  // présent), il ne bouge plus et n'apparaît pas pour ce qui arrive sous les yeux de la personne.
  const [opened, setOpened] = useState<{ from: string; to: string } | null>(null);
  if (opened === null && latest)
    setOpened({ from: latest.last_read_at, to: latest.items.at(-1)?.created_at ?? "" });
  const newId = opened && myId ? firstNew(messages, opened.from, opened.to, myId) : null;
  const days = useMemo(() => byDay(messages, newId), [messages, newId]);

  const list = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  // Hauteur avant l'arrivée de messages plus anciens, pour garder la lecture au même endroit.
  const heightBefore = useRef<number | null>(null);
  const [below, setBelow] = useState(false);
  const lastId = messages.at(-1)?.id;
  const firstId = messages[0]?.id;

  const toBottom = () => {
    if (list.current) list.current.scrollTop = list.current.scrollHeight;
    atBottom.current = true;
    setBelow(false);
  };
  useLayoutEffect(() => {
    if (!lastId) return;
    if (atBottom.current) toBottom();
    else setBelow(true);
  }, [lastId]);
  useLayoutEffect(() => {
    if (heightBefore.current !== null && list.current) {
      list.current.scrollTop += list.current.scrollHeight - heightBefore.current;
      heightBefore.current = null;
    }
  }, [firstId]);

  // Lu : la page est à l'écran et la personne est en bas de la discussion.
  const marked = useRef<string | null>(null);
  const markRead = () => {
    if (!lastId || marked.current === lastId || !atBottom.current || document.hidden) return;
    marked.current = lastId;
    chatApi.read(orgId, lastId).then(
      () => {
        void queryClient.invalidateQueries({ queryKey: chatUnreadQuery(orgId).queryKey });
        void queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "notifications"] });
      },
      () => {
        // Réseau coupé : le prochain passage réessaiera.
        marked.current = null;
      },
    );
  };
  useEffect(() => {
    markRead();
    document.addEventListener("visibilitychange", markRead);
    return () => document.removeEventListener("visibilitychange", markRead);
  });

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "chat"] });
  const remove = useMutation({
    mutationFn: (id: string) => chatApi.remove(orgId, id),
    onSuccess: refresh,
  });

  const report = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: ReportReason }) =>
      chatApi.report(orgId, id, reason),
    onSuccess: refresh,
  });
  const block = useMutation({
    mutationFn: (userId: string) => chatApi.block(orgId, userId),
    onSuccess: refresh,
  });

  const dayLabel = (day: string) => {
    const date = new Date(`${day}T12:00:00`);
    const distance = Math.round((new Date().setHours(12, 0, 0, 0) - date.getTime()) / 86_400_000);
    if (distance === 0) return t("chat.today");
    if (distance === 1) return t("chat.yesterday");
    return date.toLocaleDateString(i18n.language, {
      weekday: "long",
      day: "numeric",
      month: "long",
      year: "numeric",
    });
  };

  return (
    <section
      aria-label={t("chat.title")}
      className="flex h-[calc(100dvh-10.5rem)] min-h-96 flex-col overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm md:h-[calc(100dvh-8.5rem)]"
    >
      <header className="border-b border-slate-200/80 px-4 py-3">
        <h1 className="text-base font-semibold text-slate-900">{t("chat.title")}</h1>
        <p className="text-xs text-slate-500">
          {org?.name}
          {people.data && ` · ${t("chat.members", { count: people.data.length })}`}
          {latest &&
            latest.retention_months > 0 &&
            ` · ${t("chat.retention", { count: latest.retention_months })}`}
        </p>
        <BlockedPeople orgId={orgId} onChange={refresh} />
        {org?.role === "admin" && <ReportedMessages orgId={orgId} onChange={refresh} />}
      </header>

      <div className="relative min-h-0 flex-1">
        <div
          ref={list}
          // Lu par les lecteurs d'écran à mesure que les messages arrivent.
          role="log"
          aria-label={t("chat.messages")}
          tabIndex={0}
          onScroll={(e) => {
            const el = e.currentTarget;
            atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM;
            if (atBottom.current) {
              setBelow(false);
              markRead();
            }
          }}
          className="h-full overflow-y-auto overscroll-contain px-3 py-4 sm:px-4"
        >
          {chat.hasNextPage && (
            <div className="mb-4 text-center">
              <Button
                size="sm"
                variant="ghost"
                disabled={chat.isFetchingNextPage}
                onClick={() => {
                  heightBefore.current = list.current?.scrollHeight ?? null;
                  void chat.fetchNextPage();
                }}
              >
                {t("chat.older")}
              </Button>
            </div>
          )}
          {chat.isPending ? (
            <p className="text-sm text-slate-500">{t("common.loading")}</p>
          ) : (
            messages.length === 0 &&
            !chat.error && (
              <div className="flex h-full flex-col items-center justify-center gap-2 text-center">
                <Icon name="comment" className="size-8 text-slate-300" />
                <p className="max-w-xs text-sm text-slate-500">{t("chat.empty")}</p>
              </div>
            )
          )}
          {days.map(({ day, groups }) => (
            <div key={day}>
              <Divider>{dayLabel(day)}</Divider>
              {groups.map((group) => (
                <div key={group.messages[0].id}>
                  {group.messages[0].id === newId && <Divider accent>{t("chat.new")}</Divider>}
                  <Group
                    group={group}
                    mine={group.authorId === myId}
                    people={people.data ?? []}
                    removing={remove.isPending}
                    onReport={(id, reason) => report.mutate({ id, reason })}
                    onBlock={(userId, name) => {
                      if (window.confirm(t("chat.blockConfirm", { name }))) block.mutate(userId);
                    }}
                    onRemove={(id) => {
                      if (window.confirm(t("chat.deleteConfirm"))) remove.mutate(id);
                    }}
                  />
                </div>
              ))}
            </div>
          ))}
        </div>
        {below && (
          <Button
            size="sm"
            className="absolute bottom-3 left-1/2 -translate-x-1/2 shadow-lg"
            onClick={() => {
              toBottom();
              markRead();
            }}
          >
            {t("chat.jump")}
          </Button>
        )}
      </div>

      <footer className="space-y-2 border-t border-slate-200/80 px-3 py-3 sm:px-4">
        {!online && <p className="text-xs text-mango-700">{t("chat.offline")}</p>}
        <ErrorText error={chat.error ?? remove.error ?? report.error ?? block.error} />
        {canWriteTasks(role) ? (
          <Composer
            orgId={orgId}
            people={(people.data ?? []).filter((p) => p.user_id !== myId)}
            onSent={async () => {
              atBottom.current = true;
              await refresh();
            }}
          />
        ) : (
          <p className="text-sm text-slate-500">{t("chat.readOnly")}</p>
        )}
      </footer>
    </section>
  );
}

function Divider({ accent, children }: { accent?: boolean; children: ReactNode }) {
  return (
    <div
      className={cn(
        "my-3 flex items-center gap-3 text-xs font-medium first-letter:uppercase",
        accent ? "text-mango-700" : "text-slate-500",
      )}
    >
      <span className={cn("h-px flex-1", accent ? "bg-mango-600/40" : "bg-slate-200")} />
      {children}
      <span className={cn("h-px flex-1", accent ? "bg-mango-600/40" : "bg-slate-200")} />
    </div>
  );
}

function Group({
  group,
  mine,
  people,
  removing,
  onRemove,
  onReport,
  onBlock,
}: {
  group: ChatGroup;
  mine: boolean;
  people: ProjectPerson[];
  removing: boolean;
  onRemove: (id: string) => void;
  onReport: (id: string, reason: ReportReason) => void;
  onBlock: (userId: string, name: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const name = group.authorName ?? t("comments.formerMember");
  const time = (iso: string) =>
    new Date(iso).toLocaleTimeString(i18n.language, { hour: "2-digit", minute: "2-digit" });
  return (
    <div className={cn("mb-3 flex gap-2.5", mine && "flex-row-reverse")}>
      {!mine && (
        <span
          aria-hidden="true"
          className="mt-0.5 inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-xs font-semibold text-slate-700"
        >
          {initials(name)}
        </span>
      )}
      <div
        className={cn(
          "flex max-w-[85%] min-w-0 flex-col gap-1 sm:max-w-[75%]",
          mine && "items-end",
        )}
      >
        <p className="text-xs text-slate-500">
          <span className={cn("font-semibold text-slate-800", mine && "sr-only")}>{name}</span>{" "}
          {time(group.messages[0].created_at)}
        </p>
        {group.messages.map((m) => (
          <div
            key={m.id}
            className={cn("group flex max-w-full items-center gap-1", mine && "flex-row-reverse")}
          >
            <p
              title={time(m.created_at)}
              className={cn(
                "min-w-0 rounded-2xl px-3 py-2 text-sm break-words whitespace-pre-wrap text-slate-900",
                mine ? "bg-brand-100" : "bg-slate-100",
              )}
            >
              <Body message={m} people={people} />
            </p>
            {!mine && (
              <MessageMenu
                reported={!!m.reported}
                name={name}
                onReport={(reason) => onReport(m.id, reason)}
                onBlock={group.authorId ? () => onBlock(group.authorId!, name) : undefined}
              />
            )}
            {m.can_delete && (
              <button
                type="button"
                aria-label={t("chat.delete")}
                title={t("chat.delete")}
                disabled={removing}
                onClick={() => onRemove(m.id)}
                // Toujours visible au doigt ; au survol ou au clavier avec une souris.
                className="shrink-0 rounded p-1 text-slate-400 hover:text-red-700 focus-visible:opacity-100 pointer-fine:opacity-0 pointer-fine:group-hover:opacity-100 pointer-fine:focus-visible:opacity-100"
              >
                <Icon name="close" className="size-3.5" />
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function Body({ message, people }: { message: ChatMessage; people: ProjectPerson[] }) {
  return splitLinks(message.body).map((part, i) =>
    part.href ? (
      <a
        key={i}
        href={part.href}
        target="_blank"
        rel="noopener noreferrer nofollow"
        className="text-brand-800 wrap-anywhere underline"
      >
        {part.text}
      </a>
    ) : (
      <WithMentions key={i} text={part.text} people={people} />
    ),
  );
}

function Composer({
  orgId,
  people,
  onSent,
}: {
  orgId: string;
  people: ProjectPerson[];
  onSent: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  // Clavier tactile : Entrée va à la ligne, comme dans les messageries ; le bouton envoie.
  const [touch] = useState(() => window.matchMedia?.("(pointer: coarse)").matches ?? false);
  const send = useMutation({
    mutationFn: (body: string) => chatApi.post(orgId, body, mentionedIds(body, people)),
    onSuccess: async (_, body) => {
      // Ce qui a été tapé pendant l'envoi reste dans le champ.
      setText((current) => (current.trim() === body ? "" : current));
      await onSent();
    },
  });
  const submit = () => {
    if (text.trim() && !send.isPending) send.mutate(text.trim());
  };
  return (
    <>
      <div className="flex items-end gap-2">
        <div className="min-w-0 flex-1">
          <MentionInput
            multiline
            rows={2}
            above
            submitOnEnter={!touch}
            value={text}
            onChange={setText}
            people={people}
            label={t("chat.label")}
            placeholder={t("chat.placeholder")}
            maxLength={4000}
            onSubmit={submit}
          />
        </div>
        <Button disabled={!text.trim() || send.isPending} onClick={submit}>
          {t("chat.send")}
        </Button>
      </div>
      <ErrorText error={send.error} />
      <p className="text-xs text-slate-500">{t("chat.help")}</p>
    </>
  );
}

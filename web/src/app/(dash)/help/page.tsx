import { Clock, Hand, LifeBuoy, ListChecks, Mail, Sparkles, UserCheck, Wallet } from "lucide-react";
import type { Metadata } from "next";

import { HelpBrowser, type HelpTopic } from "@/components/dashboard/help-browser";
import { STAGE_LABELS, StageDot } from "@/components/dashboard/stage";
import type { Stage } from "@/lib/engine-types";
import { ZONE_WORDS } from "@/lib/format";

export const metadata: Metadata = { title: "Help" };

// What a post's status means, in the four stages the rest of the dashboard colours by. The labels must match the
// engine's (engine/dashboard/views.py STATUS_LABELS): tests/test_dashboard.py checks that every one is explained here.
const STATUSES: { stage: Stage; items: [string, string][] }[] = [
  {
    stage: "making",
    items: [
      ["Waiting to start", "Picked; the engine starts on it within minutes."],
      ["Writing the script", "Claude is writing the words, which are then checked against the product's rules."],
      ["Script ready", "The words passed every check."],
      ["Rendering", "The video or image is being made."],
      ["Rendered", "Made and checked; about to go to the poster."],
      ["Sending to the poster", "Being put in the social poster's Inbox."],
      ["Reading the feedback", "You rejected it; the engine is reading your comment."],
    ],
  },
  {
    stage: "with_people",
    items: [
      ["With the founder", "Waiting for your approval in the social poster."],
      ["Rejected", "You rejected it; the engine is deciding what to do next."],
      ["With marketing", "Left for marketing to decide, after two new versions or unclear feedback."],
    ],
  },
  { stage: "done", items: [["Posted", "Approved and published by the social poster."]] },
  {
    stage: "stopped",
    items: [
      ["Not posted", "You said not to post it, so the idea was dropped and is not suggested again."],
      ["Withdrawn", "Pulled back from the dashboard before you decided."],
      ["No template yet", "The picked idea needs a kind of post the engine cannot make yet."],
      ["Failed", "It could not be made; an email explains why."],
    ],
  },
];

const DAY: [string, string][] = [
  ["6:00", "Research: what med spa owners and staff are saying online (only when more is needed)."],
  ["8:00", "Marketing gets 5 ideas, each backed by what research found."],
  ["12:00", "A reminder to marketing, only if nothing is picked yet."],
  ["15:00", "Nothing picked: the engine chooses the top idea."],
  ["Minutes later", "The post is made, checked, and sent to you in the social poster."],
  ["Friday 16:00", "A weekly summary by email."],
];

const EMAILS: [string, string][] = [
  ["Weekly summary", "Fridays: what was suggested, picked, made and posted, and the month's spend."],
  ["At 80% of its monthly cap", "Spend is getting close to the monthly limit."],
  ["Paused: the monthly cap is reached", "Paid work has stopped until the 1st of next month. Nothing is lost."],
  ["No post made", "The day's post could not be made; the email says why."],
  ["A job failed, or something needs a look", "Usually needs nothing from you: the person looking after the engine handles it."],
];

export default function HelpPage() {
  const topics: HelpTopic[] = [
    {
      value: "about",
      label: "What it does",
      group: "Getting started",
      icon: <Sparkles className="size-4" />,
      content: (
        <div className="grid gap-3">
          <p>
            The content engine finds what med spa owners and staff are talking about online, suggests posts about it to
            marketing every weekday, and makes the one they pick: a short video or an image, with its captions.
          </p>
          <p className="text-muted-foreground">
            Nothing is ever published without your approval in the social poster. The engine only puts the finished post
            in front of you.
          </p>
        </div>
      ),
    },
    {
      value: "your-part",
      label: "Your part",
      group: "Getting started",
      icon: <UserCheck className="size-4" />,
      content: (
        <ul className="grid list-disc gap-2 pl-5">
          <li>Approve or reject posts in the social poster, as you do now.</li>
          <li>
            When you reject one, say why in your comment. Ask for changes and the engine makes a new version (at most
            twice); say not to post it and the idea is dropped for good.
          </li>
          <li>Everything in this dashboard is for looking, plus two buttons: Pause and Withdraw.</li>
          <li>
            Lost an approval email? Open the post here and press Send the review link again: the social poster
            emails you a fresh link (at most once every 30 minutes).
          </li>
        </ul>
      ),
    },
    {
      value: "day",
      label: "A normal weekday",
      group: "Getting started",
      icon: <Clock className="size-4" />,
      content: (
        <div className="grid gap-3">
          <p className="text-sm text-muted-foreground">{ZONE_WORDS === "Central" ? "US Central time" : ZONE_WORDS}, on the engine&apos;s run days.</p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-2.5">
            {DAY.map(([when, what]) => (
              <Row key={when} term={when} detail={what} />
            ))}
          </dl>
        </div>
      ),
    },
    {
      value: "statuses",
      label: "Post statuses",
      group: "Using the dashboard",
      icon: <ListChecks className="size-4" />,
      content: (
        <div className="grid gap-6 sm:grid-cols-2">
          {STATUSES.map(({ stage, items }) => (
            <section key={stage} aria-label={STAGE_LABELS[stage]} className="grid content-start gap-2">
              <h3 className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
                <StageDot stage={stage} />
                {STAGE_LABELS[stage]}
              </h3>
              <dl className="grid gap-2">
                {items.map(([label, meaning]) => (
                  <div key={label}>
                    <dt className="font-medium">{label}</dt>
                    <dd className="text-muted-foreground">{meaning}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
        </div>
      ),
    },
    {
      value: "buttons",
      label: "Pause and Withdraw",
      group: "Using the dashboard",
      icon: <Hand className="size-4" />,
      content: (
        <dl className="grid gap-4">
          <div>
            <dt className="font-medium">Pause</dt>
            <dd className="text-muted-foreground">
              On the Overview, in the Engine box. Stops all research, ideas and post-making until you press Resume. Ideas
              marketing picks meanwhile are made after you resume.
            </dd>
          </div>
          <div>
            <dt className="font-medium">Withdraw</dt>
            <dd className="text-muted-foreground">
              On a post&apos;s page, until you have decided on it. You have 6 seconds to undo; after that a post already in
              the social poster is cancelled there too.
            </dd>
          </div>
        </dl>
      ),
    },
    {
      value: "emails",
      label: "Emails you may get",
      group: "Emails and money",
      icon: <Mail className="size-4" />,
      content: (
        <dl className="grid gap-4">
          {EMAILS.map(([subject, meaning]) => (
            <div key={subject}>
              <dt className="font-medium">{subject}</dt>
              <dd className="text-muted-foreground">{meaning}</dd>
            </div>
          ))}
        </dl>
      ),
    },
    {
      value: "money",
      label: "Money",
      group: "Emails and money",
      icon: <Wallet className="size-4" />,
      content: (
        <p>
          Claude, the AI behind research, ideas and scripts, has a monthly limit, shown on the Spend page. An email comes
          at 80%; at 100% paid work stops until the next month. Hosting and email cost little at this volume.
        </p>
      ),
    },
    {
      value: "contact",
      label: "Who to ask",
      group: "Emails and money",
      icon: <LifeBuoy className="size-4" />,
      content: (
        <p>
          Kenneth looks after the engine. The full guide for whoever looks after it is the runbook in the engine&apos;s code
          repository (docs/RUNBOOK.md): every email, every account, and how to change a key.
        </p>
      ),
    },
  ];
  return (
    <div className="grid gap-8">
      <div className="grid max-w-2xl gap-2">
        <h1 className="font-heading text-3xl">Help</h1>
        <p className="text-muted-foreground">Pick a topic, or start at the top and follow Next.</p>
      </div>
      <HelpBrowser topics={topics} />
    </div>
  );
}

function Row({ term, detail }: { term: string; detail: string }) {
  return (
    <>
      <dt className="font-medium tabular-nums whitespace-nowrap">{term}</dt>
      <dd className="text-muted-foreground">{detail}</dd>
    </>
  );
}

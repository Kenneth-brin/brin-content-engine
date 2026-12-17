"use client";

import { LoaderCircle, MailCheck, Send } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { reviewAgain } from "@/app/actions";
import { Button } from "@/components/ui/button";

/** For a post waiting for the founder: the social poster emails him its review link again. The link goes to his
 *  inbox only; the poster allows one such email per post every 30 minutes and says so if asked sooner. */
export function ReviewAgainButton({ id }: { id: number }) {
  const [pending, setPending] = useState(false);
  const [sent, setSent] = useState(false);
  return (
    <Button
      type="button"
      variant="outline"
      disabled={pending}
      aria-busy={pending}
      onClick={async () => {
        setPending(true);
        const result = await reviewAgain(id);
        setPending(false);
        if (result.ok) {
          setSent(true);
          toast.success(result.message);
        } else {
          toast.error(result.message);
        }
      }}
      className="h-10 gap-2 rounded-full px-4"
    >
      {pending ? (
        <LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
      ) : sent ? (
        <MailCheck className="size-4" aria-hidden="true" />
      ) : (
        <Send className="size-4" aria-hidden="true" />
      )}
      {sent ? "Review link sent" : "Send the review link again"}
    </Button>
  );
}

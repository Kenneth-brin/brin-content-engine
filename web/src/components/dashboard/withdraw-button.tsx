"use client";

import { X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { withdrawPost } from "@/app/actions";
import FuseButton from "@/components/FuseButton";
import { useDark } from "@/lib/use-dark";

const UNDO_MS = 6000;

/** Withdraw a post. Nothing is sent until the fuse has burned out; Undo before then changes nothing. */
export function WithdrawButton({ id, withPoster }: { id: number; withPoster: boolean }) {
  const router = useRouter();
  const dark = useDark();
  const [armed, setArmed] = useState(false);
  return (
    <div className="grid justify-items-start gap-2">
      <FuseButton
        label="Withdraw"
        undoLabel="Undo"
        doneLabel="Withdrawing"
        icon={<X className="size-4" aria-hidden="true" />}
        commitOn="fuseEnd"
        settle="reset"
        undoWindow={UNDO_MS}
        size="md"
        background={dark ? "#3A1E25" : "#FBE9E7"}
        color={dark ? "#FFB4AB" : "#8C1D18"}
        fuseColor="#F2C46D"
        onPhaseChange={(phase) => setArmed(phase === "armed")}
        onCommit={async () => {
          const result = await withdrawPost(id);
          if (result.ok) toast.success(result.message);
          else toast.error(result.message);
          router.refresh();
        }}
      />
      <p className="min-h-4 text-xs text-muted-foreground" aria-live="polite">
        {armed ? `Withdrawing in ${UNDO_MS / 1000}s${withPoster ? ". The poster will tell everyone" : ""}.` : ""}
      </p>
    </div>
  );
}

import Link from "next/link";

// Inside the app (header and navigation stay): a post that does not exist, or an address that never did.
export default function NotFound() {
  return (
    <div className="grid max-w-md gap-4 py-16">
      <h1 className="font-heading text-3xl">Nothing here</h1>
      <p className="text-muted-foreground">That post does not exist, or the address is mistyped.</p>
      <Link href="/posts" className="w-fit rounded-full bg-primary px-4 py-2 text-sm font-medium text-primary-foreground no-underline">
        All posts
      </Link>
    </div>
  );
}

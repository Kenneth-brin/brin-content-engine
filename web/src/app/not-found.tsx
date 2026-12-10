import Link from "next/link";

// An address that matches no page at all (outside the signed-in app).
export default function NotFound() {
  return (
    <main className="mx-auto grid w-full max-w-sm gap-4 px-5 py-16">
      <h1 className="font-heading text-3xl">Nothing here</h1>
      <p className="text-muted-foreground">This address does not exist.</p>
      <Link href="/" className="w-fit rounded-full bg-primary px-4 py-2 text-sm font-medium text-primary-foreground no-underline">
        Go to the content engine
      </Link>
    </main>
  );
}

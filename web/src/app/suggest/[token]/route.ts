// Marketing's "Suggest something" links from the ideas email: the engine's own page, passed through.
import { passThrough } from "@/lib/engine";

const TOKEN = /^[A-Za-z0-9_-]{1,200}$/;

async function handle(request: Request, { params }: RouteContext<"/suggest/[token]">) {
  const { token } = await params;
  if (!TOKEN.test(token)) return new Response("This link is not valid.", { status: 404 });
  return passThrough(request, `/suggest/${token}`);
}

export { handle as GET, handle as POST };

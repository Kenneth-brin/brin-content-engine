// A post's still (the image, or a frame of the reel), streamed from the engine for a signed-in person only.
import { api, SignedOut } from "@/lib/engine";
import { sessionToken } from "@/lib/session";

export async function GET(_: Request, { params }: RouteContext<"/posts/[id]/thumb">) {
  const { id } = await params;
  const session = await sessionToken();
  if (!session || !/^\d{1,9}$/.test(id)) return new Response(null, { status: 404 });
  try {
    const upstream = await api.thumb(session, Number(id));
    if (!upstream.ok) return new Response(null, { status: 404 });
    return new Response(upstream.body, {
      headers: {
        "content-type": upstream.headers.get("content-type") ?? "application/octet-stream",
        "cache-control": "private, no-store",
      },
    });
  } catch (error) {
    return new Response(null, { status: error instanceof SignedOut ? 401 : 503 });
  }
}

// Railway's health check: the engine's own answer (settings and database), passed through.
import { passThrough } from "@/lib/engine";

export function GET(request: Request) {
  return passThrough(request, "/health");
}

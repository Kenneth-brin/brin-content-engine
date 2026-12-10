// The session cookie's name and shape, shared by the proxy (which may not import server-only code) and
// lib/session.ts. The cookie holds only the engine's session token; its shape is checked here, its validity
// by the engine.
export const SESSION_COOKIE = "engine_session";
export const SESSION_TOKEN = /^[A-Za-z0-9_-]{16,200}$/;

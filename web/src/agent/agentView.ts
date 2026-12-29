/** One route contract for the page, live composer and session actions. */
export type AgentView = "chat" | "discover" | "memory" | "drafts";
export function agentView(search: string): AgentView {
  const raw = new URLSearchParams(search).get("view");
  return raw === "discover" || raw === "memory" || raw === "drafts" ? raw : "chat";
}
export function isAgentPage(pathname: string): boolean {
  return pathname === "/agent" || pathname.startsWith("/agent/");
}
export function isAgentChat(pathname: string, search: string): boolean {
  return isAgentPage(pathname) && agentView(search) === "chat";
}

/**
 * 外链白名单（与 Java CatalogValidation.url 一致）：只放行 https、指定主机与路径前缀、
 * 不带账号信息和端口。不合格的链接一律不渲染，避免 javascript: 等协议注入（P1-02 / Antigravity P1-2）。
 */
const RULES = {
  maps: { host: 'www.google.com', path: '/maps/' },
  delivery: { host: 'www.ubereats.com', path: '/au/store/' },
} as const;

export type LinkKind = keyof typeof RULES | 'source';

export function safeExternalUrl(raw: string | null | undefined, kind: LinkKind): string | null {
  if (!raw || raw.length > 2048) return null;
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    return null;
  }
  if (url.protocol !== 'https:' || url.username || url.password || url.port) return null;
  if (kind !== 'source') {
    const rule = RULES[kind];
    if (url.hostname !== rule.host || !url.pathname.startsWith(rule.path)) return null;
  }
  return url.toString();
}

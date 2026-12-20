/**
 * 五位可选 AI 娘（规范 §3.3）。只换形象，不切换模型（ADR 0014）：
 * 这里刻意没有 provider / model 字段，组件也不读取或发送这类信息。
 */
export const AGENT_KEYS = ['gpt', 'claude', 'gemini', 'grok', 'deepseek'] as const;
export type AgentKey = (typeof AGENT_KEYS)[number];
export const DEFAULT_AGENT: AgentKey = 'gpt';

export type MascotState = 'idle' | 'thinking' | 'speaking' | 'error';
export type MascotKind = 'full' | 'bust' | 'avatar';

export function isAgentKey(v: string): v is AgentKey {
  return (AGENT_KEYS as readonly string[]).includes(v);
}

/** 立绘路径：public/persona/<agent>/{full,idle,thinking,speaking,error}.webp */
export function mascotSrc(agent: AgentKey, state: MascotState, kind: MascotKind): string {
  if (kind === 'full') return `/persona/${agent}/full.webp`;
  // 圆形小头像用 112px 裁切图（约 4KB），不再拿 640px 半身像缩小显示（P3-02）
  if (kind === 'avatar') return `/persona/${agent}/avatar.webp`;
  return `/persona/${agent}/${state}.webp`;
}

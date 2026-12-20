import { mascotSrc, type AgentKey, type MascotKind, type MascotState } from './agents';

interface Props {
  agent: AgentKey;
  state?: MascotState;
  kind: MascotKind;
  className?: string;
}

/**
 * 看板娘立绘（规范 §3.4）。纯装饰：alt="" + aria-hidden，角色名与状态由相邻文字 / aria-live 区域给出。
 * 状态切换只换图，不做动画。
 */
export function Mascot({ agent, state = 'idle', kind, className }: Props) {
  return (
    <img
      className={['mascot', kind, className].filter(Boolean).join(' ')}
      src={mascotSrc(agent, state, kind)}
      alt=""
      aria-hidden="true"
      data-agent={agent}
      data-state={kind === 'full' ? 'idle' : state}
      data-kind={kind}
      decoding="async"
      // 全身像在首屏，立即加载；半身像和头像可能在手机端被隐藏的侧栏里，延迟到可见时再加载（P3-02）
      loading={kind === 'full' ? 'eager' : 'lazy'}
      draggable={false}
    />
  );
}

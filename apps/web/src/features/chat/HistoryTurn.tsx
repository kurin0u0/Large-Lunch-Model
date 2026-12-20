import { useTranslation } from 'react-i18next';
import type { ConversationTurn } from '@/api/types';
import { NoticeCard, ResultBlock } from './ChatCards';

/**
 * 历史会话里的一轮（规范 §6.1“历史推荐失效”）。
 * - 有结果：照常显示复核过的卡片；空结果只写一句；
 * - COMPLETED 但结果为 null：服务端因数据变更隐藏了旧卡，给“按现在的数据重新问”；
 * - 已停止 / 失败 / 仍在处理：各写一句说明，不显示空白。
 */
export function HistoryTurn({
  turn,
  agentName,
  onAskAgain,
}: {
  turn: ConversationTurn;
  agentName: string;
  onAskAgain: (message: string) => void;
}) {
  const { t } = useTranslation();
  const note = (text: string, testId: string) => (
    <div className="msg ai" data-testid={testId}>
      <div className="by">{agentName}</div>
      <span className="src">{text}</span>
    </div>
  );
  const body = () => {
    if (turn.result && !turn.result.emptyReason) return <ResultBlock r={turn.result} />;
    if (turn.result?.emptyReason)
      return (
        <div className="msg ai">
          <div className="by">{agentName}</div>
          {turn.result.emptyReason === 'STRICT_NO_VERIFIED_DATA'
            ? t('chat.card.strictTitle')
            : t('chat.card.noCandTitle')}
        </div>
      );
    switch (turn.state) {
      case 'COMPLETED':
        return (
          <NoticeCard
            testId="stale-card"
            title={t('chat.card.staleTitle')}
            actions={
              <button
                className="btn sm primary"
                type="button"
                onClick={() => onAskAgain(turn.message)}
              >
                {t('chat.card.staleAsk')}
              </button>
            }
          >
            <p>{t('chat.card.staleBody')}</p>
          </NoticeCard>
        );
      case 'CANCELLED':
        return note(t('chat.historyCancelled'), 'history-cancelled');
      case 'FAILED':
        return note(t('chat.historyFailed'), 'history-failed');
      default:
        return note(t('chat.historyRunning'), 'history-running');
    }
  };
  return (
    <>
      <div className="msg me">{turn.message}</div>
      {body()}
    </>
  );
}

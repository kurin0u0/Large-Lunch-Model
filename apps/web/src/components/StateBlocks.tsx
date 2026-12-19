import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

/** §6.2 加载中：两张骨架卡 + role=status 提示 */
export function LoadingCards({ text }: { text?: string }) {
  const { t } = useTranslation();
  return (
    <div>
      <div className="card result skel" aria-hidden="true">
        <div className="thumb" />
        <div>
          <i />
          <i />
          <i />
        </div>
      </div>
      <div className="card result skel" aria-hidden="true">
        <div className="thumb" />
        <div>
          <i />
          <i />
          <i />
        </div>
      </div>
      <p className="src" role="status">
        {text ?? t('common.loading')}
      </p>
    </div>
  );
}

export function EmptyBlock({
  title,
  children,
  actions,
  error = false,
  testId,
}: {
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
  error?: boolean;
  testId?: string;
}) {
  return (
    <div
      className={error ? 'empty err' : 'empty'}
      role={error ? 'alert' : undefined}
      data-testid={testId}
    >
      <h3>{title}</h3>
      {children}
      {actions && <div className="acts">{actions}</div>}
    </div>
  );
}

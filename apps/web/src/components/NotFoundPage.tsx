import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { EmptyBlock } from './StateBlocks';

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <div className="wrap">
      <h1 className="h-serif">{t('notFound.title')}</h1>
      <EmptyBlock
        title={t('notFound.body')}
        actions={
          <Link className="btn sm" to="/">
            {t('notFound.home')}
          </Link>
        }
      />
    </div>
  );
}

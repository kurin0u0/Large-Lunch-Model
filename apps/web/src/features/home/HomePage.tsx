import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { Icon } from '@/components/Icon';
import { SydneySkyline } from '@/components/SydneySkyline';
import { Mascot } from '@/features/persona/Mascot';
import { usePrefs } from '@/stores/prefs';
import { filtersToSearch, EMPTY_FILTERS } from '@/features/catalog/filters';
import { useCoverage } from '@/features/catalog/queries';

/** 首页（规范 §5.1）：首屏可见 mode 切换、搜索框与“问 AI 娘”入口；不使用轮播。 */
export function HomePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const agent = usePrefs((s) => s.agent);
  const setMode = usePrefs((s) => s.setMode);
  const [type, setType] = useState<'dishes' | 'restaurants'>('dishes');
  const [q, setQ] = useState('');
  const coverage = useCoverage();

  const go = (patch: Partial<typeof EMPTY_FILTERS>) =>
    navigate(`/search?${filtersToSearch({ ...EMPTY_FILTERS, ...patch }).toString()}`);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    go({ tab: type, q: q.trim() });
  };

  return (
    <>
      <section className="hero" aria-labelledby="home-title">
        <div>
          <span className="tag">
            {coverage.count != null
              ? t('home.coverageTag', { areas: coverage.areas, count: coverage.count })
              : coverage.areas}
          </span>
          <h1 id="home-title" className="h-serif">
            {t('home.titleLine1')}
            <br />
            <em>{t('home.titleLine2')}</em>
          </h1>
          <p className="muted" style={{ margin: 0, maxWidth: '34em' }}>
            {t('home.lead')}
          </p>
          <form
            className="search"
            role="search"
            aria-label={t('home.searchLabel')}
            onSubmit={submit}
          >
            <label className="vh" htmlFor="home-qtype">
              {t('home.searchType')}
            </label>
            <select
              id="home-qtype"
              value={type}
              onChange={(e) => setType(e.target.value as typeof type)}
            >
              <option value="dishes">{t('home.typeDish')}</option>
              <option value="restaurants">{t('home.typeRestaurant')}</option>
            </select>
            <label className="vh" htmlFor="home-q">
              {t('home.keyword')}
            </label>
            <input
              id="home-q"
              value={q}
              placeholder={t('home.placeholder')}
              onChange={(e) => setQ(e.target.value)}
            />
            <button type="submit">{t('home.submit')}</button>
          </form>
          <div className="quick">
            <button
              type="button"
              className="chip on"
              onClick={() => go({ areas: ['sydney_kingsford'] })}
            >
              {t('home.quickArea')}
            </button>
            <button
              type="button"
              className="chip"
              onClick={() => go({ tab: 'dishes', maxPrice: '18.00' })}
            >
              {t('home.quickBudget')}
            </button>
            <button type="button" className="chip" onClick={() => go({ allergens: ['peanut'] })}>
              {t('home.quickPeanut')}
            </button>
            <Link className="btn sm" to="/chat" style={{ marginLeft: 'auto' }}>
              <Icon name="chat" />
              {t('home.askAi')}
            </Link>
          </div>
        </div>
        <div className="mascot-box tone">
          <SydneySkyline mini />
          <Mascot agent={agent} kind="full" />
          <p className="bubble" data-testid="hello-bubble">
            {t(`persona.agents.${agent}.hello`)}
          </p>
        </div>
      </section>
      <div className="entries">
        <Link
          className="card entry"
          to={`/search?${filtersToSearch(EMPTY_FILTERS).toString()}`}
          onClick={() => setMode('DINE_IN')}
        >
          <span className="k">{t('home.entryDineK')}</span>
          <h2 style={{ margin: 0, fontSize: 18 }}>{t('home.entryDineT')}</h2>
          <span className="muted">{t('home.entryDineD')}</span>
        </Link>
        <Link
          className="card entry"
          to={`/search?${filtersToSearch(EMPTY_FILTERS).toString()}`}
          onClick={() => setMode('DELIVERY')}
        >
          <span className="k">{t('home.entryDelivK')}</span>
          <h2 style={{ margin: 0, fontSize: 18 }}>{t('home.entryDelivT')}</h2>
          <span className="muted">{t('home.entryDelivD')}</span>
        </Link>
        <Link
          className="card entry"
          to={`/search?${filtersToSearch({ ...EMPTY_FILTERS, tab: 'dishes', maxPrice: '15.00' }).toString()}`}
        >
          <span className="k">{t('home.entryBudgetK')}</span>
          <h2 style={{ margin: 0, fontSize: 18 }}>{t('home.entryBudgetT')}</h2>
          <span className="muted">{t('home.entryBudgetD')}</span>
        </Link>
      </div>
      <div className="coverage">
        <Icon name="pin" />
        <span>{t('home.coverage', { date: coverage.updated })}</span>
        <span className="mobile-only">{t('home.coverageMobile')}</span>
      </div>
    </>
  );
}

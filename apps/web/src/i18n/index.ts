import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import zhCN from './locales/zh-CN.json';

/** 规范 C-1：界面文案集中在 messages 文件，组件不写死文案。English 后续补充。 */
export const resources = { 'zh-CN': { translation: zhCN } } as const;

void i18n.use(initReactI18next).init({
  resources,
  lng: 'zh-CN',
  fallbackLng: 'zh-CN',
  interpolation: { escapeValue: false },
  returnNull: false,
});

export default i18n;

import { useEffect, useState, type ReactNode } from 'react';
import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { ConfigProvider, theme as antdTheme } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import { I18nextProvider } from 'react-i18next';
import i18n from '@/i18n';
import { refreshSession } from '@/api/http';
import { retryPendingLogout, watchSession } from '@/features/auth/sessionActions';
import { useReducedMotion } from '@/features/theme/useReducedMotion';
import { useThemeSync } from '@/features/theme/useThemeSync';
import { isLogoutPending } from '@/stores/logoutPending';
import { useSession } from '@/stores/session';
import { createQueryClient } from './queryClient';

/** antd 主题 token 与规范 §2.1 的取值一致（antd 需要具体色值，不能用 CSS 变量） */
const TOKENS = {
  light: {
    colorPrimary: '#3272B6',
    colorText: '#26324F',
    colorBgContainer: '#FFFFFF',
    colorBgElevated: '#FFFAF4',
    colorBorder: '#26324F',
  },
  dark: {
    colorPrimary: '#8CBDF0',
    colorText: '#E8EEF7',
    colorBgContainer: '#1D2944',
    colorBgElevated: '#121A2C',
    colorBorder: '#7487AD',
  },
} as const;

function ThemedAntd({ children }: { children: ReactNode }) {
  const resolved = useThemeSync();
  // 规范 A-5：prefers-reduced-motion 下关闭 antd 动画（CSS 动画由 app.css 的媒体查询关闭）
  const reduced = useReducedMotion();
  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        algorithm: resolved === 'dark' ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
        token: {
          ...TOKENS[resolved],
          borderRadius: 14,
          fontFamily: "'Noto Sans SC','PingFang SC','Microsoft YaHei',system-ui,sans-serif",
          fontSize: 15,
          motion: !reduced,
        },
      }}
    >
      {children}
    </ConfigProvider>
  );
}

/**
 * 页面加载或新开 tab：静默 refresh 换内存 Access Token；上次退出没送达时先补发退出、保持未登录。
 * 同时协调同源其他 tab 的登录、退出和身份变化（ADR 0018）。
 */
function SessionBootstrap({ client }: { client: QueryClient }) {
  useEffect(() => {
    const stop = watchSession(client);
    if (useSession.getState().status === 'unknown') {
      if (isLogoutPending()) {
        useSession.getState().clear();
        void retryPendingLogout();
      } else {
        void refreshSession();
      }
    }
    return stop;
  }, [client]);
  return null;
}

export function Providers({ children, client }: { children: ReactNode; client?: QueryClient }) {
  const [qc] = useState(() => client ?? createQueryClient());
  return (
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={qc}>
        <ThemedAntd>
          <SessionBootstrap client={qc} />
          {children}
        </ThemedAntd>
      </QueryClientProvider>
    </I18nextProvider>
  );
}

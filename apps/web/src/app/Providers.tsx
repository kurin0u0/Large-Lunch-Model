import { useEffect, useState, type ReactNode } from 'react';
import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { ConfigProvider, theme as antdTheme } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import { I18nextProvider } from 'react-i18next';
import i18n from '@/i18n';
import { refreshSession } from '@/api/http';
import { listenLogout } from '@/features/auth/sessionActions';
import { useThemeSync } from '@/features/theme/useThemeSync';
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
          motion: true,
        },
      }}
    >
      {children}
    </ConfigProvider>
  );
}

/** 页面加载或新开 tab：静默 refresh 换内存 Access Token；同时监听其他 tab 的退出广播 */
function SessionBootstrap({ client }: { client: QueryClient }) {
  useEffect(() => {
    if (useSession.getState().status === 'unknown') void refreshSession();
    return listenLogout(client);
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

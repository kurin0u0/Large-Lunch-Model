import {
  Home,
  MapPin,
  MessageSquare,
  Search,
  TriangleAlert,
  User,
  ArrowUpRight,
  type LucideProps,
} from 'lucide-react';

/** 线性 SVG 图标，1.75px stroke，颜色随文字（规范 §2.3）；全部 aria-hidden。 */
const icons = {
  home: Home,
  search: Search,
  chat: MessageSquare,
  user: User,
  pin: MapPin,
  warn: TriangleAlert,
  external: ArrowUpRight,
} as const;

export type IconName = keyof typeof icons;

export function Icon({ name, ...rest }: { name: IconName } & LucideProps) {
  const C = icons[name];
  return <C className="ico" strokeWidth={1.75} aria-hidden="true" focusable="false" {...rest} />;
}

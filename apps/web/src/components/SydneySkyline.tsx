/**
 * 悉尼线稿（规范 §2.4）：悉尼塔、歌剧院、海港大桥、海鸥、海浪、蓝花楹。
 * 单色 skyline 线条，aria-hidden、不可交互。
 */
export function SydneySkyline({ mini = false }: { mini?: boolean }) {
  return (
    <svg
      className={mini ? 'sydney mini' : 'sydney'}
      viewBox="0 0 1200 160"
      preserveAspectRatio="xMidYMax meet"
      aria-hidden="true"
      focusable="false"
      data-testid="sydney-skyline"
    >
      <g
        fill="none"
        style={{ stroke: 'var(--skyline)' }}
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M30 150 V112 H62 V150 M70 150 V96 H100 V150 M108 150 V120 H134 V150 M190 150 V104 H222 V150 M230 150 V126 H254 V150" />
        <path d="M162 150 V40 M156 40 h12 M150 34 h24 l-4 -12 h-16 z M162 22 V8" />
        <path d="M300 136 H540 L530 150 H310 Z" />
        <path d="M318 136 C330 96 360 70 398 62 C384 88 380 112 384 136" />
        <path d="M372 136 C386 104 412 84 446 78 C432 100 428 118 432 136" />
        <path d="M424 136 C436 112 458 96 486 92 C474 108 472 122 476 136" />
        <path d="M468 136 C478 118 494 108 514 106 C506 118 506 128 508 136" />
        <path d="M600 104 H1050" />
        <path d="M648 104 C720 18 930 18 1002 104" />
        <path d="M662 104 C730 40 920 40 988 104" />
        <path d="M700 104 V66 M740 104 V48 M780 104 V38 M825 104 V34 M870 104 V38 M910 104 V48 M950 104 V66" />
        <path d="M622 150 V80 H648 V150 M1002 150 V80 H1028 V150" />
        <path d="M560 40 q7 -7 14 0 q7 -7 14 0 M1080 26 q5 -5 10 0 q5 -5 10 0" />
        <path d={`M0 154 ${'q15 -6 30 0 '.repeat(1)}${'t30 0 '.repeat(39)}`} />
        <path d="M1130 150 V112 M1130 124 l-14 -12 M1130 120 l14 -14" />
      </g>
      <g fill="#A98BDA" opacity={0.55}>
        <circle cx="1112" cy="104" r="12" />
        <circle cx="1130" cy="94" r="15" />
        <circle cx="1150" cy="104" r="12" />
        <circle cx="1122" cy="112" r="9" />
        <circle cx="1142" cy="114" r="9" />
      </g>
    </svg>
  );
}

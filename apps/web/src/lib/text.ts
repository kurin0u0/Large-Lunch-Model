/** 规范 §5.5：消息按 Unicode code point 计数，上限 2,000；同时限制 4,000 UTF-8 字节。 */
export const MAX_CODE_POINTS = 2000;
export const MAX_UTF8_BYTES = 4000;

export function codePointLength(text: string): number {
  let n = 0;
  for (const _ of text) n += 1;
  return n;
}

export function utf8Bytes(text: string): number {
  return new TextEncoder().encode(text).length;
}

/**
 * 与 Java Turn.messageBytes 同一算法：原始 UTF-8 字节 + 两层 JSON 转义的额外字节
 * （引号/反斜杠 +3，\n \r \t \b \f +2，其余控制字符 +6）。
 */
export function embeddedMessageBytes(text: string): number {
  let extra = 0;
  for (let i = 0; i < text.length; i += 1) {
    const c = text.charCodeAt(i);
    if (c === 0x22 || c === 0x5c) extra += 3;
    else if (c === 0x0a || c === 0x0d || c === 0x09 || c === 0x08 || c === 0x0c) extra += 2;
    else if (c < 32) extra += 6;
  }
  return utf8Bytes(text) + extra;
}

export interface LengthCheck {
  codePoints: number;
  bytes: number;
  tooLong: boolean;
}

export function checkMessageLength(text: string): LengthCheck {
  const codePoints = codePointLength(text);
  const bytes = embeddedMessageBytes(text);
  return {
    codePoints,
    bytes,
    tooLong: codePoints > MAX_CODE_POINTS || bytes > MAX_UTF8_BYTES,
  };
}

/** 邮箱打码：wen@example.com → w***@example.com */
export function maskEmail(email: string): string {
  const [name = '', domain = ''] = email.split('@');
  if (!domain) return email;
  return `${name.slice(0, 1)}***@${domain}`;
}

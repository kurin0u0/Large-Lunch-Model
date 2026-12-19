import {
  checkMessageLength,
  codePointLength,
  embeddedMessageBytes,
  maskEmail,
  utf8Bytes,
} from '../text';

describe('消息长度（规范 §5.5）', () => {
  it('按 code point 计数，emoji 算 1 个', () => {
    expect(codePointLength('午饭🍜')).toBe(3);
    expect('午饭🍜'.length).toBe(4);
  });

  it('UTF-8 字节：中文 3 字节', () => {
    expect(utf8Bytes('汤面')).toBe(6);
  });

  it('两层 JSON 转义会放大引号和反斜杠', () => {
    // 与 Java Turn.messageBytes 对齐
    expect(embeddedMessageBytes('a')).toBe(1);
    expect(embeddedMessageBytes('"')).toBe(4);
    expect(embeddedMessageBytes('\\')).toBe(4);
    expect(embeddedMessageBytes('\n')).toBe(3);
    expect(embeddedMessageBytes('\u0001')).toBe(7);
    expect(embeddedMessageBytes('面')).toBe(3);
  });

  it('2000 个字允许，2001 个超长', () => {
    expect(checkMessageLength('a'.repeat(2000)).tooLong).toBe(false);
    expect(checkMessageLength('a'.repeat(2001)).tooLong).toBe(true);
  });

  it('1500 个中文字不超 2000 code point 但超 4000 字节', () => {
    const r = checkMessageLength('面'.repeat(1500));
    expect(r.codePoints).toBe(1500);
    expect(r.bytes).toBe(4500);
    expect(r.tooLong).toBe(true);
  });

  it('大量引号按嵌入后的字节判超长', () => {
    expect(checkMessageLength('"'.repeat(1200)).tooLong).toBe(true);
  });
});

describe('maskEmail', () => {
  it('只留首字母', () => {
    expect(maskEmail('wen@example.com')).toBe('w***@example.com');
  });
  it('不是邮箱原样返回', () => {
    expect(maskEmail('abc')).toBe('abc');
  });
});

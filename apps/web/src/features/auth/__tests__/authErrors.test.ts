import { passwordOk } from '../authErrors';

describe('密码规则（与 Java Credentials.strong 一致）', () => {
  it.each([
    ['lunch1234', true],
    ['午餐午餐午餐午餐1', true],
    ['Ünïcödé9x', true],
    ['abcdefgh', false],
    ['12345678', false],
    ['a1b2c3', false],
    ['abc\u00001234', false],
  ])('%j → %s', (pw, ok) => {
    expect(passwordOk(pw)).toBe(ok);
  });

  it('按 code point 计长度、按 UTF-8 字节限 72', () => {
    expect(passwordOk('😀😀😀😀😀😀a1')).toBe(true); // 8 个 code point
    expect(passwordOk(`a1${'é'.repeat(35)}`)).toBe(true); // 72 字节
    expect(passwordOk(`a1${'é'.repeat(36)}`)).toBe(false); // 74 字节
  });
});

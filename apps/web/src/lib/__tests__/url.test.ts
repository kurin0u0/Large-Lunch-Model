import { safeExternalUrl } from '../url';

describe('外链白名单', () => {
  it('只放行规定主机与路径的 https 链接', () => {
    expect(safeExternalUrl('https://www.google.com/maps/search/?api=1&query=Menya', 'maps')).toBe(
      'https://www.google.com/maps/search/?api=1&query=Menya',
    );
    expect(safeExternalUrl('https://www.ubereats.com/au/store/menya', 'delivery')).toBe(
      'https://www.ubereats.com/au/store/menya',
    );
    expect(safeExternalUrl('https://example.org/menu.pdf', 'source')).toBe(
      'https://example.org/menu.pdf',
    );
  });

  it.each([
    ['javascript:alert(1)', 'source'],
    ['data:text/html,hi', 'source'],
    ['http://www.google.com/maps/x', 'maps'],
    ['https://evil.example/maps/x', 'maps'],
    ['https://www.google.com/search?q=x', 'maps'],
    ['https://user:pw@www.google.com/maps/x', 'maps'],
    ['https://www.google.com:8443/maps/x', 'maps'],
    ['https://www.ubereats.com/us/store/x', 'delivery'],
    ['not a url', 'source'],
    ['', 'source'],
  ] as const)('拒绝 %s（%s）', (raw, kind) => {
    expect(safeExternalUrl(raw, kind)).toBeNull();
  });

  it('拒绝超长链接', () => {
    expect(safeExternalUrl(`https://example.org/${'a'.repeat(2100)}`, 'source')).toBeNull();
  });
});

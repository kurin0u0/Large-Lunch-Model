import { createSseParser, type SseMessage } from '../sse';

function collect(chunks: string[]) {
  const out: SseMessage[] = [];
  const p = createSseParser((m) => out.push(m));
  chunks.forEach((c) => p.push(c));
  p.end();
  return out;
}

describe('SSE 解析', () => {
  it('跨 chunk 拼接事件', () => {
    expect(collect(['event: del', 'ta\ndata: {"a"', ':1}\n\n'])).toEqual([
      { event: 'delta', data: '{"a":1}' },
    ]);
  });
  it('支持 CRLF、心跳注释、多行 data', () => {
    expect(collect([': ping\r\n\r\nevent: x\r\ndata: 1\r\ndata: 2\r\n\r\n'])).toEqual([
      { event: 'x', data: '1\n2' },
    ]);
  });
  it('没有 event 字段时为 message', () => {
    expect(collect(['data: hi\n\n'])).toEqual([{ event: 'message', data: 'hi' }]);
  });
  it('流在事件中途结束：不完整的事件不分发（WHATWG），交给调用方查原请求', () => {
    expect(collect(['event: done\ndata: {"a":1}'])).toEqual([]);
    expect(collect(['event: done\ndata: {"a":1}\r'])).toEqual([]);
  });
  it('CRLF 在任意字符边界被切开都得到同样的结果（P2-05）', () => {
    const full =
      'event: result\r\ndata: {"request_id":"r","seq":1,"data":{}}\r\n\r\n' +
      ': hb\r\n\r\nevent: done\r\ndata: {"request_id":"r","seq":2,"data":{}}\r\n\r\n';
    const expected = collect([full]);
    expect(expected.map((m) => m.event)).toEqual(['result', 'done']);
    for (let i = 1; i < full.length; i++) {
      expect(collect([full.slice(0, i), full.slice(i)])).toEqual(expected);
    }
    // 逐字符输入
    expect(collect([...full])).toEqual(expected);
  });
  it('只有 event 没有 data 不分发', () => {
    expect(collect(['event: x\n\n'])).toEqual([]);
  });
});

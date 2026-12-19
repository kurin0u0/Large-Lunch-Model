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
  it('没有 event 字段时为 message；流末尾未空行也分发', () => {
    expect(collect(['data: hi'])).toEqual([{ event: 'message', data: 'hi' }]);
  });
  it('只有 event 没有 data 不分发', () => {
    expect(collect(['event: x\n\n'])).toEqual([]);
  });
});

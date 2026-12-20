/**
 * 最小 SSE 解析器：POST 流不能用 EventSource，这里按 WHATWG 规则解析 fetch 的字节流。
 * 只处理 event / data 字段；以 ":" 开头的行是心跳注释，忽略。
 */
export interface SseMessage {
  event: string;
  data: string;
}

export function createSseParser(onMessage: (m: SseMessage) => void) {
  let buffer = '';
  let event = '';
  let data: string[] = [];

  function dispatch() {
    if (data.length > 0) onMessage({ event: event || 'message', data: data.join('\n') });
    event = '';
    data = [];
  }

  function line(l: string) {
    if (l === '') return dispatch();
    if (l.startsWith(':')) return;
    const i = l.indexOf(':');
    const field = i === -1 ? l : l.slice(0, i);
    let value = i === -1 ? '' : l.slice(i + 1);
    if (value.startsWith(' ')) value = value.slice(1);
    if (field === 'event') event = value;
    else if (field === 'data') data.push(value);
  }

  return {
    push(chunk: string) {
      buffer += chunk;
      let idx: number;
      while ((idx = buffer.search(/\r\n|\r|\n/)) !== -1) {
        // chunk 恰好以 CR 结尾：可能是被拆开的 CRLF，等下一块到了再决定（P2-05 / P3-1）
        if (buffer[idx] === '\r' && idx === buffer.length - 1) break;
        const l = buffer.slice(0, idx);
        const sep = buffer[idx] === '\r' && buffer[idx + 1] === '\n' ? 2 : 1;
        buffer = buffer.slice(idx + sep);
        line(l);
      }
    },
    /** 流结束：剩下的 CR 按行尾处理；没有以空行结束的事件按规范丢弃 */
    end() {
      if (buffer.endsWith('\r')) buffer = buffer.slice(0, -1);
      if (buffer) line(buffer);
      buffer = '';
      event = '';
      data = [];
    },
  };
}

/** Java 端每个事件的 data 行：{"request_id","seq","data"} */
export interface StreamEnvelope<T = unknown> {
  request_id: string;
  seq: number;
  data: T;
}

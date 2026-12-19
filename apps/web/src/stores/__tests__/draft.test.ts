import { DRAFT_TTL_MS, clearDraft, loadDraft, saveDraft } from '../draft';

describe('未发送草稿（sessionStorage，30 分钟）', () => {
  beforeEach(() => sessionStorage.clear());

  it('保存与读取', () => {
    saveDraft('想吃汤面', 1000);
    expect(loadDraft(2000)).toBe('想吃汤面');
  });
  it('超过 TTL 丢弃', () => {
    saveDraft('想吃汤面', 0);
    expect(loadDraft(DRAFT_TTL_MS + 1)).toBeNull();
    expect(sessionStorage.getItem('llm-chat-draft')).toBeNull();
  });
  it('空白内容删除草稿', () => {
    saveDraft('x', 0);
    saveDraft('   ', 0);
    expect(loadDraft(0)).toBeNull();
  });
  it('clearDraft', () => {
    saveDraft('x', 0);
    clearDraft();
    expect(loadDraft(0)).toBeNull();
  });
  it('坏数据不抛错', () => {
    sessionStorage.setItem('llm-chat-draft', '{bad');
    expect(loadDraft()).toBeNull();
  });
  it('只用 sessionStorage，不写 localStorage', () => {
    saveDraft('x');
    expect(localStorage.getItem('llm-chat-draft')).toBeNull();
  });
});

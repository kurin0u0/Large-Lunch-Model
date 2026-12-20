import { DRAFT_TTL_MS, clearDraft, discardForeignDraft, loadDraft, saveDraft } from '../draft';
import { useSession } from '../session';

describe('未发送草稿（sessionStorage，30 分钟）', () => {
  beforeEach(() => sessionStorage.clear());

  it('保存与读取', () => {
    saveDraft('想吃汤面', null, 1000);
    expect(loadDraft(null, 2000)).toBe('想吃汤面');
  });
  it('超过 TTL 丢弃', () => {
    saveDraft('想吃汤面', null, 0);
    expect(loadDraft(null, DRAFT_TTL_MS + 1)).toBeNull();
    expect(sessionStorage.getItem('llm-chat-draft')).toBeNull();
  });
  it('空白内容删除草稿', () => {
    saveDraft('x', null, 0);
    saveDraft('   ', null, 0);
    expect(loadDraft(null, 0)).toBeNull();
  });
  it('clearDraft', () => {
    saveDraft('x', null, 0);
    clearDraft();
    expect(loadDraft(null, 0)).toBeNull();
  });
  it('草稿归属账号：别的账号看不到，未登录写的谁都能恢复（P0-01）', () => {
    saveDraft('A 的草稿', 1, 0);
    expect(loadDraft(1, 0)).toBe('A 的草稿');
    expect(loadDraft(2, 0)).toBeNull();
    expect(loadDraft(null, 0)).toBeNull();
    discardForeignDraft(2, 0);
    expect(sessionStorage.getItem('llm-chat-draft')).toBeNull();
    saveDraft('匿名草稿', null, 0);
    expect(loadDraft(2, 0)).toBe('匿名草稿');
    discardForeignDraft(2, 0);
    expect(loadDraft(2, 0)).toBe('匿名草稿');
  });
  it('会话失效后继续输入，草稿仍归上一个账号（不会变成匿名草稿）', () => {
    useSession.getState().setSession('tok', {
      id: 7,
      email: 'a@example.com',
      emailVerified: true,
      roles: [],
    });
    useSession.getState().clear();
    saveDraft('失效后继续写');
    expect(loadDraft(8)).toBeNull();
    expect(loadDraft(7)).toBe('失效后继续写');
    // 主动退出后写的草稿才是匿名的
    useSession.getState().signOut();
    saveDraft('退出后写的');
    expect(loadDraft(8)).toBe('退出后写的');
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

import { useState } from 'react';

function read(id?: string) {
  try { return id ? (sessionStorage.getItem(`labguide.question:${id}`) ?? '').slice(0,2000) : ''; }
  catch { return ''; }
}

export function useQuestionDraft(sessionId?: string) {
  const [draft, setDraft] = useState(() => ({ id:sessionId, value:read(sessionId) }));
  const question = draft.id === sessionId ? draft.value : read(sessionId);
  function setQuestion(value: string) {
    setDraft({ id:sessionId, value });
    try { if (sessionId) sessionStorage.setItem(`labguide.question:${sessionId}`,value); }
    catch { /* 不影响当前页面输入。 */ }
  }
  return [question,setQuestion] as const;
}

import { useEffect, useState } from 'react';
import { api, RequestError } from './api';

export default function AccountPanel({ onTeacherChange }: { onTeacherChange?: (teacher: boolean) => void }) {
  const [user,setUser]=useState<{username:string;role:string;authenticated:boolean}|null>(null);
  const [username,setUsername]=useState(''); const [password,setPassword]=useState('');
  const [error,setError]=useState(''); const [busy,setBusy]=useState(false);
  useEffect(()=>{void api<{username:string;role:string;authenticated:boolean}>('/auth/me').then(value=>{
    setUser(value);onTeacherChange?.(value.role==='teacher');
  }).catch(()=>{setUser(null);onTeacherChange?.(false);});},[onTeacherChange]);
  async function login(register=false) {
    setBusy(true);setError('');
    try {
      if(register) await api('/auth/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username,password})});
      const result=await api<{token:string}>('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username,password})});
      sessionStorage.setItem('labguide.auth-token',result.token);
      localStorage.removeItem('labguide.latest-session');
      sessionStorage.removeItem('labguide.tab-draft.v1');sessionStorage.removeItem('labguide.pending-intent.v1');
      window.location.href='/';
    }catch(error){setError(error instanceof RequestError && error.code==='login_rate_limited'?'尝试次数较多，请15分钟后重试。':
      error instanceof RequestError && error.code==='username_taken'?'名称已被使用，请换一个。':'未能登录，请检查名称和密码（至少8位）。');}
    finally{setBusy(false);}
  }
  return <details className="account-panel"><summary>{user?.username ?? '登录本地账户'}{user?.role==='teacher'?' · 教师':''}</summary>
    <div className="account-menu">
    {user?.authenticated?<><p>当前记录只属于这个账户。</p><button disabled={busy} onClick={async()=>{
      setBusy(true);setError('');
      try { await api('/auth/logout',{method:'POST'}); }
      catch(error){if(!(error instanceof RequestError && error.status===401)){setError('暂时无法确认退出，请稍后重试。');setBusy(false);return;}}
      for(const key of Object.keys(sessionStorage))if(key.startsWith('labguide.'))sessionStorage.removeItem(key);
      localStorage.removeItem('labguide.latest-session');window.location.href='/';
    }}>退出账户</button></>:<><p>单人体验可以直接开始；使用不同账户可分开保存各自的学习记录。</p>
      <label htmlFor="account-name">账户名称</label><input id="account-name" autoComplete="username" value={username} onChange={event=>setUsername(event.target.value)} />
      <label htmlFor="account-password">密码</label><input id="account-password" type="password" autoComplete="current-password" value={password} onChange={event=>setPassword(event.target.value)} />
      <div className="action-group"><button disabled={busy||!username||password.length<8} onClick={()=>void login()}>登录</button>
      <button disabled={busy||!username||password.length<8} onClick={()=>void login(true)}>创建学生账户</button></div></>}
    {error&&<p role="alert">{error}</p>}
    </div>
  </details>;
}

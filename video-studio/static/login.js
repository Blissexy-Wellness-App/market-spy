const form = document.querySelector('#login-form');
fetch('/healthz').then(r => r.json()).then(data => { document.querySelector('#setup-link').hidden = data.configured; }).catch(() => {});
form.addEventListener('submit', async event => {
  event.preventDefault();
  const button = form.querySelector('button');
  const error = document.querySelector('#login-error');
  button.disabled = true; error.textContent = '';
  try {
    const response = await fetch('/api/login', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(form)))});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || '登录失败');
    location.replace('/');
  } catch (e) { error.textContent = e.message; }
  finally { button.disabled = false; }
});

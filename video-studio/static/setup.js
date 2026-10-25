const form = document.querySelector('#setup-form');
form.addEventListener('submit', async event => {
  event.preventDefault();
  const button = form.querySelector('button'), error = document.querySelector('#setup-error');
  error.textContent = ''; button.disabled = true;
  try {
    const data = Object.fromEntries(new FormData(form));
    if (data.password !== data.confirm) throw new Error('两次密码不一致');
    delete data.confirm;
    const response = await fetch('/api/setup', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '创建失败');
    location.replace('/login');
  } catch(e) { error.textContent = e.message; }
  finally { button.disabled = false; }
});

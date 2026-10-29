'use strict';
document.querySelector('#login-form').addEventListener('submit', async event => {
  event.preventDefault();
  const token = document.querySelector('#access-token');
  const error = document.querySelector('#login-error');
  error.textContent = '';
  try {
    const response = await fetch('/api/auth/login', {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify({token: token.value})});
    token.value = '';
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.error || 'Sign-in failed');
    }
    location.replace('/');
  } catch (failure) { token.value = ''; error.textContent = failure.message; }
});

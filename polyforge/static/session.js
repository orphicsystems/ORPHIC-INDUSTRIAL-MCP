'use strict';
(async () => {
  const originalFetch = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const response = await originalFetch(...args);
    if (response.status === 401) location.replace('/login');
    return response;
  };
  try {
    const response = await originalFetch('/api/auth/session');
    if (!response.ok) { if (response.status === 401) location.replace('/login'); return; }
    const session = await response.json();
    if (!session.enabled || !session.user) return;
    const actions = document.querySelector('.top-actions');
    const identity = document.createElement('span');
    identity.textContent = `${session.user.user_id} · ${session.user.role}`;
    identity.className = 'muted';
    const logout = document.createElement('button');
    logout.type = 'button'; logout.className = 'button'; logout.textContent = 'Sign out';
    logout.addEventListener('click', async () => {
      const result = await originalFetch('/api/auth/logout', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: '{}'});
      if (result.ok) location.replace('/login');
    });
    actions.prepend(identity); actions.append(logout);
  } catch (_) { /* The existing workspace connection view reports availability. */ }
})();

// Captures an optional ?token=... invite link once into localStorage and attaches X-DND-Token.
export function getInviteToken() {
  try {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get('token');
    if (fromUrl) {
      localStorage.setItem('dnd_invite_token', fromUrl);
      return fromUrl;
    }
    return localStorage.getItem('dnd_invite_token') || '';
  } catch {
    return '';
  }
}

export function apiHeaders(extra = {}) {
  const token = getInviteToken();
  return {
    'Content-Type': 'application/json',
    ...(token ? { 'X-DND-Token': token } : {}),
    ...extra,
  };
}

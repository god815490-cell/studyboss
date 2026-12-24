// StudyBoss PWA Service Worker — handles Native W3C Web Push (VAPID) & notification clicks
self.addEventListener('install', (event) => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('push', (event) => {
  let payload = {
    title: '⚔️ StudyBoss Nhắc Học',
    body: 'Đến giờ ôn tập rồi! Mở StudyBoss ngay nhé!',
    icon: '/static/img/monsters/voltchu.png',
    badge: '/static/img/monsters/voltchu.png',
    tag: 'studyboss-push',
    url: '/'
  };
  try {
    if (event.data) {
      const parsed = event.data.json();
      if (parsed && typeof parsed === 'object') {
        payload = { ...payload, ...parsed };
      }
    }
  } catch (_) {
    try {
      payload.body = event.data.text();
    } catch (__) {}
  }

  event.waitUntil(
    self.registration.showNotification(payload.title, {
      body: payload.body,
      icon: payload.icon,
      badge: payload.badge,
      tag: payload.tag,
      renotify: true,
      vibrate: [180, 80, 180],
      data: { url: payload.url || '/' }
    })
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clientList) => {
      for (const client of clientList) {
        if ('focus' in client) {
          const curPath = (() => { try { return new URL(client.url).pathname; } catch (_) { return ''; } })();
          if (targetUrl && curPath !== targetUrl && 'navigate' in client) {
            return client.navigate(targetUrl).then(() => client.focus()).catch(() => client.focus());
          }
          return client.focus();
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow(targetUrl);
      }
    })
  );
});

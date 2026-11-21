// Service worker: lets the site be installed on a phone. It does not cache pages,
// because complaints and login must always come from the server.
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (event) { event.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', function () { /* pass every request straight to the network */ });

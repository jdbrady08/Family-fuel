const fs = require('node:fs');
const push = require('web-push');
(async () => {
  const { PUSH_SUBSCRIPTION, VAPID_PUBLIC, VAPID_PRIVATE, TEST } = process.env;
  if (!PUSH_SUBSCRIPTION || !VAPID_PUBLIC || !VAPID_PRIVATE) {
    console.log('Push not configured; skipping.'); return;
  }
  const feed = JSON.parse(fs.readFileSync('weekly-sales.json','utf8'));
  const today = new Intl.DateTimeFormat('en-CA',{timeZone:'America/Chicago',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  if (TEST !== 'true' && (feed.store !== 'Trophy Club Tom Thumb' || feed.published !== today || feed.pickup < today || !Array.isArray(feed.offers) || !feed.offers.some(o=>o.from<=feed.pickup&&feed.pickup<=o.until))) {
    console.log('No newly verified active ad; skipping.'); return;
  }
  const subscription = JSON.parse(PUSH_SUBSCRIPTION);
  const endpoint = new URL(subscription.endpoint);
  if(endpoint.protocol !== 'https:' || !(endpoint.hostname.endsWith('.push.apple.com') || endpoint.hostname === 'fcm.googleapis.com' || endpoint.hostname.endsWith('.mozilla.com'))) throw Error('Unsupported endpoint');
  push.setVapidDetails('https://family-fuel.onrender.com', VAPID_PUBLIC, VAPID_PRIVATE);
  await push.sendNotification(subscription, JSON.stringify({kind:'weekly-sales'}), {TTL:86400});
  console.log('Push accepted by endpoint.');
})().catch(e=>{ console.error('Push failed; status:',e.statusCode||'unknown'); process.exitCode=1; });

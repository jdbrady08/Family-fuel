const fs = require('node:fs');
const push = require('web-push');
const crypto = require('node:crypto');
let stage = 'configuration';
(async () => {
  const { PUSH_SUBSCRIPTION, TEST } = process.env;
  let { VAPID_PUBLIC, VAPID_PRIVATE } = process.env;
  if (!PUSH_SUBSCRIPTION || !VAPID_PUBLIC || !VAPID_PRIVATE) {
    console.log('Push not configured; skipping.'); return;
  }
  const feed = JSON.parse(fs.readFileSync('weekly-sales.json','utf8'));
  const today = new Intl.DateTimeFormat('en-CA',{timeZone:'America/Chicago',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  if (TEST !== 'true' && (feed.store !== 'Trophy Club Tom Thumb' || feed.published !== today || feed.pickup < today || !Array.isArray(feed.offers) || !feed.offers.some(o=>o.from<=feed.pickup&&feed.pickup<=o.until))) {
    console.log('No newly verified active ad; skipping.'); return;
  }
  stage = 'subscription JSON';
  const subscription = JSON.parse(PUSH_SUBSCRIPTION);
  stage = 'subscription endpoint';
  const endpoint = new URL(subscription.endpoint);
  if(endpoint.protocol !== 'https:' || !(endpoint.hostname.endsWith('.push.apple.com') || endpoint.hostname === 'fcm.googleapis.com' || endpoint.hostname.endsWith('.mozilla.com'))) throw Error('Unsupported endpoint');
  stage = 'subscription keys';
  if (!subscription.keys || !/^[A-Za-z0-9_-]+={0,2}$/.test(subscription.keys.p256dh || '') || !/^[A-Za-z0-9_-]+={0,2}$/.test(subscription.keys.auth || '') || Buffer.from(subscription.keys.p256dh,'base64url').length !== 65 || Buffer.from(subscription.keys.auth,'base64url').length !== 16) throw Error('Invalid subscription keys');
  function normalizeKey(value, size) {
    const clean = value.trim();
    if (!/^[A-Za-z0-9_+/-]+={0,2}$/.test(clean)) throw Error('Invalid key encoding');
    const bytes = Buffer.from(clean,'base64url');
    if (bytes.length !== size || (size === 65 && bytes[0] !== 4)) throw Error('Invalid key size');
    return bytes.toString('base64url');
  }
  stage = 'VAPID public key format';
  VAPID_PUBLIC = normalizeKey(VAPID_PUBLIC,65);
  stage = 'VAPID private key format';
  VAPID_PRIVATE = normalizeKey(VAPID_PRIVATE,32);
  stage = 'VAPID key pair';
  const ecdh = crypto.createECDH('prime256v1');
  ecdh.setPrivateKey(Buffer.from(VAPID_PRIVATE,'base64url'));
  if (!ecdh.getPublicKey().equals(Buffer.from(VAPID_PUBLIC,'base64url'))) throw Error('Key mismatch');
  stage = 'VAPID configuration';
  push.setVapidDetails('https://family-fuel.onrender.com', VAPID_PUBLIC, VAPID_PRIVATE);
  stage = 'push delivery';
  await push.sendNotification(subscription, JSON.stringify({kind:'weekly-sales'}), {TTL:86400});
  console.log('Push accepted by endpoint.');
})().catch(e=>{ console.error('Push failed at stage:',stage,'; HTTP status:',Number.isInteger(e.statusCode)?e.statusCode:'none','; network code:', ['ENOTFOUND','ECONNRESET','ETIMEDOUT','ECONNREFUSED','EAI_AGAIN'].includes(e.code)?e.code:'none'); process.exitCode=1; });

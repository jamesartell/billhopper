'use strict';
/* Phone and browser alerts for tracked bills and followed members. Needs an account, because the sender has to know what each person follows. */
{
const H = window.BH, {V, $, app, esc, toast} = H, T = '/rest/v1/push_devices'; let sub = null, pref = {bills: true, votes: 'final'}, busy = false, looked = false;
const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1, installed = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
const can = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window, live = () => !!H.acct?.cfg?.push;
const b64 = a => btoa(String.fromCharCode(...new Uint8Array(a))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''), raw = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
H.alertsLink = () => live() || H.acct?.preview ? ` <a href="#alerts">${sub ? 'Alerts are on' : 'Get phone alerts'}</a>` : '';
const row = s => ({endpoint: s.endpoint, p256dh: b64(s.getKey('p256dh')), auth: b64(s.getKey('auth')), ...pref});
const save = async () => H.acct.call(`${T}?on_conflict=user_id,endpoint`, {method: 'POST', auth: await H.acct.live(), extra: {Prefer: 'resolution=merge-duplicates,return=minimal'}, body: row(sub)});
const drop = async s => H.acct.call(`${T}?endpoint=eq.${encodeURIComponent(s.endpoint)}`, {method: 'DELETE', auth: await H.acct.live(), extra: {Prefer: 'return=minimal'}});
const worker = () => navigator.serviceWorker.register('sw.js').then(() => navigator.serviceWorker.ready);

const steps = l => `<ol class="steps">${l.map(x => `<li>${x}</li>`).join('')}</ol>`, box = (h, b) => `<section class="panel narrow"><h2>${h}</h2><div style="padding-top:10px">${b}</div></section>`;
const choices = () => `<fieldset class="al"><legend>Bills I track</legend><label class="tick"><input type="checkbox" id="al-b"${pref.bills ? ' checked' : ''}> When a bill moves, fails, is vetoed or becomes law</label></fieldset><fieldset class="al"><legend>Members I follow</legend>${[['final','Final votes on bills'],['all','Every vote on bills, including amendments'],['off','No vote alerts']].map(([k, l]) => `<label class="tick"><input type="radio" name="al-v" value="${k}"${pref.votes === k ? ' checked' : ''}> ${l}</label>`).join('')}</fieldset>`;
V.alerts = () => { if (!live() && !H.acct?.preview) return V.none('There is no page at this address.');
  const head = `<div class="lead"><h1>Phone alerts</h1><p class="soft">Get a notification when a bill you track moves or a member you follow votes. News goes out about three times a day, morning, afternoon and evening.</p></div>`;
  if (!live()) return head + '<p class="mine">This is a preview. Alerts start working once the site is hosted and connected.</p>' + box('What to send me', choices() + '<p class="acts"><button class="go" disabled>Turn on alerts</button></p>');
  if (ios && !installed) return head + box('First, add Billhopper to your Home Screen', `<p>iPhones and iPads only allow alerts from sites saved to the Home Screen.</p>${steps(['Tap the <b>Share</b> button in your browser.', 'Tap <b>Add to Home Screen</b>, then <b>Add</b>. If you see "Open as Web App", leave it on.', 'Open Billhopper from its new icon and sign in there.', 'Come back to this page and turn on alerts.'])}<p class="soft sm">Needs iOS 16.4 or later.</p>`);
  if (!can()) return head + box('This browser cannot show alerts', '<p>Try Chrome, Edge, Firefox or Safari, and make sure it is up to date. Private windows do not allow alerts.</p>');
  if (!H.acct.on) return head + box('Sign in first', '<p>Alerts need a free account, so we know which bills and members you follow.</p><p class="acts" style="padding-top:14px"><a class="btn go" href="#account">Create an account or sign in</a></p>');
  if (Notification.permission === 'denied') return head + box('Alerts are blocked on this device', `<p>You or your browser turned them off earlier. ${ios ? 'Open Settings, then Notifications, then Billhopper, and allow them.' : 'Open the site settings from the icon beside the address bar, allow Notifications, then reload this page.'}</p>`);
  return head + (sub ? '<p class="mine">Alerts are on for this device.</p>' : '') + box('What to send me', `${choices()}<p class="err" id="al-err" role="alert"></p><p class="acts">${sub ? '<button data-al="sample">Show me a sample</button><button data-al="off">Turn off alerts</button>' : '<button class="go" data-al="on">Turn on alerts</button>'}</p>`) + '<p class="soft sm" style="margin:16px 0 40px">On a busy day you get one summary instead of many alerts. Alerts are set up separately on each phone or computer.</p>'; };

const fail = m => { const e = $('#al-err'); if (e) e.textContent = m; };
app.addEventListener('change', async e => { const t = e.target; if (t.id !== 'al-b' && t.name !== 'al-v') return; const was = {...pref}; if (t.id === 'al-b') pref.bills = t.checked; else pref.votes = t.value; if (!sub || !live()) return; try { await save(); toast('Saved.'); } catch (x) { pref = was; H.render(true); fail(x.message); } });
app.addEventListener('click', async e => { const k = e.target.closest('[data-al]')?.dataset.al; if (!k || busy) return; busy = true; const b = e.target.closest('button'); b.disabled = true; try {
  if (k === 'on') { if (await Notification.requestPermission() !== 'granted') { busy = false; H.render(true); if (Notification.permission !== 'denied') fail('Alerts were not allowed. Try again and choose Allow.'); return; }
    const reg = await worker(), key = raw(H.acct.cfg.push); let s = await reg.pushManager.getSubscription(); if (s && b64(s.options.applicationServerKey || new ArrayBuffer(0)) !== b64(key)) { await s.unsubscribe(); s = null; }
    sub = s || await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: key}); try { await save(); } catch (x) { await sub.unsubscribe().catch(() => {}); sub = null; throw x; } toast('Alerts are on.'); H.render(true); }
  if (k === 'off') { await H.alertsOff(); toast('Alerts are off.'); H.render(true); }
  if (k === 'sample') { const reg = await worker(); await reg.showNotification('H.R. 1234: Passed the House', {body: 'This is a sample. Real alerts look like this.', icon: 'icon-192.png', badge: 'badge.png', data: {u: '#alerts'}}); }
} catch (x) { fail(x.message || 'That did not work. Try again.'); } busy = false; if (b.isConnected) b.disabled = false; });
/* Used by the button above and when someone signs out, so a shared device stops getting that person's alerts. */
H.alertsOff = async () => { const s = sub; looked = false; if (!s) return; sub = null; try { await drop(s); } finally { await s.unsubscribe().catch(() => {}); } };
/* After sign-in is known: find this device's alert setup, and store it again if the browser renewed it. */
H.alertsReady = async () => { if (looked || !live() || !H.acct.on || !can() || Notification.permission !== 'granted') return; looked = true; try { const reg = await navigator.serviceWorker.getRegistration(); const s = await reg?.pushManager.getSubscription(); if (!s) return; const mine = await H.acct.call(`${T}?select=bills,votes&endpoint=eq.${encodeURIComponent(s.endpoint)}`, {auth: await H.acct.live()}); if (!mine.length) { await s.unsubscribe(); return; } pref = mine[0]; sub = s; if (/^#(alerts|list|following)/.test(location.hash)) H.redraw(); } catch { looked = false; } };
}

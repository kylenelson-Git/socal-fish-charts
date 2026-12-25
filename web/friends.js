/* Friends (spec: Friends, approved by Kyle Dec 12; v0.32.0). An angler adds a fishing buddy once, then talks and shares with that
   one person without making a group. No accounts: a friendship is a pair, a code group the server keeps to two phones
   (server/src/index.js, "max: 2"), with the same protection as any group: everything is scrambled on the phone with a key that
   lives only in the friend link, after the "#".

   How it's kept: an entry in app.js's groups list (crews) marked pr: 1, so posts, chat, live location, notifications and backups
   all work through the groups' own code; this file shows friends (the Friends list above Code groups, a friend's card, the
   accept card) and app.js hands each pair here instead of to the group card (friendsCall in app.js).
   Names: the friend link carries the inviter's name (f), which the accepting phone shows until it has read the pair's member list.
   The maker's phone learns the friend's name, and their member id (fm), from the member list once they've joined. Both phones read
   the list again whenever the server's change count for the pair (rev) moves, which a name change does; nr is the count at the
   last read. A link still waiting has n: '' and no fm.
   Ending: Remove (or Cancel, for a waiting link) leaves the pair, which deletes it on the server for both. The other phone then
   gets "not allowed" and marks it ended (app.js's crewGone hands it here): "No longer friends", its saved chat kept 14 days, with a
   Clear button. The old link can't join them again (the server keeps only a tombstone); only a new link, accepted, makes them friends again.
   Start a group from friends: the new group's invite goes inside each picked friend's chat, as a message whose words are the invite
   and its link (what a phone from before v0.30 shows) with the invite itself alongside (g), which this version shows with a Join
   button, also in the iPhone app (where chat isn't shown) on the friend's card and row.
   Its own piece (Bennett's rule): CFG.friends = false in app.js and none of this runs. Tests: tools/test_friends.py. */
window.sfcFriendsStart = A => {
  'use strict';
  const { $, esc, store, NATIVE, toast, copy, b64u, unb64u, cleanStr, fmtWkd } = A;
  const emo = h => (window.sfcIc ? window.sfcIc.emo(h) : h);   // a message's emoji as the app's icons (app.js)
  const MAX = 100, ENDED_DAYS = 14, DAY = 864e5;
  const NOSIG = 'Adding a friend needs a signal. Try again when you have one.', NOTREADY = 'Friends isn’t ready yet. Try again in a few minutes.';
  const SLOW = 'Couldn’t reach the server. Try again in a moment.';   // the health check got no answer within 8 s (a weak signal)
  const USED = 'This friend link was already used. Ask for a new one.', EXPIRED = 'This friend link expired. Ask for a new one.';
  const PRIV = 'Only your two phones can read it: everything is scrambled on the phone with a key that’s only in the friend link, so our server can’t read it (it sees when things are sent and how big they are). It also sees each phone’s notification address (which could link one phone across its groups), which of you sent each message, the day each phone last checked in, who is sharing their live location and when, and that the two of you are friends. Spots and hot bites go after 30 days, messages after 14, and a friendship with no activity for 6 months is deleted.';
  const sec = $('#friendSec'), list = $('#friendList'), add = $('#friendAdd');
  if (!sec || !list || !add) return null;
  sec.hidden = false;
  const pals = A.pals, palOk = A.palOk, palSure = A.palSure;
  const checking = c => palOk(c) && c.own && !c.kp;   // accepted, and the maker hasn't said yet that it's who they sent the link to
  // The app and the group server are updated separately: a friend is made or accepted only on a server that knows pairs (health v6).
  // A pair that still comes back without max: 2 is taken back (it would be an ordinary group with a reusable link).
  let srvOk = false;
  async function serverReady() {   // at most about 8 s: on a weak signal "Adding…" or "Making it…" doesn't hang
    if (srvOk) return true;
    const ac = new AbortController(), to = setTimeout(() => ac.abort(), 8000);
    try { const j = await A.crewFetch('/v1/health', { signal: ac.signal }); srvOk = !!j && +j.v >= 6; return srvOk; } finally { clearTimeout(to); }
  }
  const noReach = err => (err && err.name === 'AbortError' ? SLOW : NOSIG);
  const find = id => A.crews.find(c => c.i === id && c.pr);
  const waiting = c => c.own && !c.fm;   // my link, nobody's accepted it yet
  const nameOf = c => c.n || 'your friend';
  const site = () => (NATIVE ? window.SFCN.site : location.origin + location.pathname);

  // ---------- the link ----------
  const linkOf = c => `${site()}#friend=${b64u(JSON.stringify({ v: 2, i: c.i, k: c.k, j: c.j, f: A.crewMe() || 'A friend' }))}`;
  function fromLink(h) {   // "#friend=…" -> { i, k, j, f }, or null
    const m = /#friend=([\w-]+)/.exec(h || ''); if (!m) return null;
    try { const d = JSON.parse(unb64u(m[1])); if (A.keysOk(d) && d.j) return { i: d.i, k: d.k, j: d.j, f: cleanStr(d.f, 30).trim() || 'Someone' }; } catch (e) { /* damaged */ }
    return null;
  }
  function share(c) {   // the phone's share menu, as for a group's invite; copied when there's none (or it wouldn't open)
    const url = linkOf(c), text = 'Add me on Saltwater Dashboard! (If the link doesn’t open a friend request, update the app first.)', o = { title: 'Saltwater Dashboard', text, url };
    if (NATIVE) window.SFCN.share(o).catch(() => copy(`${text} ${url}`));
    else if (navigator.share) navigator.share(o).catch(e => { if (!e || e.name !== 'AbortError') copy(`${text} ${url}`); });
    else copy(`${text} ${url}`);
  }

  // ---------- the Friends list (Groups, above Code groups) ----------
  const skipped = () => store.get('friendSkip', {});   // group invites this phone said No thanks to
  const invites = c => A.crewChat(c.i).filter(m => m.g && !A.crewMine(m.id) && !A.crews.some(x => x.i === m.g.i) && !skipped()[m.id]);
  const ended = c => fmtWkd.format(new Date(c.gone + ENDED_DAYS * DAY));
  const lastOf = c => A.crewChat(c.i).reduce((a, m) => (!a || m.ts > a.ts ? m : a), null);
  function rowHtml(c, mark) {
    if (c.gone && waiting(c)) return `<li data-f="${esc(c.i)}" class="frow gone"><div class="frmain"><b><i class="ic ic-hourglass" aria-hidden="true"></i> A friend link of yours</b><small>It expired or was cancelled, so nobody can use it now.</small></div><button type="button" class="btn ghost" data-fclear>Clear</button></li>`;
    if (waiting(c)) return `<li data-f="${esc(c.i)}" class="frow wait"><div class="frmain"><b><i class="ic ic-hourglass" aria-hidden="true"></i> Waiting for your friend</b><small>Link made ${esc(A.crewAgo(c.at))}. One link adds one friend; it stops working after 14 days.</small>
      <span class="frbtns"><button type="button" class="btn" data-fagain>Send the link again</button><button type="button" class="btn ghost" data-fcancel>Cancel</button></span></div></li>`;
    if (c.gone) return `<li data-f="${esc(c.i)}" class="frow gone"><div class="frmain"><span><i class="ic ic-user" aria-hidden="true"></i> <b class="frname">${esc(c.n)}</b> · No longer friends</span><small>Your saved chat stays on this phone until ${esc(ended(c))}.</small>
      <span class="frbtns">${NATIVE ? '' : '<button type="button" class="btn ghost" data-fchat><i class="ic ic-chat" aria-hidden="true"></i> Saved chat</button>'}<button type="button" class="btn ghost" data-fclear>Clear</button></span></div></li>`;
    if (checking(c)) return `<li data-f="${esc(c.i)}" class="frow check"><div class="frmain"><span><i class="ic ic-user" aria-hidden="true"></i> <b class="frname">${esc(c.n)}</b> accepted your link.</span><b>Is this who you sent it to?</b>
      <small>The name is whatever they typed. Until you tap Keep, they don’t get your spots, bites or location; ${NATIVE ? 'chat isn’t in this app, so ask them another way, with a text or a call, before you tap Keep' : 'chat is open so you can ask who it is'}.</small>
      <span class="frbtns"><button type="button" class="btn" data-fkeep>Keep</button><button type="button" class="btn ghost frrm" data-fdrop>Remove</button>${NATIVE ? '' : '<button type="button" class="btn ghost" data-fchat><i class="ic ic-chat" aria-hidden="true"></i> Chat</button>'}</span></div></li>`;
    const ps = A.crewPosts(c.i), nw = ps.filter(p => p.ts > (mark[c.i] || 0) && !A.crewMine(p.id)).length, cn = A.chatNew(c), inv = invites(c);
    const lm = NATIVE ? null : lastOf(c);   // the newest message, how long ago first (so a long one is cut at its end)
    const last = lm ? `<small class="cwlast"><i class="ic ic-chat" aria-hidden="true"></i> ${esc(A.crewAgo(lm.ts))} · ${esc(A.crewWho(c, lm))}: ${emo(esc(lm.g ? `📨 invite to “${lm.g.n}”` : lm.x))}</small>` : '';
    return `<li data-f="${esc(c.i)}" class="frow"><button type="button" class="cwrow" data-fopen aria-label="${esc(c.n)}, your friend"><span><i class="ic ic-user" aria-hidden="true"></i> <b class="frname">${esc(c.n)}</b>${A.twinMark(c) ? `<small>${esc(A.twinMark(c))}</small>` : ''}${nw ? ` <em class="cwnew">${nw} new</em>` : ''}${cn ? ` <em class="cwnew"><i class="ic ic-chat" aria-hidden="true"></i> ${cn}</em>` : ''}</span>
      ${c.ls ? `<small class="frlost"><i class="ic ic-alert" aria-hidden="true"></i> Can’t reach ${esc(c.n)} right now. If that lasts ${A.GONE_DAYS} days, it’s taken as ended.</small>` : ''}<small>${ps.length ? `${ps.length} spot${ps.length === 1 ? '' : 's'} or hot bite${ps.length === 1 ? '' : 's'}, newest ${esc(A.crewAgo(ps[0].ts))}` : `Friends since ${esc(A.crewAgo(c.at))}`}</small>${last}</button>
      ${NATIVE ? '' : `<button type="button" class="btn ghost cwgo" data-fchat aria-label="Chat with ${esc(c.n)}"><i class="ic ic-chat" aria-hidden="true"></i> Chat</button>`}
      ${inv.map(m => `<div class="frinv" data-m="${esc(m.id)}"><span><i class="ic ic-mail" aria-hidden="true"></i> ${esc(c.n)} invited you to <b>“${esc(m.g.n)}”</b></span><button type="button" class="btn" data-fjoin>Join</button></div>`).join('')}</li>`;
  }
  const rank = c => (checking(c) ? 0 : c.gone ? 3 : waiting(c) ? 2 : 1);
  function render(mark = store.get('crewSeen', {})) {
    const ps = pals(), full = ps.length >= MAX;
    add.disabled = full; add.textContent = full ? `${MAX} friends is the most: remove one to add another` : '＋ Add a friend';
    const order = ps.slice().sort((a, b) => rank(a) - rank(b) || ((lastOf(b) || {}).ts || b.at) - ((lastOf(a) || {}).ts || a.at));
    list.innerHTML = order.length ? order.map(c => rowHtml(c, mark || {})).join('') : '<li class="cwnone">No friends yet. Add a fishing buddy to chat and share spots with just them, no group needed.</li>';
  }
  list.onclick = e => {
    const li = e.target.closest('li[data-f]'), c = li && find(li.dataset.f); if (!c) return;
    if (e.target.closest('[data-fchat]')) A.crewChatOpen(c.i);
    else if (e.target.closest('[data-fagain]')) share(c);
    else if (e.target.closest('[data-fkeep]')) { c.kp = 1; A.saveCrews(); A.renderCrews(); toast(`${c.n} is your friend now: they can get your spots, bites and location.`, 4500); }
    else if (e.target.closest('[data-fdrop]')) { removeIt(c); }
    else if (e.target.closest('[data-fcancel]')) { A.crewLeave(c); toast('Cancelled: that friend link doesn’t work any more.', 4000); }
    else if (e.target.closest('[data-fclear]')) { A.crewLeave(c, true); toast('Cleared from this phone.'); }
    else if (e.target.closest('[data-fjoin]')) { const m = A.crewChat(c.i).find(x => x.id === e.target.closest('[data-m]').dataset.m); if (m) join(m); }
    else if (e.target.closest('[data-fopen]')) open(c.i);
  };
  add.onclick = () => addCard();

  // ---------- add a friend ----------
  function addCard() {
    if (pals().length >= MAX) { toast(`${MAX} friends is the most. Remove one to add another.`, 4500); return; }
    A.crewView = null;   // (so a check of the groups doesn't put another card over this one)
    A.crewCard(`${A.cwHead('<i class="ic ic-friends" aria-hidden="true"></i> Add a friend')}<p>Send a fishing buddy your friend link. Once they tap Accept, you can chat${NATIVE ? ' (on the website)' : ''}, send each other spots and hot bites, and share where you are, just the two of you.</p>
      <p class="fine">${PRIV} One link adds one friend.</p>${A.meField('Your name (your friend sees it)')}
      <div class="row"><button type="button" class="btn big" id="frMake">Make my friend link</button></div>`, el => {
      el.querySelector('#frMake').onclick = async e => {
        if (!A.takeMe(el, 'Add your name so your friend knows who it is.')) return;
        if (navigator.onLine === false) { toast(NOSIG, 4500); return; }
        const b = e.target; b.disabled = true; b.textContent = 'Making it…';
        const back = () => { b.disabled = false; b.textContent = 'Make my friend link'; };
        try { if (!(await serverReady())) { back(); toast(NOTREADY, 5000); return; } } catch (err) { back(); toast(noReach(err), 4500); return; }
        try {
          const c = await A.crewCreate('', true);
          const ok = await A.crewSync(c, true).then(() => true, () => false);
          if (ok && c.mx !== 2) { A.crewLeave(c); back(); toast(NOTREADY, 5000); return; }   // the server made an ordinary group: taken back
          // (the check failed, a network blip: the link stays, waiting, and the next check that gets through looks again: synced)
          A.renderCrews(); share(c); open(c.i, false);
        } catch (err) { back(); toast(err.status === 429 ? 'Too many new friend links and groups from here today. Try tomorrow.' : NOSIG, 4500); }
      };
    }, 'friendAdd');
  }

  // ---------- a friend link opened ----------
  function link(h) {
    const d = fromLink(h); if (!d) { toast('That friend link was damaged. Ask for a new one.', 4500); return; }
    const have = A.crews.find(c => c.i === d.i);
    if (have && have.pr && waiting(have) && !have.gone) { toast('That’s your own friend link: it’s yours to send to the friend you want to add.', 6000); return; }
    if (have) { open(have.i); return; }   // a friendship you're already in
    ask(d);
  }
  function ask(d) {
    const dbl = pals().some(c => !c.gone && c.n && A.nameSame(c.n, d.f)); A.crewView = null;
    const safari = !!A.iosTab();   // an iPhone's browser tab (Safari, Chrome…): its storage isn't the Home Screen app's or the App Store app's, and the link works once
    A.crewCard(`${A.cwHead('<i class="ic ic-friends" aria-hidden="true"></i> Friend request')}<p class="frask"><b>${esc(d.f)}</b> wants to be friends on Saltwater Dashboard</p>
      <p>Friends can chat${NATIVE ? ' (on the website)' : ''}, send each other spots and hot bites, and share where they are, just the two of you. ${PRIV}</p>
      ${dbl ? `<p class="frwarn"><i class="ic ic-alert" aria-hidden="true"></i> You already have a friend called ${esc(d.f)}. Is this someone else, or a new phone of theirs? Accept only if you know who sent it.</p>` : ''}
      ${A.meField('Your name (your friend sees it)')}
      ${safari ? `<p class="frwarn"><i class="ic ic-phone" aria-hidden="true"></i> This link works once, and it opened in this browser. If you use Saltwater Dashboard from your Home Screen or the App Store app, accept it there instead: copy the link, open the app, go to Groups and paste it into <b>Join a group</b>.</p>
      <div class="row"><button type="button" class="btn big" id="frCopy">Copy link for the app</button></div>
      <div class="row"><button type="button" class="btn" id="frAccept">${dbl ? 'Accept here in this browser anyway' : 'Accept here in this browser'}</button><button type="button" class="btn ghost" id="frNo">No thanks</button></div>`
      : `<div class="row"><button type="button" class="btn big" id="frAccept">${dbl ? 'Accept anyway' : 'Accept'}</button><button type="button" class="btn ghost" id="frNo">No thanks</button></div>`}`, el => {
      el.querySelector('#frNo').onclick = () => { el.hidden = true; A.crewView = null; };   // nothing was sent anywhere
      if (el.querySelector('#frCopy')) el.querySelector('#frCopy').onclick = () => { copy(`${site()}#friend=${b64u(JSON.stringify({ v: 2, i: d.i, k: d.k, j: d.j, f: d.f }))}`); toast('Copied. Open Saltwater Dashboard from your Home Screen or the App Store app, go to Groups and paste it into Join a group.', 7000); };
      el.querySelector('#frAccept').onclick = async e => {
        if (!A.takeMe(el, 'Add your name so your friend knows who you are.')) return;
        if (navigator.onLine === false) { toast(NOSIG, 4500); return; }
        const b = e.target, was = b.textContent; b.disabled = true; b.textContent = 'Adding…';
        try { if (!(await serverReady())) { b.disabled = false; b.textContent = was; toast(NOTREADY, 5000); return; } } catch (err) { b.disabled = false; b.textContent = was; toast(noReach(err), 4500); return; }
        const c = { i: d.i, k: d.k, j: d.j, n: d.f, at: Date.now(), own: false, pr: 1 };
        try { await A.crewJoin(c); }   // the only thing that tells the server: after Accept
        catch (err) {
          b.disabled = false; b.textContent = was;
          if (err.status === 409 || err.status === 410 || err.status === 401) { el.hidden = true; A.crewView = null; }
          toast(err.status === 409 ? USED : err.status === 410 ? EXPIRED : err.status === 401 ? 'This friend link expired or was cancelled. Ask for a new one.' : NOSIG, 6000);
          return;
        }
        if (!A.crews.some(x => x.i === c.i)) { A.crews.push(c); A.saveCrews(); }
        const seen = store.get('crewSeen', {}); seen[c.i] = Date.now(); store.set('crewSeen', seen);
        try { await A.crewSync(c, true); await names(c); } catch (err) { /* it catches up with the next check */ }
        if (c.mx != null && c.mx !== 2) { A.crewLeave(c); el.hidden = true; A.crewView = null; toast(NOTREADY, 5000); return; }   // an ordinary group on the server: taken back
        A.renderCrews(); toast(`You and ${c.n} are friends now.`, 4500); open(c.i, false);
      };
    }, 'friendAsk');
  }

  // ---------- names: from the pair's member list, when it changed ----------
  async function names(c) {
    const ms = await A.crewMembers(c), o = ms.find(m => !m.me);
    const was = waiting(c);
    if (o) { c.n = o.n; c.fm = o.mid; }
    c.nr = c.rev; A.saveCrews();
    if (was && c.fm) toast(`${c.n} accepted your friend link. Is this who you sent it to? Keep or Remove them in Groups › Friends.`, 6500);
  }
  async function synced() {
    for (const c of pals().filter(x => waiting(x) && !x.gone && x.mx != null && x.mx !== 2)) { A.crewLeave(c); toast(NOTREADY, 5000); }   // a link kept through a failed first check: its first good check had no max (an ordinary group): taken back
    for (const c of pals()) {
      if (c.gone || c.rev == null || c.nr === c.rev) continue;
      try { await names(c); } catch (e) { /* offline, or it ended (the next check says) */ }
    }
  }

  // ---------- a friend's card ----------
  function open(id, refresh = true) {
    const c = find(id); if (!c) return;
    A.crewView = id; const seen = store.get('crewSeen', {}); seen[id] = Date.now(); store.set('crewSeen', seen);
    if (waiting(c) && !c.gone) {
      A.crewCard(`${A.cwHead('<i class="ic ic-hourglass" aria-hidden="true"></i> Waiting for your friend')}<p>Your friend link is ready. When your friend opens it and taps Accept, they show here by name.</p>
        <p class="fine">If the share menu didn’t open, tap Send the link again. One link adds one friend; it stops working after 14 days.</p>
        <div class="row"><button type="button" class="btn big" id="frAgain">Send the link again</button><button type="button" class="btn ghost" id="frCancel">Cancel</button></div>`, el => {
        el.querySelector('#frAgain').onclick = () => share(c);
        el.querySelector('#frCancel').onclick = () => { A.crewLeave(c); el.hidden = true; A.crewView = null; toast('Cancelled: that friend link doesn’t work any more.', 4000); };
      }, 'friend');
      return;
    }
    const ps = A.crewPosts(id), cn = A.chatNew(c), inv = c.gone ? [] : invites(c), nm = esc(nameOf(c));
    A.crewCard(`${A.cwHead(`<i class="ic ic-user" aria-hidden="true"></i> ${esc(c.n || 'Friend')}`)}
      ${c.gone ? `<p class="frended">No longer friends. ${NATIVE ? '' : 'Your saved chat stays on this phone until ' + esc(ended(c)) + '.'}</p>` : ''}
      ${NATIVE ? (c.gone ? '' : '<p class="fine"><i class="ic ic-chat" aria-hidden="true"></i> Chat with friends is on the Saltwater Dashboard website for now; it comes to the iPhone app with Report and Block.</p>')
        : `<div class="row"><button type="button" class="btn big cwchat" id="frChat"><i class="ic ic-chat" aria-hidden="true"></i> ${c.gone ? 'Saved chat' : 'Chat'}${cn ? ` <em class="cwnew">${cn} new</em>` : ''}</button></div>`}
      ${inv.length ? `<h3 class="frh"><i class="ic ic-mail" aria-hidden="true"></i> Group invites</h3><ul class="cwlist">${inv.map(m => `<li data-m="${esc(m.id)}"><span class="cwi"><i class="ic ic-mail" aria-hidden="true"></i></span><div class="cwt"><b>${esc(m.g.n)}</b> <small>${nm} invited you · ${esc(A.crewAgo(m.ts))}</small>
        <p>A code group. You join only if you tap Join.</p><div class="cwb"><button type="button" class="btn" data-fjoin>Join</button><button type="button" class="btn ghost" data-fskip>No thanks</button></div></div></li>`).join('')}</ul>` : ''}
      <h3 class="frh">Spots and hot bites</h3>
      <ul class="cwlist" id="frPosts">${ps.length ? ps.map(p => A.crewPostHtml(c, p)).join('') : `<li class="cwnone">Nothing yet. Tap the water, then <i class="ic ic-groups" aria-hidden="true"></i> Tell friends or groups to send ${nm} a spot or a hot bite.</li>`}</ul>
      ${c.gone || checking(c) ? '' : '<div class="row"><button type="button" class="btn" id="frLive"><i class="ic ic-live" aria-hidden="true"></i> Share my location</button></div>'}
      <p class="fine">${PRIV}</p>
      <div class="row">${c.gone ? '<button type="button" class="btn ghost" id="frClear">Clear from this phone</button>' : '<button type="button" class="btn ghost frrm" id="frRemove">Remove friend</button>'}</div>`, el => {
      const q = s => el.querySelector(s);
      if (q('#frChat')) q('#frChat').onclick = () => A.crewChatOpen(id);
      if (q('#frLive')) q('#frLive').onclick = () => A.liveCard(true, id);
      if (q('#frClear')) q('#frClear').onclick = () => { A.crewLeave(c, true); el.hidden = true; A.crewView = null; toast('Cleared from this phone.'); };
      const rm = q('#frRemove');
      if (rm) rm.onclick = () => {
        if (rm.dataset.armed !== '1') { rm.dataset.armed = '1'; rm.textContent = `Tap again to remove ${nameOf(c)}. This ends your friendship and your chat; they keep what you already sent them, and groups you share aren’t affected.`;
          setTimeout(() => { if (rm.isConnected) { rm.dataset.armed = ''; rm.textContent = 'Remove friend'; } }, 6000); return; }
        el.hidden = true; A.crewView = null; removeIt(c);
      };
      el.querySelectorAll('.cwlist').forEach(ul => { ul.onclick = async e => {
        const im = e.target.closest('li[data-m]');
        if (im) { const m = A.crewChat(id).find(x => x.id === im.dataset.m); if (!m) return;
          if (e.target.closest('[data-fjoin]')) join(m);
          else if (e.target.closest('[data-fskip]')) { const s = skipped(); s[m.id] = 1; store.set('friendSkip', s); open(id, false); A.renderCrews(); }
          return; }
        const li = e.target.closest('li[data-p]'), p = li && A.crewPosts(id).find(x => x.id === li.dataset.p); if (!p) return;
        if (e.target.closest('[data-show]')) A.show(c, p);
        else if (e.target.closest('[data-save]')) A.save(c, p);
        else if (e.target.closest('[data-del]')) { const b = e.target.closest('[data-del]');
          if (b.dataset.armed !== '1') { b.dataset.armed = '1'; b.textContent = 'Tap again to delete'; return; }
          try { await A.crewDelete(c, p.id); open(id, false); A.renderCrews(); A.drawCrew(); toast('Deleted on both phones.'); } catch (err) { toast('Couldn’t delete it right now.'); } }
      }; });
    }, 'friend');
    if (refresh && !c.gone) A.crewSync(c, true).then(() => names(c)).then(() => { if (A.crewView === id && !$('#crewCard').hidden && $('#crewCard').dataset.kind === 'friend') open(id, false); A.renderCrews(); A.drawCrew(); })
      .catch(e => { if (e && e.status === 401) gone(c); });
  }
  async function removeIt(c) {   // ends the friendship (on the server, for both phones); when that can't be sent now (no signal, or it failed) it's sent when there's one
    const later = () => toast('Removed here. It ends on their phone when you next have a signal.', 5500), nm = nameOf(c);
    if (navigator.onLine === false) { A.crewLeave(c); later(); return; }
    const how = await Promise.race([A.crewLeave(c), new Promise(r => setTimeout(() => r('slow'), 8000))]);
    if (how === 'sent') toast(`Removed ${nm}. Your friendship and chat are over; they keep what you already sent them.`, 5500); else later();
  }
  function join(m) { if (A.crewMe() && !A.crewHas(m.g)) A.crewJoinGo(m.g); else A.crewJoinCard(m.g); }

  // ---------- ended by the other phone (or a link that expired): app.js's crewGone hands it here ----------
  function gone(c) {
    if (!c.gone && !A.crewEnded.has(c.i)) {   // a bare "not allowed", or a fault: the same days' grace as a group, and the row says it can't reach them
      if (!c.ls) { c.ls = Date.now(); A.saveCrews(); A.renderCrews(); return true; }
      if (Date.now() - c.ls < A.GONE_DAYS * DAY) return true;
    }
    if (!c.gone) {   // the server says it ended (or it couldn't be reached for days): no longer friends
      c.gone = Date.now(); delete c.ls; A.liveDrop(c); A.saveCrews(); A.renderCrews();
      if (A.crewView === c.i && !$('#crewCard').hidden && $('#crewCard').dataset.kind === 'friend') open(c.i, false);
      toast(waiting(c) ? 'A friend link of yours expired or was cancelled.' : `You and ${c.n} are no longer friends. Your saved chat stays on this phone for ${ENDED_DAYS} days.`, 6500);
      return true;
    }
    if (Date.now() - c.gone >= ENDED_DAYS * DAY) { if (A.crewView === c.i) { $('#crewCard').hidden = true; A.crewView = null; } A.crewLeave(c, true); }
    return true;
  }
  for (const c of pals()) if (c.gone && Date.now() - c.gone >= ENDED_DAYS * DAY) A.crewLeave(c, true);   // ended over 14 days ago

  // ---------- Start a group from friends (the New group card) ----------
  function pickHtml() {
    const ok = pals().filter(palSure); if (!ok.length) return '';
    return `<p class="lf">Add friends</p><div class="chips" id="cwFriends" role="group" aria-label="Add friends">${ok.map(c => `<button type="button" data-f="${esc(c.i)}" aria-pressed="false">${esc(c.n + A.twinMark(c))}</button>`).join('')}</div>
      <p class="fine">Each friend you pick gets the group’s invite in your chat with them, with a Join button.</p>`;
  }
  function pickWire(el) {
    const box = el.querySelector('#cwFriends'); if (!box) return;
    box.onclick = e => { const b = e.target.closest('button[data-f]'); if (!b) return; const on = !b.classList.contains('on'); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); };
  }
  const picked = el => { const box = el.querySelector('#cwFriends'); return box ? [...box.querySelectorAll('button.on')].map(b => find(b.dataset.f)).filter(Boolean) : []; };
  async function pickSend(to, g) {   // the friends picked: each gets the invite in your chat with them. True when it went to someone (then no share menu)
    if (!to.length) return false;
    const inv = { i: g.i, k: g.k, ...(g.j ? { j: g.j } : {}), n: g.n }, x = `Join my code group “${g.n}” on Saltwater Dashboard: ${A.crewLink(g)}`, sent = [], failed = [], left = [];
    for (const c of to) { try { await A.chatSend(c, x, inv); sent.push(c.n); } catch (e) { (e.left ? left : failed).push(c.n); } }
    const and = l => (l.length > 1 ? `${l.slice(0, -1).join(', ')} and ${l[l.length - 1]}` : l[0]);
    toast(`${sent.length ? `Sent the invite to ${and(sent)}: they join when they tap Join.` : ''}${failed.length ? ` Couldn’t reach ${and(failed)}: use 📨 Invite someone below when you have signal.` : ''}${left.length ? ` No longer on this phone: ${and(left)}. Nothing was sent there.` : ''}`.trim(), 6500);
    A.renderCrews();
    return sent.length > 0;
  }

  render();
  const endedNote = c => `No longer friends. This saved chat stays on this phone until ${ended(c)}.`;
  return { render, link, open, gone, synced, pickHtml, pickWire, picked, pickSend, endedNote,
    test: { list: () => pals().map(c => ({ i: c.i, n: c.n, own: !!c.own, fm: c.fm || null, gone: c.gone || null, wait: waiting(c) })), open: id => open(id), posts: id => A.crewPosts(id), fromLink } };
};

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
   Its own piece: CFG.friends = false in app.js and none of this runs. Tests: tools/test_friends.py. */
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
  const site = () => A.siteAddr();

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
    test: { link: linkOf, list: () => pals().map(c => ({ i: c.i, n: c.n, own: !!c.own, fm: c.fm || null, gone: c.gone || null, wait: waiting(c) })), open: id => open(id), posts: id => A.crewPosts(id), fromLink } };
};

/* Spots and catches in a chat (spec: "Share spots and catches in a chat", Kyle, Dec 24, 2026: "Ensure they can't fat finger"). A + beside the
   message box: pick, check who gets what, then 10 seconds to stop it before anything leaves the phone.
   How it travels: an ordinary chat message (scrambled, 14 days, Keep, Delete) whose words say only how many, with the items alongside (a):
     { k: 's', l: [[name, lat, lon, type, bottom tags], …] }            spots; the notes on them are never sent
     { k: 'c', l: [{ s: fish, n: count, z: [size, unit], d: day, b: bait, o: note, p: [lat, lon] }, …] }   catches; o and p only when switched on
   A version without this shows the words. What the check screen lists is drawn from the very thing that's sent, by the code that draws it for
   the ones who get it. One message holds about 40 spots or 20 catches (the server's limit, CT_MAX); more than fit are never cut quietly.
   It lives in this file because friends.js is where the chat's extras are; its own switch is CFG.chatShare in app.js, and a mistake in here
   leaves the chat with its words. Tests: tools/test_chat_share.py. */
window.sfcChatShareStart = B => {
  'use strict';
  const { $, esc, emo, store, toast, okNum, cleanStr, CREW_MID } = B;
  const CT_MAX = 3000, WAIT = 10000, HOLD = 1000, MANY = 10, ALL_FROM = 4, ROWS = 200, LATE = 4000, SEEN = 6;   // HOLD: Send ignores taps this long after the check screen was drawn (a double tap on Next); LATE: a page that stood still this long was away
  const TAIL = ' (Not showing? Update the app.)';   // sw.js takes it off in a notification
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k), one = { s: 'spot', c: 'catch' }, many = { s: 'spots', c: 'catches' };
  const nOf = (k, n) => `${n} ${n === 1 ? one[k] : many[k]}`, words = a => `Shared ${nOf(a.k, a.l.length)}`;
  const plain = (v, n) => { const t = cleanStr(v, n * 2).replace(/(?:(?![\u200d\ufe0e\ufe0f])[\u0000-\u001f\u007f\u2028-\u202e\u2060-\u2069\u2800\p{Default_Ignorable_Code_Point}])+/gu, ' ').replace(/ {2,}/g, ' ').trim().slice(0, n).trim(); return /[^\s\u200d\ufe0e\ufe0f]/.test(t) ? t : ''; };   // one line, nothing that turns the text around or can't be seen; the same again when it's checked twice (what was sent is compared with what came back)
  const dayOk = d => /^20\d\d-\d\d-\d\d$/.test(d) && !Number.isNaN(Date.parse(d)) && new Date(Date.parse(d)).toISOString().slice(0, 10) === d;
  const TZ = 'America/Los_Angeles', dayKey = new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: TZ });
  const fDay = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: TZ }), fDayY = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: TZ });
  const dayTxt = d => (d.slice(0, 4) === dayKey.format(new Date()).slice(0, 4) ? fDay : fDayY).format(new Date(`${d}T20:00:00Z`));
  const where = p => Array.isArray(p) && okNum(p[0], -90, 90) && okNum(p[1], -180, 180) && B.inBox(p[0], p[1]);

  // ---------- what came in a message, checked: only what's known, in its own shape and size; null when there's nothing to show ----------
  function clean(a) {
    if (!a || typeof a !== 'object' || !Array.isArray(a.l)) return null;
    const l = [];
    for (const x of a.l.slice(0, 300)) {
      if (a.k === 's') { if (!Array.isArray(x) || !where([x[1], x[2]])) continue;
        const bot = B.btagList(cleanStr(x[4], 120)).filter(t => own(B.BTAGS, t)); l.push([plain(x[0], 60) || 'Spot', x[1], x[2], typeof x[3] === 'string' && own(B.TYPES, x[3]) ? x[3] : 'pin', ...(bot.length ? [bot.join(',')] : [])]); }
      else if (a.k === 'c') { if (!x || typeof x !== 'object' || !plain(x.s, 40)) continue;
        const z = Array.isArray(x.z) && okNum(x.z[0], 0.01, 9999) && (x.z[1] === 'lb' || x.z[1] === 'in') ? [x.z[0], x.z[1]] : null, d = typeof x.d === 'string' && dayOk(x.d) ? x.d : '';
        l.push({ s: plain(x.s, 40), ...(okNum(x.n, 1, 999) ? { n: Math.round(x.n) } : {}), ...(z ? { z } : {}), ...(d ? { d } : {}), ...(plain(x.b, 60) ? { b: plain(x.b, 60) } : {}), ...(plain(x.o, 300) ? { o: plain(x.o, 300) } : {}), ...(where(x.p) ? { p: [x.p[0], x.p[1]] } : {}) }); }
    }
    return l.length ? { k: a.k, l } : null;
  }
  const r5 = v => +(+v).toFixed(5);
  const spotOut = m => [plain(m.name, 60) || 'Spot', r5(m.lat), r5(m.lon), m.type || 'pin', ...(B.btagList(m.bot).length ? [B.btagList(m.bot).join(',')] : [])];
  const catchOut = (e, o) => ({ s: e.species, n: e.count, ...(e.size ? { z: [e.size.v, e.size.u] } : {}), d: dayKey.format(new Date(e.t)), b: e.bait, ...(o.notes ? { o: String(e.notes || '').replace(/\s+/g, ' ') } : {}), ...(o.place && B.hasPos(e) ? { p: [r5(e.lat), r5(e.lon)] } : {}) });   // the day, never the hour
  const size = a => Math.ceil((new TextEncoder().encode(JSON.stringify({ v: 1, x: words(a) + TAIL, by: B.crewMe() || '\u9b5a'.repeat(30), a })).length + 16) * 4 / 3);   // as chatSend scrambles it (AES-GCM adds 16 bytes; no name yet: room for any)
  function fits(a) { let lo = 0, hi = a.l.length; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (size({ k: a.k, l: a.l.slice(0, m) }) <= CT_MAX) lo = m; else hi = m - 1; } return lo; }   // how many, from the first, one message holds

  // ---------- one item as a row: the same on the check screen, in the chat and among the kept ones ----------
  const noteOf = p => { const t = B.placeNote(p[0], p[1]); return t ? `<small class="shnote">${emo(esc(t.trim()))}</small>` : ''; };
  function rowHtml(a, i, end = '') {
    const x = a.l[i];
    if (a.k === 's') return `<div class="shrow">${emo(B.TYPES[x[3]][0])}<div class="shw"><b>${esc(x[0])}</b><small>${esc(B.gps(x[1], x[2]))}</small>${x[4] ? `<small>Bottom: ${esc(x[4].split(',').map(t => B.BTAGS[t]).join(', '))}</small>` : ''}${noteOf([x[1], x[2]])}</div>${end}</div>`;
    const src = window.sfcFish && window.sfcFish.src ? window.sfcFish.src(x.s) : '';
    return `<div class="shrow">${src ? `<img src="${esc(src)}" alt="">` : '<i class="ic ic-fish" aria-hidden="true"></i>'}<div class="shw"><b>${esc(x.s)}</b>${x.n > 1 ? ` ×${x.n}` : ''}${x.z ? ` · ${x.z[0]} ${x.z[1]}` : ''}<small>${esc([x.d ? dayTxt(x.d) : '', x.b || ''].filter(Boolean).join(' · '))}</small>${x.p ? `<small>${esc(B.gps(x.p[0], x.p[1]))}</small>${noteOf(x.p)}` : ''}${x.o ? `<small>“${esc(x.o)}”</small>` : ''}</div>${end}</div>`;
  }
  const posIn = a => a.l.map((x, i) => [a.k === 's' ? [x[1], x[2]] : x.p, i]).filter(x => x[0]);
  const unchecked = a => (posIn(a).length && !B.mpaReady() ? `<p class="fine shnote">The reserve map hasn’t loaded, so ${posIn(a).length === 1 ? 'this isn’t' : 'these aren’t'} checked against the no-fishing areas.</p>` : '');
  const opened = new Set(), restHtml = a => a.l.slice(SEEN).map((x, i) => rowHtml(a, i + SEEN)).join('');   // opened: the cards whose other rows are showing (they're made only then: a chat can hold hundreds)
  function body(m, mine) {   // a shared card, in the chat's list or among the kept ones
    const a = m.a, n = a.l.length, at = posIn(a), row = i => rowHtml(a, i);
    if (at.length && !B.mpaReady()) B.mpaLoad();
    return `<p>${esc(words(a))}</p><div class="shgot">${a.l.slice(0, SEEN).map((x, i) => row(i)).join('')}${n > SEEN ? (opened.has(m.id) ? restHtml(a) : `<button type="button" class="linkbtn shmore" data-shmore>Show ${n - SEEN} more</button>`) : ''}${unchecked(a)}
      ${a.k === 'c' && at.length < n ? `<p class="fine">${at.length ? 'Where some were caught isn’t shared.' : n === 1 ? 'Where it was caught isn’t shared.' : 'Where they were caught isn’t shared.'}</p>` : ''}
      ${at.length ? `<div class="cwb"><button type="button" class="btn ghost" data-shmap>Show on map</button>${a.k === 's' && !mine ? '<button type="button" class="btn ghost" data-shsave>Save to my spots</button>' : ''}</div>` : ''}</div>`;
  }
  function tap(c, m, by, mine, e) {   // a tap on a shared card's own buttons -> true when it was one. mine: yours (never by the name, which anyone can type)
    if (!m || !m.a) return false; const a = m.a, more = e.target.closest('[data-shmore]');
    if (more) { opened.add(m.id); const box = more.parentElement; more.insertAdjacentHTML('beforebegin', restHtml(a)); more.remove(); box.tabIndex = -1; box.focus({ preventScroll: true }); return true; }
    if (e.target.closest('[data-shmap]')) { B.show(posIn(a).map(([p, i]) => ({ name: a.k === 's' ? a.l[i][0] : `${a.l[i].s}${a.l[i].d ? `, ${dayTxt(a.l[i].d)}` : ''}`, lat: p[0], lon: p[1], type: a.k === 's' ? a.l[i][3] : 'fish', ...(a.k === 's' && a.l[i][4] ? { bot: B.btagList(a.l[i][4]) } : {}) })), by, mine); return true; }
    if (e.target.closest('[data-shsave]')) { B.save(a.l.map(x => ({ name: x[0], lat: x[1], lon: x[2], type: x[3], ...(x[4] ? { bot: B.btagList(x[4]) } : {}) })), by); return true; }
    return false;
  }

  // ---------- picking ----------
  let redraw = null;     // the check screen, drawn again as when the reserve map comes in (tests)
  let P = null;          // what's being picked: { id: the chat, k, all: [{ key, out: o => item, txt }], on: Set of keys, place, notes, q }
  let out = null;        // what's about to go: { id, k, a, keys, mids, P, end, timer, last, posting }
  let failed = null;     // what didn't go, with its picks: { id, why, P }
  const went = new Map(), sent = (id, keys) => { const s = went.get(id) || new Set(); keys.forEach(k => s.add(k)); went.set(id, s); };   // chat -> the keys sent there since the app opened: "Pick the other 12"
  let closing = false;   // the page is going: what's drawn now nobody reads
  // Sent and no answer yet (or none at all), so they may have gone: { id, j: what was sent, keys, had: the same ones that were in the chat before, looks, at }. Kept on this phone
  // (sfc.shareTries, in no backup) from just before one leaves until it's found, answered or 14 days old, so closing the app in between never makes a second one
  const DAYS14 = 14 * 864e5, tryOk = t => { try { return !!t && typeof t.id === 'string' && okNum(t.at, 0, 1e14) && Math.abs(Date.now() - t.at) < DAYS14 && Array.isArray(t.keys) && Array.isArray(t.had) && !!clean(JSON.parse(t.j)) && !!group(t.id); } catch (e) { return false; } };
  const triesNow = () => { const l = store.get('shareTries', null); return Array.isArray(l) ? l.filter(tryOk) : []; };
  const triesSet = l => { l = l.filter(tryOk).slice(-50); return store.set('shareTries', l.length ? l : null); };   // -> false when the phone is full
  const forget = id => { if (store.get('shareTries', null)) triesSet(triesNow().filter(t => t.id !== id)); };   // the group was left
  const group = id => B.crews.find(c => c.i === id), nameOf = c => (c.n && plain(B.crewNm(c), 80)) || (c.pr ? 'your friend' : 'your group');   // (two groups with one name: which, as in the list)
  const canGet = c => !c.gone && (!c.pr || B.palSure(c));
  const can = k => x => !!clean({ k, l: [x.out({})] });   // (one damaged in storage isn't offered, so what's ticked and what's listed always match)
  const spotKey = m => JSON.stringify([m.name, m.lat, m.lon, m.type, B.btagList(m.bot)]);
  const spotsNow = () => B.marks.filter(m => okNum(m.lat, -90, 90) && okNum(m.lon, -180, 180) && B.inBox(m.lat, m.lon)).map(m => ({ key: spotKey(m), txt: m.name || '', out: () => spotOut(m) })).filter(function (x) { return !this.has(x.key) && this.add(x.key); }, new Set()).filter(can('s')).reverse();
  const catchKey = e => JSON.stringify([e.id, e.t, e.species, e.count, e.size, e.bait]);   // which one it is. (Its place and notes count only when they'd be sent: see go. A catch saved by one tap gets its place a little later)
  const catchesNow = async () => (await B.log()).filter(e => !e.obs && Number.isFinite(Date.parse(e.t))).sort((x, y) => y.t.localeCompare(x.t)).map(e => ({ key: catchKey(e), txt: `${e.species} ${e.bait || ''} ${dayTxt(dayKey.format(new Date(e.t)))}`, out: o => catchOut(e, o) })).filter(can('c'));
  const chosen = p => p.all.filter(x => p.on.has(x.key));
  const pack = p => clean({ k: p.k, l: chosen(p).map(x => x.out(p)) });

  function plusHtml(c) { return c.pr && c.gone ? '' : `<button type="button" class="btn ghost shplus" id="chPlus" aria-label="Share spots or catches" aria-expanded="false" aria-controls="chShare"><i class="ic ic-plus" aria-hidden="true"></i></button>`; }
  function wire(el, c) { const b = el.querySelector('#chPlus'); if (b) b.onclick = () => { if (out) { toast('Something is still being sent here. Wait for it, or stop it first.', 4000); return; } menu(el, c, b); }; paint(); }
  function menu(el, c, b) {
    const box = el.querySelector('#chShare'), open = b.getAttribute('aria-expanded') !== 'true'; b.setAttribute('aria-expanded', open); failed = null; box.dataset.show = '';
    if (!open) { box.innerHTML = ''; return; }
    const row = (k, ic, t, s) => `<button type="button" class="shrow" data-sh="${k}"><i class="ic ic-${ic}" aria-hidden="true"></i><span class="shw"><b>${t}</b><small>${s}</small></span></button>`;
    box.innerHTML = canGet(c) ? `<div class="shmenu">${B.hidden() ? `<p class="shbox">${HIDDEN}</p>` : row('s', 'mark', 'Spots', 'Pick from your saved spots') + row('c', 'fish', 'Catches', 'Pick from your Log book')}${row('live', 'live', 'My location, live', 'For 1 hour, 4 hours or the day')}</div>`
      : `<p class="shbox">${c.pr ? `Tap Keep on ${esc(nameOf(c))} in Groups › Friends first. Until then they can’t get your spots, catches or location.` : 'The server doesn’t know this phone in this group right now, so nothing can be shared here.'}</p>`;
    box.onclick = e => { const r = e.target.closest('[data-sh]'); if (!r) return; if (r.dataset.sh === 'live') { B.chatStop(); B.liveCard(true, c.i); } else start(c.i, r.dataset.sh); };
    B.toEnd();
  }
  const HIDDEN = 'Hide my stuff is on, so your spots and catches are hidden here too. Tap Show my stuff in your Log book first.';
  async function start(id, k) {
    if (B.hidden()) { toast(HIDDEN, 5000); return; }
    let all; try { all = k === 's' ? spotsNow() : await catchesNow(); } catch (e) { toast('Couldn’t read your Log book. Try again.', 4000); return; }
    if (!all.length) { toast(k === 's' ? 'No saved spots yet.' : 'No catches in your Log book yet.', 4000); return; }
    if (!B.chatOn() || B.chatView !== id) return;   // left while the Log book was read
    P = { id, k, all, on: new Set(), place: false, notes: false, q: '' }; pick();
  }
  const back = t => `<div class="lf-head chhead"><button type="button" class="linkbtn chback" id="shBack">‹ ${t[0]}</button><strong>${t[1]}</strong><button class="x" type="button" data-cx aria-label="Close">×</button></div>`;
  const alive = (el, p) => P === p && !el.hidden && el.dataset.kind === 'share';
  function pick() {
    const p = P, c = group(p.id); if (!c) return; B.chatStop(); p.on2 = 0;
    const sentTo = went.get(p.id) || new Set();
    B.crewCard(`${back(['Chat', `Pick ${many[p.k]}`])}<p class="shlead">For <b>${esc(nameOf(c))}</b>. Nothing is sent from this screen.</p>
      <p><input class="txt shfind" id="shFind" type="search" autocomplete="off" placeholder="${p.k === 's' ? 'Find a spot by name' : 'Find by fish, date or bait'}" aria-label="${p.k === 's' ? 'Find a spot by name' : 'Find by fish, date or bait'}"></p>
      <div class="row"><button type="button" class="btn ghost" id="shAll"></button><button type="button" class="btn ghost" id="shNone" hidden>Untick all</button></div>
      <div id="shList" class="shlist"></div><div class="chsend shfoot"><span id="shN" role="status"></span><button type="button" class="btn" id="shNext">Next ›</button></div>`, el => {
      const q = s => el.querySelector(s), find = () => { const w = p.q.toLowerCase().split(/\s+/).filter(Boolean); return p.all.filter(x => w.every(t => x.txt.toLowerCase().includes(t))); };
      const rest = l => { const r = l.filter(x => !sentTo.has(x.key)); return r.length && r.length < l.length ? r : l; };
      const count = () => {
        const n = p.on.size, a = n ? pack(p) : null, f = a ? fits(a) : 0, l = find(), r = rest(l), over = !!a && f < a.l.length;
        q('#shN').innerHTML = !n ? 'None picked' : over ? `<b>${n} picked, ${f} fit in one message.</b> <button type="button" class="linkbtn" id="shKeep">Keep the first ${f}</button> and send the rest after.` : `${n} of ${p.all.length} picked`;
        q('#shNext').disabled = !n || over; q('#shNone').hidden = !n;
        q('#shAll').hidden = !l.length; q('#shAll').textContent = r !== l ? `Pick the other ${r.length}` : p.q ? `Pick the ${l.length} found` : `Pick all ${nOf(p.k, l.length)}`;
        const kb = q('#shKeep'); if (kb) kb.onclick = () => { p.on = new Set(chosen(p).slice(0, f).map(x => x.key)); draw(); };
      };
      const draw = () => { const l = find();
        q('#shList').innerHTML = l.slice(0, ROWS).map(x => { const i = p.all.indexOf(x), on = p.on.has(x.key), a = clean({ k: p.k, l: [x.out({})] }); return `<button type="button" class="shpick" role="checkbox" aria-checked="${on}" data-i="${i}"><span class="shbx" aria-hidden="true"></span>${rowHtml(a, 0)}${sentTo.has(x.key) ? '<small class="shsent">Sent here</small>' : ''}</button>`; }).join('')
          + (l.length > ROWS ? `<p class="fine">Showing ${ROWS} of ${l.length}. Type a few letters above to find the others.</p>` : !l.length ? '<p class="fine">Nothing found.</p>' : ''); count(); };
      q('#shBack').onclick = () => { P = null; B.crewChatOpen(p.id); };
      q('#shFind').value = p.q; q('#shFind').oninput = e => { p.q = e.target.value; draw(); };
      q('#shAll').onclick = () => { for (const x of rest(find())) p.on.add(x.key); draw(); };
      q('#shNone').onclick = () => { p.on.clear(); draw(); };
      q('#shList').onclick = e => { const b = e.target.closest('[data-i]'); if (!b) return; const k = p.all[+b.dataset.i].key, on = !p.on.has(k); if (on) p.on.add(k); else p.on.delete(k); b.setAttribute('aria-checked', on); count(); };
      q('#shNext').onclick = () => { if (!q('#shNext').disabled) check(p); };
      draw();
    }, 'share');
  }

  // ---------- check first: who gets it, and exactly what ----------
  function check(p) {
    P = p; const c = group(p.id); if (!c) return; B.chatStop(); p.on2 = 1;   // on2: the check screen is up
    let ms = null, at = performance.now(), drawn = '';   // drawn: exactly what was on it
    const all = p.all.length;
    B.crewCard(`${back(['Pick', 'Check first'])}<div id="shBody"></div>`, el => {
      const q = s => el.querySelector(s), box = q('#shBody');
      const people = () => {
        if (ms === false) return '<small><i class="ic ic-alert" aria-hidden="true"></i> Couldn’t check who’s in it right now, so nothing can be sent.</small><button type="button" class="btn ghost" id="shWho">Try again</button>';
        if (!ms) return '<small>Checking who’s in it…</small>';
        if (c.pr) return '<small>Just the two of you</small>';
        const o = ms.filter(m => !m.me).map(m => plain(B.memName(c, m), 60) || 'Someone'); if (!o.length) return '<small>Nobody else is in it yet</small>';
        return `<small>${o.length} ${o.length === 1 ? 'person' : 'people'}: ${esc(o.slice(0, 12).join(', '))}</small>${o.length > 12 ? `<details><summary>and ${o.length - 12} more</summary><small>${esc(o.slice(12).join(', '))}</small></details>` : ''}`;
      };
      const typed = () => { const n = p.on.size, f = q('#shType'); return !f || f.value.trim() === String(n); };
      const ok = () => { const b = q('#shSend'); if (b) b.disabled = !ms || b.dataset.over === '1' || !typed(); };
      const draw = () => {
        const a = pack(p); if (!a) { pick(); return; }
        const n = a.l.length, f = fits(a), over = f < n, every = n === all && n >= ALL_FROM, type = every || n > MANY, w = nOf(p.k, n), at2 = posIn(a).length, noted = posIn(a).filter(([x]) => B.placeNote(x[0], x[1])).length;
        const x = i => `<button type="button" class="x" data-out="${i}" aria-label="Take out ${esc(p.k === 's' ? a.l[i][0] : `${a.l[i].s}${a.l[i].d ? `, ${dayTxt(a.l[i].d)}` : ''}`)}">×</button>`, rows = a.l.map((_, i) => rowHtml(a, i, x(i))).join('');
        const sw = (k, t, on, off) => `<button type="button" class="shrow shsw" role="switch" aria-checked="${p[k]}" data-sw="${k}"><span class="shw"><b>${t}</b><small>${p[k] ? on : off}</small></span><span class="shtog" aria-hidden="true"></span></button>`;
        if (at2 && !B.mpaReady()) B.mpaLoad().then(() => { if (alive(el, p) && B.mpaReady()) draw(); });
        const was = q('#cwMe') ? q('#cwMe').value : null, num = q('#shType') && drawn === JSON.stringify(a) ? q('#shType').value : '', listed = !!q('details.shlist[open]'), ae = box.contains(document.activeElement) ? document.activeElement : null, foc = !ae ? '' : ae.id ? '#' + ae.id : ae.dataset.sw ? `[data-sw="${ae.dataset.sw}"]` : ae.dataset.out ? `[data-out="${ae.dataset.out}"]` : ''; drawn = JSON.stringify(a);   // drawn again: what was opened stays, and the number typed if exactly the same would go (the reserve map came in)
        box.innerHTML = `<div class="shto">To <b>${esc(nameOf(c))}</b><span id="shPeople">${people()}</span></div>
          ${type ? `<p class="shbox shall"><b>${every ? `This is every ${one[p.k]} you have: all ${n}.` : `This is ${w}.`}</b></p>` : ''}
          ${n > MANY ? `${noted ? `<p class="shbox shnoted">${noted === 1 ? '1 of these is' : `${noted} of these are`} in a protected area or Mexican waters. The list says which.</p>` : ''}<details class="shlist"><summary>See the list of ${n}</summary>${rows}</details>` : `<div class="shlist">${rows}</div>`}
          ${p.k === 'c' ? sw('place', 'Where I caught them', 'On: they get the exact position', 'Off: no position, area, depth or water readings are sent') + sw('notes', 'My notes', 'On: they read them. A note can give a spot away', 'Off: a note can give a spot away') : ''}
          ${unchecked(a)}
          <p>${p.k === 's' ? 'They get the <b>exact position</b> of each one and can save it. Your notes on a spot aren’t sent.' : at2 ? 'They get the <b>exact position</b> of each one that has one.' : 'They see just what’s listed here.'} ${c.pr ? '' : 'Anyone who joins this group in the next 14 days can see it too. '}Once someone has seen it, you can’t take it back.</p>
          ${over ? `<p class="shbox">One message holds ${f} of these. Take ${n - f} out${p.k === 'c' && (p.notes || p.place) ? ', or switch something off' : ''}, and send the rest after.</p>` : ''}
          ${type ? `<label class="shbox shtype"><b>To send, type ${n} here</b><input class="txt" id="shType" inputmode="numeric" autocomplete="off" maxlength="4"></label>` : ''}${B.meField()}
          <button type="button" class="btn big shbig" id="shSend" data-over="${over ? 1 : ''}">Send ${every ? `all ${w}` : w} to ${esc(nameOf(c))}</button><button type="button" class="btn ghost shbig" id="shNo">Don’t send</button>`;
        if (was && q('#cwMe')) q('#cwMe').value = was; if (num && q('#shType')) q('#shType').value = num; if (listed && q('details.shlist')) q('details.shlist').open = true;
        at = performance.now(); ok(); who(); if (foc && q(foc)) q(foc).focus({ preventScroll: true });
      };
      const who = () => { const b = q('#shWho'); if (b) b.onclick = load; };
      const load = async () => { ms = null; q('#shPeople').innerHTML = people(); ok();
        try { ms = await soon(B.members(c)); } catch (e) { ms = false; if (e.status === 401) { B.gone(c); if (alive(el, p)) { P = null; B.crewChatOpen(p.id); } return; } }
        if (!alive(el, p)) return; q('#shPeople').innerHTML = people(); at = performance.now(); ok(); who(); };
      q('#shBack').onclick = () => pick();
      box.oninput = ok;
      box.onclick = e => {
        const o = e.target.closest('[data-out]'), s = e.target.closest('[data-sw]');
        if (o) { p.on.delete(chosen(p)[+o.dataset.out].key); if (!p.on.size) pick(); else { draw(); const l = box.querySelectorAll('[data-out]'), nx = l[Math.min(+o.dataset.out, l.length - 1)]; if (nx) nx.focus({ preventScroll: true }); } }
        else if (s) { p[s.dataset.sw] = !p[s.dataset.sw]; draw(); const n = q(`[data-sw="${s.dataset.sw}"]`); if (n) n.focus(); }
        else if (e.target.closest('#shNo')) { P = null; B.crewChatOpen(p.id); toast('Nothing was sent.'); }
        else if (e.target.closest('#shSend')) {
          if (performance.now() - at < HOLD || !ms || !typed() || q('#shSend').disabled) return;
          if (!B.takeMe(el, 'Add your name so they know who it’s from.')) return;
          const a = pack(p); if (!a || fits(a) < a.l.length) { draw(); return; }
          count(p, a, new Set(ms.map(m => m.mid)));
        }
      };
      redraw = draw; draw(); load();
    }, 'share');
  }
  const soon = (pr, ms = 15000) => { let t; return Promise.race([pr, new Promise((_, no) => { t = setTimeout(() => no(new Error('slow')), ms); })]).finally(() => clearTimeout(t)); };

  // ---------- 10 seconds to stop it, then one last look, then it goes ----------
  function count(p, a, mids) {
    P = null; failed = null; const now = performance.now(), w = nOf(a.k, a.l.length);
    out = { id: p.id, a, p, keys: chosen(p).map(x => x.key), mids, end: now + WAIT, last: now, wall: Date.now(), posting: false };
    store.set('shareOut', { w, at: Date.now() });
    B.savedOff(); B.crewChatOpen(p.id); out.timer = setInterval(tick, 200); B.toEnd(); const st = $('#shStop'); if (st) st.focus({ preventScroll: true });
  }
  const here = o => B.chatOn() && B.chatView === o.id;
  const OVER = '.card, #home, #ports, #hpage, #hlog, #hset, #hgrp, #sheet, #logForm, #fbForm, #anAlarm, #navAsk';
  const covered = () => { const card = $('#crewCard'), b = $('#chShare'); if (card.closest('[inert]')) return true; if (!b) return false;   // a page, a form or another card (a landing's, What's new) over the middle of Stop (Log a catch on a wide screen stands to the right, over its end at most). What makes the card inert covers it too
    const r = b.getBoundingClientRect(), e = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2); return !!e && !card.contains(e) && !!e.closest(OVER) && !e.contains(card); };
  const away = o => (document.visibilityState === 'hidden' ? 'hidden' : !here(o) || covered() ? 'left' : navigator.onLine === false ? 'signal' : null);
  function tick() {
    const o = out; if (!o || o.posting) return; const now = performance.now(), gap = Math.max(now - o.last, Date.now() - o.wall); o.last = now; o.wall = Date.now();   // (a computer that slept: its page clock may have stood still, the date hasn't)
    const why = away(o) || (gap > LATE ? 'hidden' : null); if (why) { stop(why); return; }
    if (o.looking) return;   // (the last look is out: leaving still stops it, also when they're back before it's in)
    if (now >= o.end) { go(o); return; }
    paint();
  }
  const DUP = 'Some of these did go the first time, so nothing was sent now. Check what’s left.';
  const shutOut = w => `Not sent: your ${w}. The server isn’t letting this phone into this chat right now.`;
  function stop(why) {   // nothing had left the phone
    const o = out; if (!o || o.posting) return; clearInterval(o.timer); out = null; const w = nOf(o.a.k, o.a.l.length); store.set('shareOut', why === 'hidden' ? { w, at: Date.now(), off: 1 } : null);   // off: kept until the reason has been on screen, since the app may be closing
    const may = triesNow().some(t => t.id === o.id && !(t.looks >= 3) && t.keys.some(k => o.keys.includes(k)));   // sent once before, with no answer, and three looks at the whole chat haven't settled it
    if (why === 'tap') { toast(may ? 'Stopped. Nothing was sent now, but the first try may have gone. Look in the chat.' : 'Stopped. Nothing was sent.', may ? 6000 : 4000); const b = $('#chPlus'); if (b) b.focus({ preventScroll: true }); }
    else if (why === 'left') toast(`Not sent: you left the chat before your ${w} went.`, 6000);
    else {
      failed = { id: o.id, p: o.p, a: o.a, why: (why === 'hidden' ? `Your ${w} didn’t go: the app was closed or in the background before the 10 seconds were up.` : why === 'new' ? 'Someone new joined since you checked, so nothing was sent. Check who gets it.' : why === 'changed' ? 'Something you picked was changed or deleted meanwhile, so nothing was sent.'
        : why === 'over' ? shutOut(w) : why === 'dup' ? DUP : why === 'full' ? `This phone’s storage for the app is full, so your ${w} didn’t go. Free some space and try again.` : `No signal, so your ${w} didn’t go.`) + (may ? ' The first try may have gone, though. Look in the chat first.' : '') }; if (!here(o)) toast(failed.why, 6000); }
    paint();
  }
  async function go(o) {
    o.looking = true; paint(); const c = group(o.id); if (!c) { stop('over'); return; }
    try {   // did the first try go? who's in it now, and are the picks still as they were? (Stop still works)
      if (triesNow().some(t => t.id === o.id)) { await soon(B.sync(c)); if (out !== o) return; }
      const ms = await soon(B.members(c)), all = o.a.k === 's' ? spotsNow() : await catchesNow(); if (out !== o) return;
      const why = away(o) || (ms.some(m => !o.mids.has(m.mid)) ? 'new' : !canGet(c) ? 'over' : JSON.stringify(pack({ ...o.p, all, on: new Set(o.keys) })) !== JSON.stringify(o.a) ? 'changed' : null); if (why) { stop(why); return; }
    } catch (e) { if (out !== o) return; if (e.status === 401) B.gone(c); if (out !== o) return; stop(e.status === 401 ? 'over' : 'signal'); if (e.status === 401 && here(o)) B.crewChatOpen(o.id); return; }
    const j = JSON.stringify(o.a), had = [...new Set(mineNow(c).filter(m => m.a && JSON.stringify(m.a) === j).map(m => m.id))], top = B.chatGot(c.i) || 0;   // top: the newest message this phone had read, by the server's own clock
    const mineToo = t => t.id === o.id && t.j === j, before = triesNow().filter(mineToo), others = () => triesNow().filter(t => !mineToo(t)), at = Date.now();
    if (!triesSet(others().concat({ id: o.id, j, keys: o.keys, had, top, looks: 0, at })) || !store.set('shareOut', { w: nOf(o.a.k, o.a.l.length), at, post: 1, id: o.id, t: at })) { triesSet(others().concat(before)); stop('full'); return; }   // without them, the app closing now could mean a second one later, or a wrong word about this one
    clearInterval(o.timer); o.posting = true; o.j = j; o.postAt = at; paint();
    try {
      const kept = await B.chatSend(c, words(o.a) + TAIL, null, o.a, del => { const why = away(o); if (why) throw Object.assign(new Error('stopped'), { why }); triesSet(triesNow().map(t => (mineToo(t) ? { ...t, dels: [...new Set(before.flatMap(b => b.dels || []).concat(del))] } : t))); }); out = null; store.set('shareOut', null); sent(o.id, o.keys); triesSet(others().map(t => (t.id === o.id && t.keys.some(k => o.keys.includes(k)) ? { ...t, looks: 3 } : t)));   // (these have gone now, so no more "may have gone" about them)
      toast(`Sent ${nOf(o.a.k, o.a.l.length)} to ${nameOf(c)}.${kept === false ? ' This phone’s storage for the app is full, so the chat here can’t show it.' : ''}`, kept === false ? 8000 : 4000); if (here(o)) { B.seen(o.id); B.chatPaint(c); paint(); B.toEnd(); } B.renderCrews();
    } catch (e) {
      if (e.why || (e.status >= 400 && e.status < 500)) triesSet(others().concat(before));   // this one didn't go; one from before may have
      if (e.why) { o.posting = false; stop(e.why); return; }   // left, hidden or out of signal in the last moment, with nothing sent
      out = null;
      const w = nOf(o.a.k, o.a.l.length), uncertain = !(e.status >= 400 && e.status < 500);
      // A navigation can reject the POST before pagehide. Keep the receipt
      // until the uncertainty notice has actually had a chance to paint.
      if (uncertain) interrupted(o);
      else if (pendingPost(o)) store.set('shareOut', null);
      if (e.status === 401) { B.gone(c); if (here(o)) { failed = { id: o.id, p: o.p, a: o.a, why: shutOut(w) }; B.crewChatOpen(o.id); } else toast(shutOut(w), 6000); return; }
      const why = e.status === 429 ? `The group is busy, so your ${w} didn’t go. Try again in a few minutes.` : e.status >= 400 && e.status < 500 ? `The server didn’t take your ${w}, so nothing was sent.` : `No answer, so your ${w} may or may not have gone. Look in the chat before you send ${o.a.l.length === 1 ? 'it' : 'them'} again.`;
      failed = { id: o.id, p: o.p, why, a: o.a, postAt: o.postAt };
      if (here(o)) paint();
      else { toast(why, 6000); if (uncertain) afterNotice(failed); }
    }
  }
  const turnedUp = new Set();   // what turned up while the app is open: a second word about the same one says nothing about a twin
  function wentAfterAll(id, a) {   // the chat shows that one with no answer did go: it's marked as sent, and never goes a second time from the box, the check screen or the countdown -> what to say, or ''
    const j = JSON.stringify(a), t = triesNow().find(x => x.id === id && x.j === j), same = x => !t && JSON.stringify(x) === j; let any = !!t, other = false; if (!t && turnedUp.has(id + j)) return ''; if (t) { turnedUp.add(id + j); triesSet(triesNow().filter(x => x.id !== id || x.j !== j)); sent(id, t.keys); const so = store.get('shareOut', null); if (!out && so && so.post && so.id === id && so.t === t.at) store.set('shareOut', null); }   // (the app closed on this one: found, so nothing more to say). same: only when it isn't known which entries it carried, since two fish can look alike once their place and notes are off
    const left = l => l.filter(k => !t || !t.keys.includes(k));   // picked again, and not among those that went. other: all of them went, but as they were the first time (without the place, say)
    if (failed && failed.id === id) { const on = [...failed.p.on], l = failed.a && same(failed.a) ? [] : left(on);
      if (l.length < on.length || !on.length) { any = true; if (l.length) { failed.p.on = new Set(l); failed.a = null; failed.why = DUP; } else { if (failed.a && JSON.stringify(failed.a) !== j) other = true; failed = null; } } }
    if (out && !out.posting && out.id === id && (same(out.a) || left(out.keys).length < out.keys.length)) { any = true; const l = same(out.a) ? [] : left(out.keys);
      if (l.length) { out.p.on = new Set(l); stop('dup'); } else { if (JSON.stringify(out.a) !== j) other = true; clearInterval(out.timer); out = null; store.set('shareOut', null); } }
    if (P && P.id === id && $('#crewCard').dataset.kind === 'share' && !$('#crewCard').hidden) { const p = P, eq = p.on.size && JSON.stringify(pack(p)) === j, l = eq && !t ? [] : left([...p.on]);
      if (l.length < p.on.size) { any = true; if (!l.length) { if (!eq) other = true; P = null; } else p.on = new Set(l); setTimeout(() => { if (P === p) { if (p.on2) check(p); else pick(); } else if (!P) B.crewChatOpen(id); }, 0); } }
    if (any) paint(); return !any ? '' : other ? 'The first one did go through, as it was then. Nothing was sent now.' : `Your ${nOf(a.k, a.l.length)} did go through.`;
  }
  const going = t => !!out && out.posting && out.id === t.id && out.j === t.j;   // on its way: its own answer says how it went
  const waiting = id => triesNow().some(t => t.id === id && t.looks < 3 && !going(t));   // one with no answer: the next looks read the whole chat, since a message sent after it would hide it
  const read = new Map(), mineNow = c => B.mine(c).concat(read.get(c.i) || []);   // chat -> this phone's shares as last read: a full phone can't keep what it reads
  function synced(c, full, list) {   // list: what this look read, with what was here. after each look at the chat: is one with no answer in it? (sendTok, app.js, forgets after an hour; a boat can be out of signal for longer)
    read.set(c.i, B.mine(c, list).filter(m => m.a)); let say = ''; if (full && waiting(c.i)) triesSet(triesNow().map(t => (t.id === c.i && !going(t) ? { ...t, looks: (+t.looks || 0) + 1 } : t)));
    for (const t of triesNow().filter(x => x.id === c.i && !going(x))) { const m = mineNow(c).find(x => x.a && !t.had.includes(x.id) && !(x.ts < t.top - 60e3) && JSON.stringify(x.a) === t.j); if (!m) continue;
      if (Array.isArray(t.dels) && t.dels.length === 1) { B.own(m.id, t.dels[0]); if (B.chatOn() && B.chatView === c.i) B.chatPaint(c); }   // its Delete, also after the hour sendTok keeps it (tried twice with two tokens: which one it is isn't known)
      say = wentAfterAll(c.i, JSON.parse(t.j)) || say; } return say;
  }
  function pendingPost(o) {
    const s = store.get('shareOut', null);
    return s && s.post && s.id === o.id && s.t === o.postAt ? s : null;
  }
  function interrupted(o) {
    const s = pendingPost(o);
    if (s && !s.off) store.set('shareOut', { ...s, off: 1 });
  }
  function afterNotice(o) {
    // A different group or a later attempt may now own the receipt.
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (!closing && document.visibilityState === 'visible' && pendingPost(o)) store.set('shareOut', null);
    }));
  }
  function paint() {   // the box above the message field
    const box = $('#chShare'); if (!box || !B.chatOn()) return; const id = B.chatView, c = group(id), was = box.dataset.show || '';
    const show = !c ? '' : out && out.id === id ? (out.posting ? 'post' : out.looking ? 'look' : 'count') : failed && failed.id === id ? 'fail' : '';
    const left = show === 'count' ? Math.max(1, Math.ceil((out.end - performance.now()) / 1000)) : 0, b = $('#chPlus');
    if (b && show) b.setAttribute('aria-expanded', 'false');
    if (show !== was || (show && !box.firstChild) || show === 'fail') {
      box.dataset.show = show; const held = box.contains(document.activeElement), w = show && out ? nOf(out.a.k, out.a.l.length) : '';
      if (show === 'count' || show === 'look') box.innerHTML = `<div class="shbox shgo" role="group" aria-labelledby="shSay"><b id="shSay">Sending ${w} to ${esc(nameOf(c))} ${show === 'count' ? 'in <span id="shLeft"></span>…' : '…'}</b><p id="shYet">Nothing has left your phone yet.</p><div class="shbar" aria-hidden="true"><i></i></div><button type="button" class="btn big shbig" id="shStop" aria-describedby="shSay shYet">Stop, don’t send</button></div>`;
      else if (show === 'post') box.innerHTML = `<div class="shbox shgo" id="shOut" tabindex="-1"><b>Sending ${w} to ${esc(nameOf(c))}…</b></div>`;
      else if (show === 'fail') box.innerHTML = `<div class="shbox" role="alert"><p>${esc(failed.why)}</p><div class="cwb">${canGet(c) ? '<button type="button" class="btn" id="shAgain">Check and send again</button>' : ''}<button type="button" class="btn ghost" id="shForget">Forget it</button></div></div>`;
      else if (was) box.innerHTML = '';
      if (held) { const f = box.querySelector('#shStop, #shAgain, #shForget, #shOut'); if (f) f.focus({ preventScroll: true }); }
      if (show) box.onclick = async e => {
        if (e.target.closest('#shStop')) stop('tap');
        else if (e.target.closest('#shForget')) { failed = null; paint(); }
        else if (e.target.closest('#shAgain') && failed) { if (B.hidden()) { toast(HIDDEN, 5000); return; } const f = failed, p = f.p; let now; try { now = p.k === 's' ? spotsNow() : await catchesNow(); } catch (err) { toast('Couldn’t read your Log book. Try again.', 4000); return; }
          if (failed !== f) return;   // it turned up in the chat while the Log book was read
          p.all = now; const have = new Set(now.map(x => x.key)), n = p.on.size; p.on = new Set([...p.on].filter(k => have.has(k))); failed = null; const less = n - p.on.size; if (less) toast(`${less} of the ${n} you picked ${less === 1 ? 'was' : 'were'} changed or deleted, so ${less === 1 ? 'it’s' : 'they’re'} left out. Pick again to add ${less === 1 ? 'it' : 'them'}.`, 7000); if (p.on.size) check(p); else { P = p; pick(); } }
      };
    }
    if (show === 'fail' && !closing && document.visibilityState === 'visible') {
      const s = store.get('shareOut', null);
      if (s?.post && pendingPost(failed)) afterNotice(failed);
      else if (s && !s.post) store.set('shareOut', null);
    }
    if (show === 'count') { box.querySelector('#shLeft').textContent = left; box.querySelector('.shbar i').style.width = `${Math.max(0, (out.end - performance.now()) / WAIT * 100)}%`; }
  }
  const quit = () => { if (out && !out.posting) stop('hidden'); };
  const cut = () => { if (out?.posting) interrupted(out); };   // closed on the way
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') quit(); else paint(); }); window.addEventListener('pagehide', () => { closing = true; quit(); cut(); }); window.addEventListener('pageshow', () => { closing = false; paint(); });
  const lastTime = () => {   // one cut short by the app closing: said once. Still counting, as far as it says: another window may be, so wait it out
    const s = store.get('shareOut', null); if (!s || typeof s !== 'object' || typeof s.w !== 'string' || out || failed) return; const age = Date.now() - s.at;
    const max = s.post ? 120e3 : 40e3;
    if (!s.off && age >= 0 && age < max) { setTimeout(lastTime, max + 1000 - age); return; }
    store.set('shareOut', null); toast(s.post ? `The app closed while your ${s.w.slice(0, 20)} ${/^1 /.test(s.w) ? 'was' : 'were'} on the way, and may or may not have gone. Look in the chat.` : `Your ${s.w.slice(0, 20)} didn’t go: the app closed before the 10 seconds were up.`, 7000); };
  forget('');   // at the start: the ones over 14 days old, or of a group that's gone
  setTimeout(lastTime, 1500);

  return { clean, words, tail: TAIL, body, tap, plusHtml, wire, paint, wentAfterAll, synced, waiting, forget,
    test: { clean, forget, redraw: () => redraw && redraw(), fits, size, get marks() { return B.marks; }, pack: () => P && pack(P), state: () => (out ? (out.posting ? 'post' : out.looking ? 'look' : 'count') : failed ? 'fail' : ''), CT_MAX } };
};

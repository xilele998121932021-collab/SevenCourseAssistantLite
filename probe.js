options => {
  const {action = 'inspect', key = null, source = null} = options ?? {};
  const symbol = Symbol.for('seven-course-assistant-lite.probe');
  const state = window[symbol] ??= {
    ids: new WeakMap(), media: new WeakMap(), prefix: Math.random().toString(36).slice(2), serial: 0
  };
  function id(element) {
    if (!state.ids.has(element)) state.ids.set(element, `${state.prefix}:${++state.serial}`);
    return state.ids.get(element);
  }
  function visible(element) {
    if (!element.isConnected || !element.getClientRects().length) return false;
    const rect = element.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return false;
    for (let node = element; node; node = node.parentElement || node.getRootNode().host) {
      const style = getComputedStyle(node);
      if (node.hidden || node.inert || node.getAttribute('aria-hidden') === 'true' ||
          style.display === 'none' || style.visibility !== 'visible' || Number(style.opacity) === 0) return false;
    }
    return true;
  }
  const roots = [document];
  for (const root of roots) {
    for (const element of root.querySelectorAll('*')) if (element.shadowRoot) roots.push(element.shadowRoot);
  }
  const all = selector => roots.flatMap(root => Array.from(root.querySelectorAll(selector)));
  const clean = value => (value ?? '').replace(/\s+/g, ' ').trim();
  const label = el => [el.innerText, el.getAttribute('aria-label'), el.title, el.value, el.getAttribute('alt')]
    .map(clean).filter(Boolean);
  const enabled = el => !el.matches(':disabled') && !el.closest('[aria-disabled="true"], [inert], .disabled');
  const controls = all('button, a[href], input[type=button], [role=button], [role=link]');
  const nextLabel = /^(?:(?:播放)?下(?:一(?:个)?|个)(?:视频|影片)|next video)[\s›»→>]*$/i;
  const otherNext = /^(?:下一节|下一章|下一课|下一讲|下一任务|下一个|下一页|next|next lesson|next chapter)[\s›»→>]*$/i;
  const relevant = (list, pattern) => list.filter(el => visible(el) && enabled(el) && label(el).some(text => pattern.test(text)));
  function hit(el) {
    const r = el.getBoundingClientRect();
    const x = (Math.max(0, r.left) + Math.min(innerWidth, r.right)) / 2;
    const y = (Math.max(0, r.top) + Math.min(innerHeight, r.bottom)) / 2;
    if (x < r.left || x > r.right || y < r.top || y > r.bottom) return false;
    const top = el.getRootNode().elementFromPoint(x, y);
    return top === el || el.contains(top);
  }
  const onScreen = el => {
    const r = el.getBoundingClientRect();
    return r.top < innerHeight && r.left < innerWidth && r.bottom > 0 && r.right > 0;
  };
  const next = relevant(controls, nextLabel).filter(el => onScreen(el) && !label(el).some(text => otherNext.test(text)));
  const sectionNumber = /^(\d+(?:[.．]\d+)+)(?:\s+|[、:：-]\s*|(?=[\u3400-\u9fff]))(\S.*)$/;
  function isFollowing(current, next) {
    const parts = current.split(/[.．]/);
    const last = Number(parts.pop());
    return next.replace(/．/g, '.') === [...parts, last + 1].join('.');
  }
  function schoolSection(directory) {
    const group = directory.querySelectorAll('.cells .ncells > h4.currents[id^="cur"]');
    if (group.length !== 1) return null;
    const current = group[0];
    const container = current.closest('.cells');
    const localRows = [...container.querySelectorAll(':scope > .ncells > h4[id^="cur"]')];
    const row = localRows[localRows.indexOf(current) + 1];
    if (!row || !localRows.includes(current)) return null;
    const currentLinks = current.querySelectorAll(':scope > a[title]');
    const links = row.querySelectorAll(':scope > a[title]');
    if (currentLinks.length !== 1 || links.length !== 1) return null;
    const anchor = links[0];
    const currentLabel = clean(currentLinks[0].innerText).match(sectionNumber);
    const title = clean(anchor.innerText);
    const nextLabel = title.match(sectionNumber);
    if (!currentLabel || !nextLabel || !isFollowing(currentLabel[1], nextLabel[1]) ||
        /测验|考试|作业|答题|quiz|exam|homework/i.test(title) || !visible(anchor) || !onScreen(anchor)) return null;
    const handler = /^javascript:\s*getTeacherAjax\(\s*(?:\d+|'\d+'|"\d+")\s*,\s*(?:\d+|'\d+'|"\d+")\s*,\s*(?:\d+|'\d+'|"\d+")\s*\)\s*;?\s*$/i;
    return {title, target: enabled(anchor) && handler.test(anchor.getAttribute('href') || '') ? anchor : null};
  }
  function adjacentSection() {
    const school = location.hostname === 'mooc1.shxj.edu.cn' &&
      location.pathname === '/mooc-ans/mycourse/studentstudy' && document.querySelector('#coursetree');
    if (school) return schoolSection(school);
    const numbered = sectionNumber;
    const rows = [];
    for (const el of all('a, button, [role=link], [role=button], [role=treeitem], li, [onclick], span, div, h3, h4')) {
      const match = clean(el.innerText).match(numbered);
      if (!match || match[2].length > 160 || /\d+[.．]\d+\s+/.test(match[2]) ||
          !visible(el) || !onScreen(el)) continue;
      let row = el;
      for (let depth = 0; depth < 4 && row.parentElement; depth++) {
        const parent = row.parentElement;
        const parentText = clean(parent.innerText);
        if (!parentText.startsWith(match[1]) || /\d+[.．]\d+\s+/.test(parentText.slice(match[1].length))) break;
        row = parent;
        if (row.matches('li, [role=treeitem]')) break;
      }
      if (rows.some(item => item.row === row || (item.number === match[1] &&
          (item.row.contains(row) || row.contains(item.row))))) continue;
      const active = '[aria-current]:not([aria-current="false"]), [aria-selected="true"], .active, .current, .currents, .selected, .cur, .posCatalog_active, .posCatalog_current, .posCatalog_select';
      const activeState = row.matches(active) || !!row.querySelector(active);
      const [red, green, blue, alpha = 1] = (getComputedStyle(row).backgroundColor.match(/[\d.]+/g) || []).map(Number);
      const greenHighlight = alpha > 0 && green > red + 20 && green > blue + 20 && row.getBoundingClientRect().width > 100;
      rows.push({row, number: match[1], title: match[2], activeState, greenHighlight});
    }
    const marked = rows.filter(item => item.activeState);
    const selected = marked.length ? marked : rows.filter(item => item.greenHighlight);
    if (selected.length !== 1) return null;
    const index = rows.indexOf(selected[0]);
    const candidate = rows[index + 1];
    if (!candidate) return null;
    if (!isFollowing(selected[0].number, candidate.number)) return null;
    const title = candidate.title.replace(/\s+\d+$/, '').slice(0, 95);
    const selector = 'a[href], button, [role=link], [role=button], [onclick], a.clicktitle';
    const row = candidate.row;
    const clickable = [row, ...row.querySelectorAll(selector)].filter(el =>
      el.matches(selector) && enabled(el) && visible(el) && onScreen(el) &&
      clean(el.innerText).match(numbered)?.[1] === candidate.number);
    // Nested handlers are one target. Separate controls are ambiguous.
    const targets = clickable.filter(el => !clickable.some(other => other !== el && el.contains(other)));
    const directorySelector = 'nav, aside, [role=navigation], [role=tree], .posCatalog, .posCatalog_list, .chapter-list, .chapter_list';
    const directory = candidate.row.closest(directorySelector);
    const sameDirectory = candidate.row.parentElement === selected[0].row.parentElement ||
      (directory && directory === selected[0].row.closest(directorySelector));
    const target = sameDirectory &&
      rows.filter(item => item.number === candidate.number).length === 1 &&
      !/测验|考试|作业|答题|quiz|exam|homework/i.test(title) &&
      targets.length === 1 ? targets[0] : null;
    return {title: clean(candidate.number + ' ' + title), target};
  }
  const videos = all('video').filter(visible);
  const foreground = document.visibilityState === 'visible' && document.hasFocus();
  const prompt = all('h1, h2, h3, h4, legend, [role=heading], [role=dialog], dialog[open], [aria-modal=true], [id*="quiz" i], [class*="quiz" i], .ans-videoquiz, .ans-video-quiz, .vjs-quiz, .layui-layer-title, .layui-layer-content, .modal.show, .vjs-modal-dialog');
  const quiz = prompt.some(el => visible(el) && /^(?:(?:第\s*\d+\s*题)|(?:(?:视频|随堂|课堂|章节|课后)?(?:小?测验|测试|练习|答题|考试)|章节作业|章节检测|作业题|单选题|多选题|判断题|quiz|exam|test)(?:$|[\s：:（(]))/i.test(clean(el.innerText).slice(0, 120))) ||
    all('.ans-videoquiz, .ans-video-quiz, .vjs-quiz, form input[type=radio], form input[type=checkbox][name*="answer" i]').some(visible);
  const verification = prompt.some(el => visible(el) && /验证码|学习验证|人脸识别|人脸验证|身份验证|继续学习前|确认在学|安全验证|登录超时|登录失效|请重新登录/.test(clean(el.innerText).slice(0, 240))) ||
    all('input[placeholder*="验证码"], input[name*="captcha" i]').some(visible);
  const login = all('input[type=password]').some(visible);
  const playerFor = el => el.closest('.video-js, video-js, [data-player], .video-player');
  function playControls(el) {
    const player = playerFor(el);
    const usable = controls.filter(control => player?.contains(control) &&
      enabled(control) && visible(control) && onScreen(control));
    const big = usable.filter(control => control.matches('.vjs-big-play-button'));
    return big.length ? big : usable.filter(control =>
      control.matches('.vjs-play-control') ||
      label(control).some(text => /^(?:播放|播放视频|开始播放|继续播放|play|play video)$/i.test(text)));
  }
  function facts(el) {
    let observed = state.media.get(el);
    if (!observed) {
      observed = {seeks: 0, rateChanges: 0, ends: 0};
      state.media.set(el, observed);
      el.addEventListener('seeking', event => { if (event.isTrusted) observed.seeks++; });
      el.addEventListener('ratechange', event => { if (event.isTrusted) observed.rateChanges++; });
      el.addEventListener('ended', event => { if (event.isTrusted) observed.ends++; });
    }
    const player = playerFor(el);
    const title = clean(el.getAttribute('aria-label') || el.title || player?.getAttribute('aria-label') ||
      player?.title || document.querySelector('h1')?.innerText || document.title);
    return {key: id(el), source: el.currentSrc, title: title.slice(0, 140),
      time: el.currentTime, duration: Number.isFinite(el.duration) ? el.duration : null,
      paused: el.paused, ended: el.ended, seeking: el.seeking, rate: el.playbackRate,
      canStart: el.paused && !el.ended && onScreen(el) &&
        (playControls(el).length === 1 || (el.controls && !!el.querySelector('source[src]')) ||
         (el.controls && !!el.getAttribute('src'))),
      error: el.error?.code ?? null, ...observed};
  }
  if (action === 'inspect' || action === 'inspect-next') {
    const section = action === 'inspect-next' ? adjacentSection() : null;
    return {foreground, login, quiz, verification, videos: videos.map(facts), next: next.map(id),
      adjacentSection: section && {title: section.title, key: section.target ? id(section.target) : null}};
  }
  if (document.visibilityState !== 'visible' || login || quiz || verification) return null;
  if (action === 'next') return next.length === 1 && id(next[0]) === key && hit(next[0]) ? next[0] : null;
  if (action === 'next-section') {
    const target = adjacentSection()?.target;
    return target && !next.length && id(target) === key && hit(target) ? target : null;
  }
  const video = videos.length === 1 && videos[0];
  if (!video || !onScreen(video) || id(video) !== key || (source && video.currentSrc !== source) || video.playbackRate !== 1 ||
      video.ended || video.seeking || !video.paused) return null;
  const play = playControls(video);
  if (action === 'play-button') return play.length === 1 && hit(play[0]) ? play[0] : null;
  if (action !== 'native-play' || play.length || !video.controls) return null;
  if (!hit(video)) return null;
  // Keep the browser's autoplay policy and all site listeners in effect.
  try { video.play()?.catch(() => {}); return true; } catch (_) { return null; }
}

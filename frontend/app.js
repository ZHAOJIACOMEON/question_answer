// 支持同源页面、静态文件和两个本地开发端口，避免访问入口变化导致接口断开。
const API_BASES = ['8123', '18123'].includes(location.port)
  ? ['', 'http://127.0.0.1:8123', 'http://127.0.0.1:18123']
  : ['http://127.0.0.1:8123', 'http://127.0.0.1:18123'];
let activeApiBase = API_BASES[0];
const deckIconClasses = {
  all: 'icon-tiku',
  difficult: 'icon-yiwen',
  interview: 'icon-icongaopinshixiang'
};
let decks = [];
let cards = [];
let currentDeck = 'all';
let currentIndex = 0;
let showingAnswer = false;
let cardDecksMap = {};
let fixedMode = false;
let fixedChoiceId = null;

const $ = id => document.getElementById(id);
const RANDOM_CARD_KEY = 'memory-cards.lastRandomCardId';
let pendingLoads = 0;
let loadingTimer;
const loadingScene = $('loadingScene');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

function syncLoadingScene() {
  if ($('globalLoading').classList.contains('is-active') && !reducedMotion.matches) {
    loadingScene.play().catch(() => {}); // 自动播放受限时保留同一张书桌底图。
  } else {
    loadingScene.pause();
  }
}

loadingScene.addEventListener('playing', () => loadingScene.classList.add('playing'));
reducedMotion.addEventListener('change', syncLoadingScene);

async function withGlobalLoading(task) {
  const overlay = $('globalLoading');
  if (++pendingLoads === 1) {
    $('app').inert = true;
    $('app').setAttribute('aria-busy', 'true');
    $('fixedMask').inert = true;
    // 快请求直接完成，避免切题库时画面闪一下。
    if (!overlay.classList.contains('is-active')) {
      loadingTimer = setTimeout(() => {
        overlay.classList.add('is-active');
        syncLoadingScene();
      }, 180);
    } else {
      syncLoadingScene();
    }
  }
  try {
    return await task();
  } finally {
    if (--pendingLoads === 0) {
      clearTimeout(loadingTimer);
      overlay.classList.remove('is-active');
      syncLoadingScene();
      $('app').inert = false;
      $('app').setAttribute('aria-busy', 'false');
      $('fixedMask').inert = false;
    }
  }
}

const el = (tag, className) => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  return element;
};

class AnswerComponent extends HTMLElement {
  show({ type, ref, value }) {
    this.replaceChildren();
    if (type === 'component' && /^\d{2,}$/.test(ref || '')) {
      const frame = document.createElement('iframe');
      frame.title = '题目答案';
      frame.loading = 'lazy';
      frame.onload = () => {
        const root = frame.contentDocument?.documentElement;
        if (!root) return;
        root.style.setProperty('--font-sans', 'Inter, -apple-system, BlinkMacSystemFont, sans-serif');
        root.style.setProperty('--font-mono', 'ui-monospace, SFMono-Regular, monospace');
        root.style.setProperty('--color-text-primary', '#29363a');
        root.style.setProperty('--color-text-secondary', '#63716e');
        root.style.setProperty('--color-background-secondary', '#788a79');
        root.style.setProperty('--color-border-tertiary', '#c6c1b5');
        root.style.background = 'transparent';
        root.style.width = '100%';
        root.style.height = '100%';
        root.style.display = 'block';
        if (frame.contentDocument.body) {
          frame.contentDocument.body.style.margin = '0';
          frame.contentDocument.body.style.height = '100%';
          frame.contentDocument.body.style.display = 'grid';
          frame.contentDocument.body.style.placeItems = 'center';
        }
      };
      frame.src = new URL(`/question/${ref}.html?t=${Date.now()}`, location.href).href;
      this.appendChild(frame);
      return;
    }

    const text = String(value || '');
    let imageValue = text;
    try {
      const parsed = JSON.parse(text);
      if (parsed && typeof parsed === 'object' && parsed.image) imageValue = parsed.image;
    } catch {}
    const source = imageSource(imageValue);
    const content = el('div', 'answer-text');
    if (source) {
      const image = document.createElement('img');
      image.src = source;
      image.alt = '答案图片';
      image.onerror = () => { content.textContent = text; };
      content.appendChild(image);
    } else {
      content.textContent = text;
    }
    this.appendChild(content);
  }
}

customElements.define('answer-component', AnswerComponent);

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]
  ));
}

// 在新窗口里打开题目答案，页面顶部展示标题，下方用 iframe 承载原题。
function openAnswerWindow(src, title) {
  let win;
  try { win = window.open('', '_blank'); }
  catch { win = null; }
  if (!win) return toast('浏览器拦截了弹窗，请允许后重试');
  const safeTitle = escapeHtml(title || '题目答案');
  const safeSrc = escapeHtml(src);
  win.document.open();
  win.document.write(
    '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1.0">' +
    `<title>${safeTitle}</title>` +
    '<style>' +
    'html,body{height:100%;margin:0}' +
    'body{display:flex;flex-direction:column;font-family:Inter,-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;background:#efe9df;color:#20282c}' +
    '.popout-head{display:flex;align-items:baseline;gap:12px;padding:16px 24px;border-bottom:1px solid rgba(45,51,48,.14);background:#fffdfa}' +
    '.popout-head h1{font-size:18px;font-weight:640;letter-spacing:-.02em;line-height:1.35;margin:0}' +
    '.popout-head .tag{flex:none;font-size:11px;color:#8f9694;letter-spacing:.14em;text-transform:uppercase}' +
    '.popout-frame{flex:1 1 auto;border:0;width:100%;height:100%;background:transparent}' +
    '</style></head><body>' +
    `<div class="popout-head"><span class="tag">题目</span><h1>${safeTitle}</h1></div>` +
    `<iframe class="popout-frame" src="${safeSrc}" title="${safeTitle}"></iframe>` +
    '</body></html>'
  );
  win.document.close();
}

async function api(path, options) {
  const bases = [activeApiBase, ...API_BASES.filter(base => base !== activeApiBase)];
  let lastError = new Error('本地接口无法连接');
  for (const base of bases) {
    try {
      const response = await fetch(base + path, options);
      if (!response.ok) {
        let message = '请求失败';
        try { message = (await response.json()).detail || message; } catch {}
        throw new Error(message);
      }
      activeApiBase = base;
      return response.json();
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError;
}

function toast(message) {
  const element = $('toast');
  element.textContent = message;
  element.classList.add('show');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => element.classList.remove('show'), 1900);
}

async function loadDecks() {
  decks = await api('/api/decks');
  const tabs = $('tabs');
  tabs.innerHTML = '';
  decks.forEach(deck => {
    const button = el('button', 'tab' + (deck.slug === currentDeck ? ' active' : ''));
    button.type = 'button';
    button.setAttribute('aria-pressed', String(deck.slug === currentDeck));
    const icon = el('span', `iconfont deck-icon ${deckIconClasses[deck.slug] || 'icon-tiku'}`);
    icon.setAttribute('aria-hidden', 'true');
    const name = el('span');
    name.textContent = deck.name;
    const count = el('span', 'badge');
    count.textContent = deck.count;
    button.append(icon, name, count);
    button.onclick = async () => {
      if (deck.slug === currentDeck) return;
      currentDeck = deck.slug;
      currentIndex = 0;
      showingAnswer = false;
      await withGlobalLoading(loadAll).catch(showLoadError);
    };
    tabs.appendChild(button);
  });
}

async function loadCards(preferredCardId = null) {
  fixedMode = false;
  cards = await api('/api/cards?deck=' + encodeURIComponent(currentDeck));
  if (preferredCardId !== null) {
    currentIndex = Math.max(0, cards.findIndex(card => String(card.id) === preferredCardId));
  }
  if (currentIndex >= cards.length) currentIndex = Math.max(0, cards.length - 1);
  const entries = await Promise.all(cards.map(async card => {
    try { return [card.id, await api(`/api/cards/${card.id}/decks`)]; }
    catch { return [card.id, []]; }
  }));
  cardDecksMap = Object.fromEntries(entries);
  render();
}

async function openFixedModal() {
  let fixed;
  try { fixed = (await api('/api/cards?deck=all')).filter(card => card.answer_type === 'component'); }
  catch (error) { return toast(error.message); }
  if (!fixed.length) toast('还没有固定题目，可先点下方「从 question.md 同步」');
  const list = $('fixedList');
  list.innerHTML = '';
  fixed.sort((a, b) => Number(a.answer_ref) - Number(b.answer_ref));
  fixed.forEach(card => {
    const row = el('div', 'fixed-item');
    row.dataset.id = card.id;
    const num = el('span', 'fixed-num');
    num.textContent = card.answer_ref || '';
    const text = el('span', 'fixed-item-text');
    text.textContent = card.question;
    row.append(num, text);
    row.onclick = () => selectFixed(card.id);
    list.appendChild(row);
  });
  if (fixedChoiceId != null && !fixed.some(card => card.id === fixedChoiceId)) fixedChoiceId = null;
  syncFixedSelection();
  $('fixedMask').classList.add('show');
}

function selectFixed(id) {
  fixedChoiceId = id;
  syncFixedSelection();
}

function syncFixedSelection() {
  $('fixedList').querySelectorAll('.fixed-item').forEach(row => {
    row.classList.toggle('selected', Number(row.dataset.id) === fixedChoiceId);
  });
  $('fixedStart').disabled = fixedChoiceId == null;
}

function closeFixedModal() { $('fixedMask').classList.remove('show'); }

async function startFixedStudy() {
  if (fixedChoiceId == null) return toast('请选择一道固定题目');
  let card;
  try {
    const all = await api('/api/cards?deck=all');
    card = all.find(item => item.id === fixedChoiceId);
  } catch (error) { return toast(error.message); }
  if (!card) return toast('该固定题目已不存在');
  cards = [card];
  cardDecksMap = {};
  fixedMode = true;
  currentIndex = 0;
  showingAnswer = false;
  closeFixedModal();
  render();
}

function exitFixedStudy() {
  fixedMode = false;
  fixedChoiceId = null;
  return loadCards();
}

function updateFixedBtn() {
  const btn = $('fixedBtn');
  btn.classList.toggle('active', fixedMode);
  btn.textContent = fixedMode ? '退出固定' : '固定题目';
}

function imageSource(value) {
  const text = String(value || '').trim();
  if (text.startsWith('data:image/')) return text;
  if (/^(https?:\/\/|\/|\.\.\/|\.\/|answers\/|images\/).+\.(png|jpe?g|gif|webp|avif|svg)(\?.*)?$/i.test(text)) {
    return /^https?:\/\//i.test(text) ? text : new URL(text, location.href).href;
  }
  return '';
}

function render() {
  updateFixedBtn();
  const total = cards.length;
  $('randomBtn').hidden = fixedMode || !total;
  $('progressText').textContent = total ? `${currentIndex + 1} / ${total}` : '0 / 0';
  $('progressFill').style.width = total ? `${((currentIndex + 1) / total) * 100}%` : '0%';

  if (!total) {
    $('cardQuestion').textContent = '这里还没有卡片';
    $('answerComponent').show({ type: 'text', value: currentDeck === 'all' ? '这个题库还没有卡片。' : '去「全部题库」选择卡片，再加入这个题库。' });
    $('cardNote').textContent = '';
    $('flowActions').innerHTML = '';
    setAnswerOpen(false);
    return;
  }

  const card = cards[currentIndex];
  $('cardQuestion').textContent = card.question;
  $('answerComponent').show({ type: card.answer_type || 'text', ref: card.answer_ref, value: card.answer });
  $('cardNote').textContent = card.note || '';
  const isComponent = (card.answer_type || 'text') === 'component' && /^\d{2,}$/.test(card.answer_ref || '');
  $('popoutBtn').hidden = !isComponent;
  renderFlow(card);
  setAnswerOpen(showingAnswer);

  const wrap = $('cardWrap');
  wrap.classList.remove('enter');
  void wrap.offsetWidth;
  wrap.classList.add('enter');
}

function renderFlow(card) {
  const actions = $('flowActions');
  actions.innerHTML = '';
  decks.filter(deck => !deck.is_all).forEach(deck => {
    const added = (cardDecksMap[card.id] || []).includes(deck.slug);
    const button = el('button', 'flow-btn' + (added ? ' added' : ''));
    button.type = 'button';
    button.setAttribute('aria-pressed', String(added));
    const label = el('span');
    label.textContent = added ? `已加入${deck.name}` : `转至 · ${deck.name}`;
    button.append(label);
    button.onclick = () => withGlobalLoading(() => toggleFlow(card.id, deck.slug));
    actions.appendChild(button);
  });
}

async function toggleFlow(cardId, slug) {
  try {
    const result = await api(`/api/cards/${cardId}/toggle/${slug}`, { method: 'POST' });
    const deck = decks.find(item => item.slug === slug);
    cardDecksMap[cardId] = await api(`/api/cards/${cardId}/decks`);
    renderFlow(cards[currentIndex]);
    await loadDecks();
    toast(result.added ? `已加入${deck?.name || slug}` : `已移出${deck?.name || slug}`);
  } catch (error) { toast(error.message); }
}

function setAnswerOpen(show) {
  showingAnswer = show;
  $('flashcard').classList.toggle('answer-open', show);
  $('flashcard').setAttribute('aria-expanded', String(show));
  $('flashcard').setAttribute('aria-label', show ? '答案已展开，点击收起' : '点击查看答案');
  $('answerPanel').setAttribute('aria-hidden', String(!show));
}

function next() {
  if (!cards.length) return;
  currentIndex = (currentIndex + 1) % cards.length;
  showingAnswer = false;
  render();
}

$('skipBtn').onclick = next;

$('randomBtn').onclick = () => {
  if (fixedMode || !cards.length) return;
  if (cards.length > 1) {
    const offset = 1 + Math.floor(Math.random() * (cards.length - 1));
    currentIndex = (currentIndex + offset) % cards.length;
  }
  try {
    localStorage.setItem(RANDOM_CARD_KEY, String(cards[currentIndex].id));
  } catch {
    toast('浏览器未能保存本次抽题');
  }
  showingAnswer = false;
  render();
};

$('popoutBtn').onclick = event => {
  event.stopPropagation();
  const card = cards[currentIndex];
  if (!card) return;
  const src = new URL(`/question/${card.answer_ref}.html?t=${Date.now()}`, location.href).href;
  openAnswerWindow(src, card.question);
};

$('fixedBtn').onclick = () => withGlobalLoading(fixedMode ? exitFixedStudy : openFixedModal).catch(showLoadError);
$('fixedClose').onclick = closeFixedModal;
$('fixedMask').onclick = event => { if (event.target === $('fixedMask')) closeFixedModal(); };
$('fixedStart').onclick = () => withGlobalLoading(startFixedStudy);
$('flashcard').onclick = event => {
  if (event.target.closest('.card-note')) return;
  setAnswerOpen(!showingAnswer);
};
$('flashcard').onkeydown = event => {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    setAnswerOpen(!showingAnswer);
  }
};
document.addEventListener('keydown', event => {
  if (pendingLoads || event.defaultPrevented) return;
  if ($('fixedMask').classList.contains('show')) {
    if (event.key === 'Escape') closeFixedModal();
    return;
  }
  if (event.code === 'Space' && !['TEXTAREA', 'INPUT', 'BUTTON'].includes(document.activeElement.tagName)) {
    event.preventDefault();
    setAnswerOpen(!showingAnswer);
  }
  if (event.key === 'ArrowRight') next();
});

async function loadAll(preferredCardId = null) {
  await loadDecks();
  await loadCards(preferredCardId);
}

function showLoadError(error) {
  $('randomBtn').hidden = true;
  $('progressText').textContent = '连接失败';
  $('cardQuestion').textContent = '暂时无法连接题库';
  $('answerComponent').show({ type: 'text', value: error.message });
  toast('加载失败：' + error.message);
}

function loadInitialDeck() {
  let savedId = null;
  try {
    savedId = localStorage.getItem(RANDOM_CARD_KEY);
  } catch { /* 浏览器禁用本地存储时从第一题开始。 */ }
  return loadAll(savedId);
}

withGlobalLoading(loadInitialDeck).catch(showLoadError);

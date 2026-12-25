
(function(){
  var input = document.getElementById('searchInput');
  var cards = Array.prototype.slice.call(document.querySelectorAll('.card[data-search]'));
  var sections = Array.prototype.slice.call(document.querySelectorAll('[data-card-section]'));
  var empty = document.getElementById('emptyMsg');
  var countEl = document.getElementById('searchCount');
  var state = { city: null, cat: null };

  // v11: 공백 토큰 AND 매칭 + 동의어 사전
  var SYNONYMS = {
    '호텔': ['호텔', '숙소'],
    '숙소': ['숙소', '호텔'],
    '티켓': ['티켓', '입장권', '패스'],
    '입장권': ['입장권', '티켓', '패스'],
    '패스': ['패스', '입장권', '티켓'],
    '버스투어': ['버스투어', '투어'],
    '투어': ['투어', '버스투어'],
    '유니버설': ['유니버설', '유니버셜', 'usj'],
    '유니버셜': ['유니버셜', '유니버설', 'usj'],
    'usj': ['usj', '유니버설', '유니버셜'],
    '디즈니': ['디즈니', '도쿄디즈니'],
    '도쿄디즈니': ['도쿄디즈니', '디즈니'],
    '해리포터': ['해리포터', '해리 포터'],
    '주유패스': ['주유패스', '오사카주유패스']
  };
  var tokenize = function(q){
    return q.split(/\s+/).filter(function(t){ return t.length > 0; });
  };
  var tokenMatch = function(hay, tok){
    var variants = SYNONYMS[tok] || [tok];
    return variants.some(function(v){ return hay.indexOf(v) !== -1; });
  };
  var matchesQuery = function(hay, tokens){
    if (!tokens.length) return true;
    return tokens.every(function(tok){ return tokenMatch(hay, tok); });
  };

  var isFiltered = function(){
    return (state.city !== null && state.city !== 'all') || (state.cat !== null && state.cat !== 'all');
  };

  var refresh = function(){
    if (!cards.length) return;
    var q = input ? (input.value || '').trim().toLowerCase() : '';
    var tokens = tokenize(q);
    var shown = 0;
    cards.forEach(function(c){
      var ok = !q || matchesQuery(c.dataset.search, tokens);
      if (ok && state.city !== null && state.city !== 'all' && c.dataset.city !== state.city) ok = false;
      if (ok && state.cat !== null && state.cat !== 'all' && c.dataset.cat !== state.cat) ok = false;
      c.classList.toggle('hidden', !ok);
      if (ok) shown++;
    });
    sections.forEach(function(s){
      var vis = s.querySelectorAll('.card:not(.hidden)').length;
      s.classList.toggle('hidden', vis === 0);
    });
    if (empty) empty.classList.toggle('hidden', shown !== 0);
    if (countEl) countEl.textContent = (q || isFiltered()) ? ('표시 ' + shown + '개') : ('전체 ' + cards.length + '개');
  };

  if (input && cards.length) {
    input.addEventListener('input', refresh);
    refresh();
  }

  // v10: 허브 칩 = 페이지 내 실시간 필터 (카테고리 허브=지역별 카드, 도시 허브=카테고리별 섹션)
  var hubBar = document.querySelector('.hub-chips');
  if (hubBar && cards.length) {
    var hchips = Array.prototype.slice.call(hubBar.querySelectorAll('.hub-chip'));
    var filterable = hchips.filter(function(c){
      return c.hasAttribute('data-filter-city') || c.hasAttribute('data-filter-cat');
    });
    if (filterable.length) {
      var pick = function(chip){
        if (chip.hasAttribute('data-filter-city')) state.city = chip.getAttribute('data-filter-city');
        if (chip.hasAttribute('data-filter-cat')) state.cat = chip.getAttribute('data-filter-cat');
        hchips.forEach(function(x){
          var on = x === chip;
          x.classList.toggle('active', on);
          if (on) x.setAttribute('aria-current', 'page'); else x.removeAttribute('aria-current');
        });
        refresh();
      };
      filterable.forEach(function(chip){
        chip.addEventListener('click', function(ev){
          var href = chip.getAttribute('href');
          if (href && href.charAt(0) === '#') ev.preventDefault();
          pick(chip);
        });
        chip.addEventListener('keydown', function(ev){
          if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(chip); }
        });
      });
    }
  }

  var cpills = Array.prototype.slice.call(document.querySelectorAll('#couponPills .pill'));
  if (cpills.length) {
    var ccards = Array.prototype.slice.call(document.querySelectorAll('.cpn'));
    var csecs = Array.prototype.slice.call(document.querySelectorAll('[data-coupon-section]'));
    var applyBrand = function(brand) {
      ccards.forEach(function(c){
        c.classList.toggle('hidden', brand !== 'all' && c.dataset.brand !== brand);
      });
      csecs.forEach(function(s){
        var all = s.querySelectorAll('.cpn').length;
        var vis = s.querySelectorAll('.cpn:not(.hidden)').length;
        s.classList.toggle('hidden', vis === 0);
        var cnt = s.querySelector('.sec-count');
        if (cnt) cnt.textContent = (brand === 'all') ? (all + '건') : (vis + ' / ' + all + '건');
      });
    };
    cpills.forEach(function(p){
      p.addEventListener('click', function(){
        cpills.forEach(function(x){ x.classList.toggle('active', x === p); });
        applyBrand(p.dataset.brand);
      });
    });
  }

  // v11: 쿠폰 코드 복사(navigator.clipboard + execCommand 폴백) + 완료 토스트 + 새창 이동
  var toastEl = document.getElementById('toast');
  var toastTimer = null;
  var showToast = function(msg){
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function(){ toastEl.classList.remove('show'); }, 2400);
  };
  var fallbackCopy = function(text){
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '0';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      ta.setSelectionRange(0, ta.value.length);
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  };
  var copyButtons = Array.prototype.slice.call(document.querySelectorAll('.cpn .cta[data-code]'));
  copyButtons.forEach(function(btn){
    btn.addEventListener('click', function(ev){
      ev.preventDefault();
      var code = btn.getAttribute('data-code') || '';
      var href = btn.getAttribute('href') || '';
      var after = function(ok){
        showToast(ok ? '쿠폰 코드가 복사됐어요!' : '복사가 안 되면 코드를 길게 눌러 복사해 주세요');
        if (href && href !== '#') {
          setTimeout(function(){ window.open(href, '_blank', 'noopener'); }, ok ? 150 : 0);
        }
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(code).then(function(){ after(true); }, function(){ after(fallbackCopy(code)); });
      } else {
        after(fallbackCopy(code));
      }
    });
  });

  // v15: 쿠폰 만료 D-Day 배지는 방문 시점(한국 시간) 기준으로 다시 계산한다.
  var ddayEls = Array.prototype.slice.call(document.querySelectorAll('.dday[data-exp]'));
  if (ddayEls.length) {
    var kstMs = Date.now() + (9 * 60 + new Date().getTimezoneOffset()) * 60000;
    var kd = new Date(kstMs);
    var todayUtc = Date.UTC(kd.getUTCFullYear(), kd.getUTCMonth(), kd.getUTCDate());
    ddayEls.forEach(function(el){
      var parts = (el.getAttribute('data-exp') || '').split('-');
      if (parts.length !== 3) return;
      var d = Date.UTC(+parts[0], +parts[1] - 1, +parts[2]);
      var days = Math.round((d - todayUtc) / 86400000);
      el.textContent = days > 0 ? ('D-' + days) : (days === 0 ? '오늘 마감' : '기간 확인');
    });
  }
})();

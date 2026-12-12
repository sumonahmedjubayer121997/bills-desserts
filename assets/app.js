/* ==========================================================================
   Bill's Desserts — Kitchen Reference Application
   Single source of truth: deliverables/bills_desserts_database.json
   Assessment data: deliverables/bills_desserts_assessment_questions.json
                    deliverables/bills_desserts_assessment_answer_key.json
   Plain vanilla JS, small render functions, strict data integrity.
   ========================================================================== */

(function () {
  'use strict';

  const DATA_URL = 'deliverables/bills_desserts_database.json';
  const QUIZ_QUESTIONS_URL = 'deliverables/bills_desserts_assessment_questions.json';
  const QUIZ_ANSWERS_URL = 'deliverables/bills_desserts_assessment_answer_key.json';

  const NOT_SPECIFIED = 'Not specified in source';
  const NONE_LISTED = 'None listed';
  const THEME_STORAGE_KEY = 'bills_desserts_theme';

  const Icons = window.LucideIcons;

  const state = {
    db: null,
    dessertsById: new Map(),
    componentsById: new Map(),
    headChefByRecord: new Map(),
    variantsByParent: new Map(),
    dessertIndex: new Map(),

    // Library filters (preserved across navigation; archived hidden by default)
    filters: {
      query: '',
      menu: 'ALL',
      freeFrom: new Set(),
      dietary: new Set(),
      includeArchived: false
    },
    mobileFilterSheetOpen: false,
    kbdSelectedIndex: -1,

    // Batches index filters
    batchFilters: {
      query: '',
      kind: 'ALL'
    },

    // Selected ticket option per dessert ID ('ALL' or integer index into menu_items)
    selectedOptionByDessert: new Map(),

    // Session-only Final Check state & batch scale column state
    checkedItems: new Set(),
    scaleColumnByComp: new Map(),

    // Active kitchen step timers
    timers: [],
    nextTimerId: 1,
    timerIntervalId: null,

    // Wake Lock & Theme
    theme: 'paper',
    wakeLockSentinel: null,
    wakeLockWanted: false,

    // Training / Assessment state (lazy-loaded)
    trainingTab: 'quiz', // 'quiz' | 'glossary'
    quizPaper: null,
    quizKeyByN: null,
    quizResponses: new Map(), // n -> { mc: 'A', tf: {1: true}, text: '...', selfScore: 2, revealed: bool }
    quizMarkAllRevealed: false,

    // Batch drawer stack
    drawerStack: [],
    drawerTriggerEl: null,

    // Photo viewer
    photoGroups: new Map(),
    viewerPhotos: [],
    viewerIndex: 0,
    viewerZoomed: false,
    viewerTriggerEl: null
  };

  // DOM Elements
  const $main = document.getElementById('app-main');
  const $footerSource = document.getElementById('footer-source-line');
  const $footerStatus = document.getElementById('footer-offline-status');
  const $themeToggle = document.getElementById('theme-toggle');
  const $themeLabel = document.getElementById('theme-label');
  const $metaThemeColor = document.getElementById('meta-theme-color');
  const $wakeToggle = document.getElementById('wake-toggle');
  const $wakeLabel = document.getElementById('wake-label');
  const $timerDock = document.getElementById('timer-dock');

  const $drawer = document.getElementById('batch-drawer');
  const $scrim = document.getElementById('drawer-scrim');
  const $drawerContent = document.getElementById('drawer-content');
  const $drawerHeading = document.getElementById('drawer-heading');
  const $drawerBack = document.getElementById('drawer-back');
  const $drawerPageLink = document.getElementById('drawer-page-link');
  const $drawerClose = document.getElementById('drawer-close');

  const $viewer = document.getElementById('photo-viewer');
  const $viewerImg = document.getElementById('viewer-img');
  const $viewerTitle = document.getElementById('viewer-title');
  const $viewerCount = document.getElementById('viewer-count');
  const $viewerStage = document.getElementById('viewer-stage');
  const $viewerPrev = document.getElementById('viewer-prev');
  const $viewerNext = document.getElementById('viewer-next');
  const $viewerZoom = document.getElementById('viewer-zoom');
  const $viewerZoomText = document.getElementById('viewer-zoom-text');
  const $viewerClose = document.getElementById('viewer-close');

  // ==========================================================================
  // Safe Escaping & Data Normalisation Helpers
  // ==========================================================================

  function esc(val) {
    return String(val == null ? '' : val)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function asList(val) {
    if (Array.isArray(val)) return val;
    if (val != null && val !== '') return [val];
    return [];
  }

  function renderMissing() {
    return '<span class="not-specified">' + NOT_SPECIFIED + '</span>';
  }

  function encodeLocalPath(localFile) {
    return String(localFile || '')
      .split('/')
      .map(encodeURIComponent)
      .join('/');
  }

  function isArchivedRecord(d) {
    return d.record_type === 'legacy_pdf' || d.record_type === 'name_only';
  }

  function formatRecordType(rt) {
    const labels = {
      core_dessert: 'Core dessert',
      additional_dessert: 'Additional dessert',
      section_variant: 'Section variant',
      delivery_variant: 'Deliveroo variant',
      legacy_pdf: 'Older PDF menu',
      name_only: 'Name only, no spec'
    };
    return labels[rt] || rt;
  }

  function shortDietaryLabel(s) {
    if (s === 'Suitable for Coeliacs') return 'Suitable for coeliacs';
    return s;
  }

  function renderDietaryMarks(list, suffix) {
    const items = asList(list);
    if (!items.length) return '';
    return (
      '<div class="diet-marks">' +
      items
        .map(function (label) {
          return (
            '<span class="diet-mark">' +
            Icons.svg(Icons.dietaryIcon(label)) +
            '<span>' +
            esc(shortDietaryLabel(label) + (suffix || '')) +
            '</span>' +
            '</span>'
          );
        })
        .join('') +
      '</div>'
    );
  }

  /** Auto-link DESSERT-nnn, COMP-nnn, and HC-nn mentions inside escaped text. */
  function linkifyRecordIds(rawText) {
    const safe = esc(rawText);
    return safe
      .replace(/\b(DESSERT-\d{3})\b/g, '<a href="#/dessert/$1">$1</a>')
      .replace(/\b(COMP-\d{3})\b/g, '<a href="#/batch/$1">$1</a>')
      .replace(/\b(HC-\d{2})\b/g, '<a href="#/questions">$1</a>');
  }

  /** Format simple markdown emphasis (*...*, **...**) in assessment answer key text safely. */
  function formatAssessmentText(rawText) {
    return linkifyRecordIds(rawText)
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/\*([^*]+)\*/g, '<em>$1</em>');
  }

  // ==========================================================================
  // Theme (Paper / Dim Pass), Wake Lock & Offline PWA Registration
  // ==========================================================================

  function applyTheme(theme) {
    const next = theme === 'dim' ? 'dim' : 'paper';
    state.theme = next;
    if (next === 'dim') {
      document.documentElement.setAttribute('data-theme', 'dim');
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
    if ($metaThemeColor) {
      $metaThemeColor.setAttribute('content', next === 'dim' ? '#171614' : '#F6F2EA');
    }
    if ($themeToggle && $themeLabel) {
      $themeToggle.setAttribute('aria-pressed', next === 'dim' ? 'true' : 'false');
      $themeLabel.textContent = next === 'dim' ? 'Paper theme' : 'Dim pass';
    }
    try {
      localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch (_) {
      /* ignore storage restrictions */
    }
  }

  function initThemeAndWakeLock() {
    let saved = 'paper';
    try {
      saved = localStorage.getItem(THEME_STORAGE_KEY) || 'paper';
    } catch (_) {
      saved = 'paper';
    }
    applyTheme(saved);

    if ($themeToggle) {
      $themeToggle.addEventListener('click', function () {
        applyTheme(state.theme === 'dim' ? 'paper' : 'dim');
      });
    }

    if ($wakeToggle && 'wakeLock' in navigator) {
      $wakeToggle.hidden = false;
      $wakeToggle.addEventListener('click', function () {
        toggleWakeLock(!state.wakeLockWanted);
      });
      document.addEventListener('visibilitychange', function () {
        if (state.wakeLockWanted && document.visibilityState === 'visible') {
          acquireWakeLock();
        }
      });
    }
  }

  function syncWakeUi(active) {
    if (!$wakeToggle || !$wakeLabel) return;
    $wakeToggle.setAttribute('aria-pressed', active ? 'true' : 'false');
    $wakeLabel.textContent = active ? 'Screen awake' : 'Keep awake';
  }

  function acquireWakeLock() {
    if (!('wakeLock' in navigator)) return;
    navigator.wakeLock
      .request('screen')
      .then(function (sentinel) {
        state.wakeLockSentinel = sentinel;
        syncWakeUi(true);
        sentinel.addEventListener('release', function () {
          if (!state.wakeLockWanted) syncWakeUi(false);
        });
      })
      .catch(function () {
        state.wakeLockWanted = false;
        syncWakeUi(false);
      });
  }

  function toggleWakeLock(wantOn) {
    state.wakeLockWanted = wantOn;
    if (wantOn) {
      acquireWakeLock();
    } else if (state.wakeLockSentinel) {
      state.wakeLockSentinel.release().catch(function () {});
      state.wakeLockSentinel = null;
      syncWakeUi(false);
    } else {
      syncWakeUi(false);
    }
  }

  function initOfflineSupport() {
    function updateConnectivityNote() {
      if (!$footerStatus) return;
      if (!navigator.onLine) {
        $footerStatus.textContent = 'Offline — reading cached specifications';
      } else {
        $footerStatus.textContent = 'Internal kitchen training reference · Press / to search';
      }
    }

    window.addEventListener('online', updateConnectivityNote);
    window.addEventListener('offline', updateConnectivityNote);
    updateConnectivityNote();

    if ('serviceWorker' in navigator && window.location.protocol.startsWith('http')) {
      navigator.serviceWorker.register('./sw.js').catch(function () {
        /* ignore in environments blocking SW */
      });
    }
  }

  // ==========================================================================
  // Inline Step Timers & Floating Kitchen Timer Dock
  // ==========================================================================

  const STEP_TIME_RE =
    /\b(\d+)(?:\s*(?:-|to)\s*(\d+))?\s*(s|sec|secs|second|seconds|min|mins|minute|minutes|hr|hrs|hour|hours)\b/gi;

  function extractStepTimers(stepText) {
    const found = [];
    const text = String(stepText || '');
    STEP_TIME_RE.lastIndex = 0;
    let m;
    while ((m = STEP_TIME_RE.exec(text)) !== null) {
      const firstVal = parseInt(m[1], 10);
      const secondVal = m[2] ? parseInt(m[2], 10) : null;
      const unitRaw = m[3].toLowerCase();
      if (!firstVal || firstVal <= 0) continue;

      let mult = 1;
      if (unitRaw.startsWith('m')) mult = 60;
      else if (unitRaw.startsWith('h')) mult = 3600;

      // For ranges like "10-15 seconds" or "3-4 minutes", start at the lower bound so food isn't overcooked
      const seconds = firstVal * mult;
      const displayPhrase = m[0];
      found.push({
        seconds: seconds,
        phrase: displayPhrase,
        hasRange: Boolean(secondVal)
      });
    }
    return found;
  }

  function formatDurationClock(totalSeconds) {
    const s = Math.max(0, Math.round(totalSeconds));
    const hrs = Math.floor(s / 3600);
    const mins = Math.floor((s % 3600) / 60);
    const secs = s % 60;
    if (hrs > 0) {
      return hrs + ':' + String(mins).padStart(2, '0') + ':' + String(secs).padStart(2, '0');
    }
    return mins + ':' + String(secs).padStart(2, '0');
  }

  function playTimerChime() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      [0, 0.22, 0.44].forEach(function (offset) {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.value = 880;
        gain.gain.setValueAtTime(0.14, ctx.currentTime + offset);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + offset + 0.16);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(ctx.currentTime + offset);
        osc.stop(ctx.currentTime + offset + 0.17);
      });
    } catch (_) {
      /* audio blocked or unavailable */
    }
  }

  function startStepTimer(seconds, label) {
    state.timers.push({
      id: state.nextTimerId++,
      label: label,
      remaining: seconds,
      running: true,
      done: false
    });
    ensureTimerLoop();
    renderTimerDock();
  }

  function ensureTimerLoop() {
    if (state.timerIntervalId) return;
    state.timerIntervalId = window.setInterval(function () {
      let anyRunning = false;
      let changed = false;

      state.timers.forEach(function (t) {
        if (!t.running || t.done) return;
        anyRunning = true;
        t.remaining = Math.max(0, t.remaining - 1);
        changed = true;
        if (t.remaining === 0) {
          t.running = false;
          t.done = true;
          playTimerChime();
        }
      });

      if (changed) renderTimerDock();
      if (!anyRunning && state.timerIntervalId) {
        window.clearInterval(state.timerIntervalId);
        state.timerIntervalId = null;
      }
    }, 1000);
  }

  function renderTimerDock() {
    if (!$timerDock) return;
    if (state.timers.length === 0) {
      $timerDock.hidden = true;
      $timerDock.innerHTML = '';
      document.body.classList.remove('has-timers');
      return;
    }

    $timerDock.hidden = false;
    document.body.classList.add('has-timers');

    $timerDock.innerHTML =
      '<div class="timer-dock-inner">' +
      state.timers
        .map(function (t) {
          return (
            '<div class="timer-row' +
            (t.done ? ' is-done' : '') +
            '">' +
            '<div class="timer-info">' +
            '<span class="timer-clock">' +
            (t.done ? '0:00 — Done' : formatDurationClock(t.remaining)) +
            '</span>' +
            '<span class="timer-label">' +
            esc(t.label) +
            '</span>' +
            '</div>' +
            '<div class="timer-controls">' +
            '<button type="button" class="util-btn" data-timer-add="' +
            t.id +
            '">+30s</button>' +
            (!t.done
              ? '<button type="button" class="util-btn" data-timer-toggle="' +
                t.id +
                '">' +
                (t.running ? 'Pause' : 'Resume') +
                '</button>'
              : '') +
            '<button type="button" class="util-btn" data-timer-dismiss="' +
            t.id +
            '" aria-label="Dismiss timer">Dismiss</button>' +
            '</div>' +
            '</div>'
          );
        })
        .join('') +
      '</div>';

    $timerDock.querySelectorAll('[data-timer-add]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const id = parseInt(btn.getAttribute('data-timer-add'), 10);
        const t = state.timers.find(function (x) {
          return x.id === id;
        });
        if (t) {
          t.remaining += 30;
          if (t.done) {
            t.done = false;
            t.running = true;
          }
          ensureTimerLoop();
          renderTimerDock();
        }
      });
    });

    $timerDock.querySelectorAll('[data-timer-toggle]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const id = parseInt(btn.getAttribute('data-timer-toggle'), 10);
        const t = state.timers.find(function (x) {
          return x.id === id;
        });
        if (t && !t.done) {
          t.running = !t.running;
          if (t.running) ensureTimerLoop();
          renderTimerDock();
        }
      });
    });

    $timerDock.querySelectorAll('[data-timer-dismiss]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const id = parseInt(btn.getAttribute('data-timer-dismiss'), 10);
        state.timers = state.timers.filter(function (x) {
          return x.id !== id;
        });
        renderTimerDock();
      });
    });
  }

  // ==========================================================================
  // Unresolved Reference Matching
  // ==========================================================================

  const STOP_TOKENS = new Set([
    'and',
    'the',
    'of',
    'a',
    'an',
    'with',
    'in',
    'see',
    'batch',
    'how',
    'to',
    'pre',
    'prepared'
  ]);

  function extractTokens(text, dropParens) {
    let s = String(text || '').toLowerCase();
    if (dropParens) s = s.replace(/\([^)]*\)/g, ' ');
    s = s.replace(/&/g, ' ');
    const words = s.match(/[a-z0-9]+/g) || [];
    const out = new Set();
    words.forEach(function (w) {
      if (dropParens && STOP_TOKENS.has(w)) return;
      out.add(w.length > 3 && w.endsWith('s') ? w.slice(0, -1) : w);
    });
    return out;
  }

  function matchesUnresolvedReference(line, unresEntry) {
    const lineTokens = extractTokens(line, false);
    const branches = String(unresEntry.reference || '').split('/');

    for (let i = 0; i < branches.length; i++) {
      const refTokens = extractTokens(branches[i], true);
      if (!refTokens.size) continue;

      let every = true;
      refTokens.forEach(function (t) {
        if (!lineTokens.has(t)) every = false;
      });
      if (every) return true;

      if (
        refTokens.has('chocolate') &&
        refTokens.has('salted') &&
        refTokens.has('caramel') &&
        refTokens.has('tart') &&
        lineTokens.has('chocolate') &&
        lineTokens.has('tart')
      ) {
        return true;
      }
    }
    return false;
  }

  function getUnresolvedForLine(recordId, lineText) {
    if (!state.db) return [];
    return asList(state.db.unresolved_references).filter(function (u) {
      return asList(u.used_on).includes(recordId) && matchesUnresolvedReference(lineText, u);
    });
  }

  // ==========================================================================
  // Audit & Indexing on Load
  // ==========================================================================

  function verifyCountsOnLoad(db) {
    const desserts = asList(db.desserts);
    const comps = asList(db.components);
    const batches = comps.filter(function (c) {
      return c.kind === 'batch';
    });
    const howTos = comps.filter(function (c) {
      return c.kind === 'how_to';
    });
    const unres = asList(db.unresolved_references);
    const hc = asList(db.needs_head_chef_confirmation);
    const dWithPhotos = desserts.filter(function (d) {
      return getSpecPhotos(d).length > 0;
    });
    const cWithPhotos = comps.filter(function (c) {
      return getSpecPhotos(c).length > 0;
    });

    const checks = [
      ['desserts', desserts.length, 55],
      ['components', comps.length, 37],
      ['batch components', batches.length, 28],
      ['how-to components', howTos.length, 9],
      ['unresolved references', unres.length, 9],
      ['head-chef questions', hc.length, 15],
      ['desserts with local spec photo', dWithPhotos.length, 46],
      ['components with local spec photo', cWithPhotos.length, 34]
    ];

    checks.forEach(function (row) {
      if (row[1] !== row[2]) {
        console.warn(
          '[Database count mismatch] Expected ' + row[2] + ' ' + row[0] + ', found ' + row[1] + '.'
        );
      }
    });
  }

  function getSpecPhotos(record) {
    const out = [];
    const seen = new Set();

    function add(img, fallbackTitle) {
      if (!img || !img.local_file || seen.has(img.local_file)) return;
      seen.add(img.local_file);
      out.push({
        local_file: img.local_file,
        src: encodeLocalPath(img.local_file),
        title: img.title || fallbackTitle || record.name
      });
    }

    if (record.source && Array.isArray(record.source.spec_images)) {
      record.source.spec_images.forEach(function (im) {
        add(im, record.name);
      });
    }

    asList(record.extra_sheets).forEach(function (sheet) {
      if (sheet && Array.isArray(sheet.spec_images)) {
        sheet.spec_images.forEach(function (im) {
          add(im, sheet.title || sheet.sheet_title || record.name);
        });
      }
    });

    return out;
  }

  function indexDatabase(db) {
    state.db = db;
    state.dessertsById.clear();
    state.componentsById.clear();
    state.headChefByRecord.clear();
    state.variantsByParent.clear();
    state.dessertIndex.clear();

    verifyCountsOnLoad(db);

    asList(db.components).forEach(function (c) {
      state.componentsById.set(c.id, c);
    });

    asList(db.needs_head_chef_confirmation).forEach(function (hc) {
      asList(hc.records).forEach(function (recId) {
        if (!state.headChefByRecord.has(recId)) state.headChefByRecord.set(recId, []);
        state.headChefByRecord.get(recId).push(hc);
      });
    });

    const menusByDessert = new Map();
    asList(db.menus).forEach(function (m) {
      asList(m.dessert_records).forEach(function (did) {
        if (!menusByDessert.has(did)) menusByDessert.set(did, new Set());
        menusByDessert.get(did).add(m.menu_id);
      });
    });

    asList(db.desserts).forEach(function (d) {
      state.dessertsById.set(d.id, d);

      if (d.parent_dessert_id) {
        if (!state.variantsByParent.has(d.parent_dessert_id)) {
          state.variantsByParent.set(d.parent_dessert_id, []);
        }
        state.variantsByParent.get(d.parent_dessert_id).push(d);
      }

      const confirmed = d.allergen_status === 'official_allergen_checker' && Boolean(d.allergens);
      const varies = Boolean(confirmed && d.allergens.varies_by_menu_item);

      let options = [];
      if (confirmed) {
        if (varies) {
          options = asList(d.allergens.menu_items).map(function (mi) {
            return {
              name: mi.menu_item_name,
              contains: asList(mi.contains),
              suitable_for: asList(mi.suitable_for)
            };
          });
        } else {
          options = [
            {
              name: d.name,
              contains: asList(d.allergens.contains),
              suitable_for: asList(d.allergens.suitable_for)
            }
          ];
        }
      }

      const searchBlob = [
        d.id,
        d.name,
        d.menu_section,
        asList(d.ingredients).join(' '),
        asList(d.variants)
          .map(function (v) {
            return (v.name || '') + ' ' + asList(v.ingredients).join(' ');
          })
          .join(' '),
        asList(d.components)
          .map(function (c) {
            return (c.component_id || '') + ' ' + (c.component_name || '') + ' ' + (c.ingredient_line || '');
          })
          .join(' ')
      ]
        .join(' ')
        .toLowerCase();

      state.dessertIndex.set(d.id, {
        confirmed: confirmed,
        varies: varies,
        options: options,
        menus: menusByDessert.get(d.id) || new Set(),
        searchBlob: searchBlob
      });
    });

    if ($footerSource) {
      $footerSource.textContent =
        db.document_title + ' · Extracted ' + db.last_extracted + ' · deliverables/bills_desserts_database.json';
    }
  }

  // ==========================================================================
  // Library Filtering + Excluded Sweet Items Search Fallback
  // ==========================================================================

  const FREE_FROM_KEYS = [
    { key: 'Milk', label: 'Milk' },
    { key: 'Eggs', label: 'Eggs' },
    { key: 'Gluten', label: 'Gluten (any)' },
    { key: 'Soya', label: 'Soya' },
    { key: 'Sulphites', label: 'Sulphites' }
  ];

  const DIETARY_KEYS = [
    { key: 'Vegetarian', label: 'Vegetarian' },
    { key: 'Vegan', label: 'Vegan' },
    { key: 'Suitable for Coeliacs', label: 'Suitable for coeliacs' }
  ];

  function containsMatchesKey(containsList, filterKey) {
    if (filterKey === 'Gluten') {
      return containsList.some(function (item) {
        return item.toLowerCase().includes('gluten');
      });
    }
    if (filterKey === 'Sulphites') {
      return containsList.some(function (item) {
        return item.toLowerCase().includes('sulph');
      });
    }
    return containsList.includes(filterKey);
  }

  function activeFilterCount() {
    let n = 0;
    if (state.filters.menu !== 'ALL') n += 1;
    n += state.filters.freeFrom.size;
    n += state.filters.dietary.size;
    if (state.filters.includeArchived) n += 1;
    return n;
  }

  function hasAnyFilterOrSearch() {
    return state.filters.query.trim() !== '' || activeFilterCount() > 0;
  }

  function filterDesserts() {
    const f = state.filters;
    const terms = f.query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const needConfirmed = f.freeFrom.size > 0 || f.dietary.size > 0;
    const explicitArchivedMenu = f.menu === 'OLDER_PDF' || f.menu === 'NAME_ONLY';
    const allowArchived = f.includeArchived || explicitArchivedMenu;

    const results = [];
    let hiddenUnconfirmed = 0;
    let hiddenArchivedMatches = 0;

    asList(state.db.desserts).forEach(function (d) {
      const idx = state.dessertIndex.get(d.id);

      // 1. Search query
      if (terms.length) {
        for (let i = 0; i < terms.length; i++) {
          if (!idx.searchBlob.includes(terms[i])) return;
        }
      }

      // 2. Menu filter
      if (f.menu !== 'ALL') {
        if (f.menu === 'OLDER_PDF') {
          if (d.record_type !== 'legacy_pdf') return;
        } else if (f.menu === 'NAME_ONLY') {
          if (d.record_type !== 'name_only') return;
        } else if (!idx.menus.has(f.menu)) {
          return;
        }
      }

      // 3. Archive filter (hide older April PDF & name-only specs by default during service)
      if (!allowArchived && isArchivedRecord(d)) {
        hiddenArchivedMatches += 1;
        return;
      }

      // 4. Free-from & Dietary (only considers confirmed desserts)
      if (needConfirmed && !idx.confirmed) {
        hiddenUnconfirmed += 1;
        return;
      }

      if (needConfirmed) {
        const reqFree = Array.from(f.freeFrom);
        const reqDiet = Array.from(f.dietary);

        const anyOptionMatches = idx.options.some(function (opt) {
          const okFree = reqFree.every(function (fk) {
            return !containsMatchesKey(opt.contains, fk);
          });
          const okDiet = reqDiet.every(function (dk) {
            return opt.suitable_for.includes(dk);
          });
          return okFree && okDiet;
        });

        if (!anyOptionMatches) return;
      }

      results.push(d);
    });

    // Search fallback to excluded_sweet_items[] (milkshakes, breakfast pancakes, porridge, etc.)
    let appendixMatches = [];
    if (terms.length > 0) {
      appendixMatches = asList(state.db.excluded_sweet_items).filter(function (item) {
        const blob = [
          item.id || '',
          item.name || '',
          item.category || '',
          item.spec_sheet_title || '',
          item.why_not_a_dessert || ''
        ]
          .join(' ')
          .toLowerCase();
        return terms.every(function (t) {
          return blob.includes(t);
        });
      });
    }

    return {
      results: results,
      hiddenUnconfirmed: hiddenUnconfirmed,
      hiddenArchivedMatches: hiddenArchivedMatches,
      needConfirmed: needConfirmed,
      allowArchived: allowArchived,
      appendixMatches: appendixMatches
    };
  }

  // ==========================================================================
  // Routing
  // ==========================================================================

  function getRoute() {
    const hash = (window.location.hash || '#/').replace(/^#/, '');
    const path = hash.startsWith('/') ? hash : '/' + hash;

    const dMatch = path.match(/^\/dessert\/([A-Za-z0-9_-]+)$/);
    if (dMatch) return { page: 'dessert', id: dMatch[1] };

    const bMatch = path.match(/^\/batch\/([A-Za-z0-9_-]+)$/);
    if (bMatch) return { page: 'batch', id: bMatch[1] };

    if (path === '/batches') return { page: 'batches' };
    if (path === '/questions' || path === '/head-chef') return { page: 'questions' };
    if (path === '/training' || path === '/assessment') return { page: 'training' };
    if (path === '/' || path === '') return { page: 'library' };

    return { page: 'not-found', path: path };
  }

  function syncTopNav(page) {
    const key =
      page === 'batch' || page === 'batches'
        ? 'batches'
        : page === 'questions'
        ? 'questions'
        : page === 'training'
        ? 'training'
        : 'library';

    document.querySelectorAll('[data-nav]').forEach(function (link) {
      const active = link.getAttribute('data-nav') === key;
      link.classList.toggle('is-active', active);
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
  }

  function renderRoute() {
    if (!state.db) return;

    if (!$drawer.hidden) closeDrawer(false);
    if (!$viewer.hidden) closeViewer(false);
    state.mobileFilterSheetOpen = false;
    state.kbdSelectedIndex = -1;
    document.body.classList.remove('is-locked');

    const route = getRoute();
    syncTopNav(route.page);

    if (route.page === 'library') {
      renderLibraryPage();
    } else if (route.page === 'dessert') {
      renderDessertPage(route.id);
    } else if (route.page === 'batches') {
      renderBatchesIndexPage();
    } else if (route.page === 'batch') {
      renderBatchPage(route.id);
    } else if (route.page === 'questions') {
      renderQuestionsPage();
    } else if (route.page === 'training') {
      renderTrainingPage();
    } else {
      renderNotFound('Page not found.');
    }

    window.scrollTo(0, 0);
  }

  function renderNotFound(message) {
    document.title = "Not found — Bill's Desserts";
    $main.innerHTML =
      '<div class="prose" style="padding:var(--sp-8) 0;">' +
      '<h1 class="page-title">Not found</h1>' +
      '<p class="meta-line" style="margin:var(--sp-3) 0 var(--sp-6);">' +
      esc(message) +
      '</p>' +
      '<p><a href="#/">Return to dessert library</a></p>' +
      '</div>';
  }

  // ==========================================================================
  // Page 1: Library (#/) — Editorial List + Smart Archive Default + Appendix Fallback
  // ==========================================================================

  function renderMenuSelectOptions() {
    const fMenu = state.filters.menu;
    const specPages = [];
    const customerMenus = [];

    asList(state.db.menus).forEach(function (m) {
      const n = asList(m.dessert_records).length;
      if (!n) return;
      const entry = { id: m.menu_id, text: m.name + ' (' + n + ')' };
      if (m.type === 'customer_menu_allergen_checker') customerMenus.push(entry);
      else specPages.push(entry);
    });

    const olderPdfCount = asList(state.db.desserts).filter(function (d) {
      return d.record_type === 'legacy_pdf';
    }).length;
    const nameOnlyCount = asList(state.db.desserts).filter(function (d) {
      return d.record_type === 'name_only';
    }).length;

    let html =
      '<option value="ALL"' +
      (fMenu === 'ALL' ? ' selected' : '') +
      '>All active menus</option>';

    html += '<optgroup label="Spec book sections">';
    specPages.forEach(function (m) {
      html +=
        '<option value="' +
        esc(m.id) +
        '"' +
        (fMenu === m.id ? ' selected' : '') +
        '>' +
        esc(m.text) +
        '</option>';
    });
    html += '</optgroup>';

    html += '<optgroup label="Allergen Checker menus">';
    customerMenus.forEach(function (m) {
      html +=
        '<option value="' +
        esc(m.id) +
        '"' +
        (fMenu === m.id ? ' selected' : '') +
        '>' +
        esc(m.text) +
        '</option>';
    });
    html += '</optgroup>';

    html += '<optgroup label="Archived / no spec sheet">';
    html +=
      '<option value="OLDER_PDF"' +
      (fMenu === 'OLDER_PDF' ? ' selected' : '') +
      '>Older PDF menu (' +
      olderPdfCount +
      ')</option>';
    html +=
      '<option value="NAME_ONLY"' +
      (fMenu === 'NAME_ONLY' ? ' selected' : '') +
      '>Name only, no spec (' +
      nameOnlyCount +
      ')</option>';
    html += '</optgroup>';

    return html;
  }

  function renderFiltersRailHtml() {
    const f = state.filters;

    const freeFromHtml = FREE_FROM_KEYS.map(function (item) {
      const checked = f.freeFrom.has(item.key);
      return (
        '<li><label class="check-option">' +
        '<input type="checkbox" data-free-from="' +
        esc(item.key) +
        '"' +
        (checked ? ' checked' : '') +
        '>' +
        '<span>' +
        esc(item.label) +
        '</span></label></li>'
      );
    }).join('');

    const dietaryHtml = DIETARY_KEYS.map(function (item) {
      const checked = f.dietary.has(item.key);
      return (
        '<li><label class="check-option">' +
        '<input type="checkbox" data-dietary="' +
        esc(item.key) +
        '"' +
        (checked ? ' checked' : '') +
        '>' +
        '<span>' +
        esc(item.label) +
        '</span></label></li>'
      );
    }).join('');

    return (
      '<div id="filter-sheet-backdrop" class="filter-sheet-backdrop" hidden></div>' +
      '<aside id="filter-rail" class="filter-rail" aria-label="Filters">' +
      '<div class="filter-sheet-head">' +
      '<strong>Filters</strong>' +
      '<button type="button" id="close-filter-sheet" class="bar-btn">' +
      Icons.svg('x') +
      '<span>Close</span></button>' +
      '</div>' +
      '<div class="filter-sheet-body">' +
      '<div class="filter-group">' +
      '<label class="filter-group-title" for="menu-filter-select">Menu</label>' +
      '<select id="menu-filter-select" class="select-input">' +
      renderMenuSelectOptions() +
      '</select>' +
      '</div>' +
      '<div class="filter-group">' +
      '<span class="filter-group-title">Free from (confirmed only)</span>' +
      '<ul class="check-list">' +
      freeFromHtml +
      '</ul>' +
      '</div>' +
      '<div class="filter-group">' +
      '<span class="filter-group-title">Dietary (confirmed only)</span>' +
      '<ul class="check-list">' +
      dietaryHtml +
      '</ul>' +
      '</div>' +
      '<div class="filter-group">' +
      '<span class="filter-group-title">Archived records</span>' +
      '<label class="check-option">' +
      '<input type="checkbox" id="include-archived-cb"' +
      (f.includeArchived ? ' checked' : '') +
      '>' +
      '<span>Include older PDF &amp; name-only (9)</span>' +
      '</label>' +
      '</div>' +
      '</div>' +
      '<div class="filter-sheet-foot">' +
      '<button type="button" id="sheet-clear-btn" class="text-link">Clear filters</button>' +
      '<button type="button" id="sheet-apply-btn" class="btn-control btn-control--accent">Done</button>' +
      '</div>' +
      '</aside>'
    );
  }

  function renderLibraryRow(d) {
    const idx = state.dessertIndex.get(d.id);
    let allergenHtml = '';
    let dietaryHtml = '';

    if (idx.confirmed) {
      if (idx.varies) {
        allergenHtml = '<span class="row-allergens">Allergens vary by option</span>';
        const unionDiet = new Set();
        idx.options.forEach(function (o) {
          o.suitable_for.forEach(function (s) {
            unionDiet.add(s);
          });
        });
        dietaryHtml = renderDietaryMarks(Array.from(unionDiet), ' (varies by option)');
      } else {
        const contains = asList(d.allergens.contains);
        if (contains.length === 0) {
          allergenHtml = '<span class="row-allergens">No allergens listed on the Allergen Checker</span>';
        } else {
          allergenHtml = '<span class="row-allergens">Contains: ' + esc(contains.join(' · ')) + '</span>';
        }
        dietaryHtml = renderDietaryMarks(d.allergens.suitable_for);
      }
    } else {
      allergenHtml =
        '<span class="caution-inline">' +
        Icons.svg('triangle-alert') +
        '<span>Allergens not confirmed</span></span>';
    }

    const archivedTag = isArchivedRecord(d) ? ' · ' + formatRecordType(d.record_type) : '';

    return (
      '<li class="record-row">' +
      '<a href="#/dessert/' +
      esc(d.id) +
      '" class="record-row-link">' +
      '<div class="row-top">' +
      '<span class="row-title">' +
      esc(d.name) +
      '</span>' +
      '<span class="row-meta">' +
      esc(d.id) +
      '</span>' +
      '</div>' +
      '<div class="row-meta">' +
      esc(d.menu_section + archivedTag) +
      '</div>' +
      '<div class="row-bottom">' +
      allergenHtml +
      dietaryHtml +
      '</div>' +
      '</a>' +
      '</li>'
    );
  }

  function renderAppendixMatchesHtml(items) {
    if (!items || !items.length) return '';
    return (
      '<section class="appendix-matches" aria-label="Excluded sweet items from other menus">' +
      '<h2 class="section-heading">Not counted as a dessert — listed in other menu specs (' +
      items.length +
      ')</h2>' +
      items
        .map(function (item) {
          return (
            '<div class="appendix-item">' +
            '<p class="question-title">' +
            esc(item.name) +
            ' <span class="meta-line">(' +
            esc(item.id) +
            ')</span></p>' +
            '<p class="question-evidence">' +
            esc(item.why_not_a_dessert) +
            '</p>' +
            (item.page_reference
              ? '<p class="meta-line" style="margin:0;">Source: ' + esc(item.page_reference) + '</p>'
              : '') +
            '</div>'
          );
        })
        .join('') +
      '</section>'
    );
  }

  function renderLibraryPage() {
    document.title = "Bill's Desserts — Kitchen Reference";

    const html =
      '<div class="library-header">' +
      '<div class="library-header-row">' +
      '<h1 class="page-title">Desserts</h1>' +
      '<span class="meta-line" id="library-count"></span>' +
      '</div>' +
      '</div>' +
      '<div class="library-layout">' +
      renderFiltersRailHtml() +
      '<div class="library-main">' +
      '<div class="search-controls">' +
      '<div class="search-field">' +
      '<span class="search-field-icon">' +
      Icons.svg('search') +
      '</span>' +
      '<input id="library-search" class="search-input" type="search" placeholder="Search desserts, ingredients, batches or IDs" value="' +
      esc(state.filters.query) +
      '" aria-label="Search desserts">' +
      '<span id="library-kbd-hint" class="search-kbd-hint"' +
      (state.filters.query ? ' hidden' : '') +
      '>/</span>' +
      '<button type="button" id="library-search-clear" class="search-clear" aria-label="Clear search"' +
      (state.filters.query ? '' : ' hidden') +
      '>' +
      Icons.svg('x') +
      '</button>' +
      '</div>' +
      '<div class="toolbar-row">' +
      '<div class="toolbar-left">' +
      '<button type="button" id="open-filter-sheet" class="btn-control mobile-filter-btn">' +
      '<span>Filters</span>' +
      '<span id="mobile-filter-count" class="filter-count"' +
      (activeFilterCount() ? '' : ' hidden') +
      '>' +
      activeFilterCount() +
      '</span>' +
      '</button>' +
      '<span id="toolbar-result-summary" class="meta-line"></span>' +
      '</div>' +
      '<div class="toolbar-right">' +
      '<button type="button" id="clear-all-filters" class="text-link"' +
      (hasAnyFilterOrSearch() ? '' : ' hidden') +
      '>Clear filters</button>' +
      '</div>' +
      '</div>' +
      '</div>' +
      '<div id="library-list-wrap" aria-live="polite"></div>' +
      '<div class="library-footnotes">' +
      '<p id="hidden-archived-line" class="hidden-unconfirmed-note"></p>' +
      '<p id="hidden-unconfirmed-line" class="hidden-unconfirmed-note"></p>' +
      '</div>' +
      '<div id="appendix-fallback-wrap"></div>' +
      '</div>' +
      '</div>';

    $main.innerHTML = html;
    bindLibraryEvents();
    refreshLibraryList();
  }

  function refreshLibraryList() {
    const out = filterDesserts();
    const total = state.db.desserts.length;
    const fCount = activeFilterCount();
    state.kbdSelectedIndex = -1;

    const $topCount = document.getElementById('library-count');
    const $summary = document.getElementById('toolbar-result-summary');
    const $clearBtn = document.getElementById('clear-all-filters');
    const $mobCount = document.getElementById('mobile-filter-count');
    const $wrap = document.getElementById('library-list-wrap');
    const $hiddenArch = document.getElementById('hidden-archived-line');
    const $hiddenNote = document.getElementById('hidden-unconfirmed-line');
    const $appendixWrap = document.getElementById('appendix-fallback-wrap');
    const $applyBtn = document.getElementById('sheet-apply-btn');
    const $kbdHint = document.getElementById('library-kbd-hint');

    const countStr = out.results.length + ' of ' + total;
    if ($topCount) $topCount.textContent = countStr;
    if ($summary) {
      $summary.textContent =
        countStr + (out.allowArchived ? ' shown (including archived)' : ' active specs shown');
    }
    if ($applyBtn) $applyBtn.textContent = 'Show ' + out.results.length;
    if ($clearBtn) $clearBtn.hidden = !hasAnyFilterOrSearch();
    if ($kbdHint) $kbdHint.hidden = Boolean(state.filters.query);

    if ($mobCount) {
      $mobCount.textContent = String(fCount);
      $mobCount.hidden = fCount === 0;
    }

    if ($hiddenArch) {
      if (!out.allowArchived && out.hiddenArchivedMatches > 0) {
        $hiddenArch.innerHTML =
          esc(out.hiddenArchivedMatches) +
          ' older PDF / name-only ' +
          (out.hiddenArchivedMatches === 1 ? 'record' : 'records') +
          ' hidden during active service — <button type="button" id="inline-show-archived" class="link-btn" style="min-height:auto;">Show all 55</button>.';
        const $btn = document.getElementById('inline-show-archived');
        if ($btn) {
          $btn.addEventListener('click', function () {
            state.filters.includeArchived = true;
            const $cb = document.getElementById('include-archived-cb');
            if ($cb) $cb.checked = true;
            refreshLibraryList();
          });
        }
      } else {
        $hiddenArch.textContent = '';
      }
    }

    if ($hiddenNote) {
      if (out.needConfirmed) {
        $hiddenNote.textContent =
          out.hiddenUnconfirmed +
          (out.hiddenUnconfirmed === 1 ? ' dessert' : ' desserts') +
          " hidden because their allergens aren't confirmed.";
      } else {
        const visibleUnconfirmed = out.results.filter(function (d) {
          return d.allergen_status !== 'official_allergen_checker';
        }).length;
        $hiddenNote.textContent =
          '0 desserts hidden because their allergens aren\'t confirmed (' +
          visibleUnconfirmed +
          ' shown without confirmed Allergen Checker entries are excluded whenever Free from or Dietary filters are active).';
      }
    }

    if ($appendixWrap) {
      $appendixWrap.innerHTML = renderAppendixMatchesHtml(out.appendixMatches);
    }

    if (!$wrap) return;

    if (out.results.length === 0) {
      $wrap.innerHTML =
        '<p class="meta-line" style="padding:var(--sp-6) 0;">No desserts match the current search and filters.</p>';
      return;
    }

    $wrap.innerHTML = '<ul class="record-list">' + out.results.map(renderLibraryRow).join('') + '</ul>';
  }

  function toggleMobileFilterSheet(open) {
    const $rail = document.getElementById('filter-rail');
    const $backdrop = document.getElementById('filter-sheet-backdrop');
    if (!$rail || !$backdrop) return;
    state.mobileFilterSheetOpen = open;
    $rail.classList.toggle('is-sheet-open', open);
    $backdrop.hidden = !open;
    document.body.classList.toggle('is-locked', open);
  }

  function clearLibraryFilters() {
    state.filters.query = '';
    state.filters.menu = 'ALL';
    state.filters.freeFrom.clear();
    state.filters.dietary.clear();
    state.filters.includeArchived = false;
    renderLibraryPage();
  }

  function bindSearchListKeyboardNav($input, listWrapId) {
    if (!$input) return;
    $input.addEventListener('keydown', function (e) {
      const $wrap = document.getElementById(listWrapId);
      if (!$wrap) return;
      const rows = Array.from($wrap.querySelectorAll('.record-row'));
      if (!rows.length) return;

      if (e.key === 'ArrowDown') {
        e.preventDefault();
        state.kbdSelectedIndex = Math.min(rows.length - 1, state.kbdSelectedIndex + 1);
        syncKbdRowSelection(rows);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        state.kbdSelectedIndex = Math.max(0, state.kbdSelectedIndex - 1);
        syncKbdRowSelection(rows);
      } else if (e.key === 'Enter' && state.kbdSelectedIndex >= 0 && rows[state.kbdSelectedIndex]) {
        const link = rows[state.kbdSelectedIndex].querySelector('a[href]');
        if (link) {
          e.preventDefault();
          window.location.hash = link.getAttribute('href');
        }
      }
    });
  }

  function syncKbdRowSelection(rows) {
    rows.forEach(function (r, idx) {
      const active = idx === state.kbdSelectedIndex;
      r.classList.toggle('is-kbd-selected', active);
      if (active) r.scrollIntoView({ block: 'nearest' });
    });
  }

  function bindLibraryEvents() {
    const $search = document.getElementById('library-search');
    const $searchClear = document.getElementById('library-search-clear');
    const $menu = document.getElementById('menu-filter-select');
    const $archCb = document.getElementById('include-archived-cb');
    const $clearAll = document.getElementById('clear-all-filters');
    const $sheetClear = document.getElementById('sheet-clear-btn');
    const $openSheet = document.getElementById('open-filter-sheet');
    const $closeSheet = document.getElementById('close-filter-sheet');
    const $applySheet = document.getElementById('sheet-apply-btn');
    const $backdrop = document.getElementById('filter-sheet-backdrop');

    if ($search) {
      $search.addEventListener('input', function () {
        state.filters.query = $search.value;
        if ($searchClear) $searchClear.hidden = !$search.value;
        refreshLibraryList();
      });
      bindSearchListKeyboardNav($search, 'library-list-wrap');
    }

    if ($searchClear) {
      $searchClear.addEventListener('click', function () {
        state.filters.query = '';
        if ($search) {
          $search.value = '';
          $search.focus();
        }
        $searchClear.hidden = true;
        refreshLibraryList();
      });
    }

    if ($menu) {
      $menu.addEventListener('change', function () {
        state.filters.menu = $menu.value;
        refreshLibraryList();
      });
    }

    if ($archCb) {
      $archCb.addEventListener('change', function () {
        state.filters.includeArchived = $archCb.checked;
        refreshLibraryList();
      });
    }

    $main.querySelectorAll('[data-free-from]').forEach(function (cb) {
      cb.addEventListener('change', function () {
        const k = cb.getAttribute('data-free-from');
        if (cb.checked) state.filters.freeFrom.add(k);
        else state.filters.freeFrom.delete(k);
        refreshLibraryList();
      });
    });

    $main.querySelectorAll('[data-dietary]').forEach(function (cb) {
      cb.addEventListener('change', function () {
        const k = cb.getAttribute('data-dietary');
        if (cb.checked) state.filters.dietary.add(k);
        else state.filters.dietary.delete(k);
        refreshLibraryList();
      });
    });

    if ($clearAll) $clearAll.addEventListener('click', clearLibraryFilters);
    if ($sheetClear) $sheetClear.addEventListener('click', clearLibraryFilters);
    if ($openSheet) {
      $openSheet.addEventListener('click', function () {
        toggleMobileFilterSheet(true);
      });
    }
    if ($closeSheet) {
      $closeSheet.addEventListener('click', function () {
        toggleMobileFilterSheet(false);
      });
    }
    if ($applySheet) {
      $applySheet.addEventListener('click', function () {
        toggleMobileFilterSheet(false);
      });
    }
    if ($backdrop) {
      $backdrop.addEventListener('click', function () {
        toggleMobileFilterSheet(false);
      });
    }
  }

  // ==========================================================================
  // Small Modular Render Functions for Dessert & Batch Pages
  // ==========================================================================

  function renderJumpBar(items) {
    return (
      '<nav class="jump-bar" aria-label="Jump to section">' +
      items
        .map(function (it) {
          return (
            '<a href="#' +
            esc(it.id) +
            '" class="jump-link" data-jump-to="' +
            esc(it.id) +
            '">' +
            esc(it.label) +
            '</a>'
          );
        })
        .join('') +
      '</nav>'
    );
  }

  function hasSelectableOptions(d) {
    if (d.allergen_status !== 'official_allergen_checker' || !d.allergens) return false;
    const items = asList(d.allergens.menu_items);
    if (items.length <= 1) return false;
    return Boolean(
      d.allergens.varies_by_menu_item ||
        asList(d.variants).length > 1 ||
        (d.dietary_information && d.dietary_information.energy_varies_by_menu_item)
    );
  }

  function getSelectedOptionIndex(d) {
    if (!hasSelectableOptions(d)) return 'ALL';
    const stored = state.selectedOptionByDessert.get(d.id);
    if (stored == null || stored === 'ALL') return 'ALL';
    const items = asList(d.allergens.menu_items);
    return stored >= 0 && stored < items.length ? stored : 'ALL';
  }

  /** Interactive Ticket Option Switcher (multi-flavour / sundae option dishes) */
  function renderOptionSwitcher(d) {
    if (!hasSelectableOptions(d)) return '';
    const items = asList(d.allergens.menu_items);
    const selected = getSelectedOptionIndex(d);

    return (
      '<div class="option-switcher" role="region" aria-label="Filter by ticket option">' +
      '<span class="option-switcher-label">Ticket option</span>' +
      '<div class="option-tabs">' +
      '<button type="button" class="scale-btn' +
      (selected === 'ALL' ? ' is-active' : '') +
      '" data-select-option="ALL" data-option-dessert="' +
      esc(d.id) +
      '">All options (' +
      items.length +
      ')</button>' +
      items
        .map(function (mi, idx) {
          const label = mi.variant || mi.menu_item_name;
          return (
            '<button type="button" class="scale-btn' +
            (selected === idx ? ' is-active' : '') +
            '" data-select-option="' +
            idx +
            '" data-option-dessert="' +
            esc(d.id) +
            '">' +
            esc(label) +
            '</button>'
          );
        })
        .join('') +
      '</div>' +
      '</div>'
    );
  }

  /** 1. Allergen band (full width at top; adapts to selected ticket option) */
  function renderAllergenBand(d) {
    const confirmed = d.allergen_status === 'official_allergen_checker' && Boolean(d.allergens);
    const selOpt = getSelectedOptionIndex(d);
    let html = '<section class="allergen-band" aria-label="Allergens and dietary suitability">';

    if (confirmed) {
      const a = d.allergens;
      const menuItems = asList(a.menu_items);

      if (selOpt !== 'ALL' && menuItems[selOpt]) {
        // Isolated single ticket option!
        const mi = menuItems[selOpt];
        const contains = asList(mi.contains);
        const mayContain = asList(mi.may_contain);

        if (contains.length === 0) {
          html +=
            '<div class="allergen-band-clear">' +
            '<strong>' +
            esc(mi.menu_item_name) +
            ': No allergens listed on the Allergen Checker</strong>' +
            (mi.energy_kcal != null ? ' · <span class="tabular">' + esc(mi.energy_kcal) + ' kcal</span>' : '') +
            '</div>';
        } else {
          html +=
            '<div class="allergen-band-red">' +
            Icons.svg('triangle-alert') +
            '<div><strong>' +
            esc(mi.menu_item_name) +
            ' — Contains: ' +
            esc(contains.join(', ')) +
            '</strong>' +
            (mayContain.length ? '<div style="margin-top:4px;">May contain: ' + esc(mayContain.join(', ')) + '</div>' : '') +
            '</div>' +
            '</div>';
        }

        const dietHtml = renderDietaryMarks(mi.suitable_for);
        const kcalNote =
          mi.energy_kcal != null && contains.length > 0
            ? '<span class="meta-line">' + esc(mi.energy_kcal) + ' kcal</span>'
            : '';
        if (dietHtml || kcalNote) {
          html += '<div class="allergen-band-sub">' + dietHtml + kcalNote + '</div>';
        }
      } else if (a.varies_by_menu_item) {
        const rows = menuItems
          .map(function (mi) {
            const cList = asList(mi.contains);
            const mList = asList(mi.may_contain);
            const containsTxt = cList.length ? esc(cList.join(', ')) : NONE_LISTED;
            const mayTxt = mList.length ? esc(mList.join(', ')) : NONE_LISTED;
            const dietHtml = renderDietaryMarks(mi.suitable_for) || NONE_LISTED;
            const kcalTxt = mi.energy_kcal != null ? esc(mi.energy_kcal) + ' kcal' : renderMissing();
            return (
              '<tr>' +
              '<td><strong>' +
              esc(mi.menu_item_name) +
              '</strong></td>' +
              '<td>' +
              containsTxt +
              '</td>' +
              '<td>' +
              mayTxt +
              '</td>' +
              '<td>' +
              dietHtml +
              '</td>' +
              '<td class="tabular">' +
              kcalTxt +
              '</td>' +
              '</tr>'
            );
          })
          .join('');

        html +=
          '<div class="allergen-band-red">' +
          Icons.svg('triangle-alert') +
          '<div><strong>Allergens vary by option.</strong> Select a ticket option below or check the table before serving.</div>' +
          '</div>' +
          '<div class="table-scroll" style="margin-top:var(--sp-3);">' +
          '<table class="spec-table spec-table--wide">' +
          '<thead><tr><th>Menu item</th><th>Contains</th><th>May contain</th><th>Dietary</th><th>Energy</th></tr></thead>' +
          '<tbody>' +
          rows +
          '</tbody></table></div>';
      } else {
        const contains = asList(a.contains);
        const mayContain = asList(a.may_contain);

        if (contains.length === 0) {
          html +=
            '<div class="allergen-band-clear">' +
            '<strong>No allergens listed on the Allergen Checker</strong>' +
            (mayContain.length ? ' · May contain: ' + esc(mayContain.join(', ')) : '') +
            '</div>';
        } else {
          html +=
            '<div class="allergen-band-red">' +
            Icons.svg('triangle-alert') +
            '<div><strong>Contains: ' +
            esc(contains.join(', ')) +
            '</strong>' +
            (mayContain.length ? '<div style="margin-top:4px;">May contain: ' + esc(mayContain.join(', ')) + '</div>' : '') +
            '</div>' +
            '</div>';
        }

        const dietHtml = renderDietaryMarks(a.suitable_for);
        if (dietHtml) {
          html += '<div class="allergen-band-sub">' + dietHtml + '</div>';
        }
      }
    } else {
      let whyHtml = '';
      if (
        d.allergen_status === 'no_confirmed_published_entry' &&
        d.allergens &&
        asList(d.allergens.menu_items).length > 0
      ) {
        const mi = d.allergens.menu_items[0];
        whyHtml =
          '<details class="why-disclosure">' +
          '<summary>Why</summary>' +
          '<div class="why-disclosure-body">' +
          'Nearest published Allergen Checker entry: <strong>' +
          esc(mi.menu_item_name) +
          '</strong> on <em>' +
          esc(mi.menu) +
          '</em> (' +
          esc(d.allergen_match_confidence || 'unconfirmed') +
          ' match). ' +
          esc(mi.match_note || '') +
          '</div>' +
          '</details>';
      }

      html +=
        '<div class="allergen-band-caution">' +
        '<p><strong>' +
        Icons.svg('triangle-alert') +
        ' Allergens not confirmed for this dish. Check with the head chef before serving anyone with an allergy.</strong></p>' +
        '<p>' +
        esc(d.allergen_note || NOT_SPECIFIED) +
        '</p>' +
        whyHtml +
        '</div>';
    }

    const alcoholLines =
      d.dietary_information && asList(d.dietary_information.alcohol_related_ingredient_lines);
    if (alcoholLines && alcoholLines.length > 0) {
      html +=
        '<p class="meta-line" style="margin:var(--sp-2) 0 0;">Alcohol-related ingredient line on spec sheet: ' +
        esc(alcoholLines.join(' · ')) +
        '</p>';
    }

    html += '</section>';
    return html;
  }

  /** Side-by-side factual Variant Diff against parent_dessert_id */
  function renderVariantDiff(d) {
    if (!d.parent_dessert_id) return '';
    const parent = state.dessertsById.get(d.parent_dessert_id);
    if (!parent) return '';

    const pIng = asList(parent.ingredients);
    const cIng = asList(d.ingredients);
    const pNorm = new Set(
      pIng.map(function (s) {
        return s.toLowerCase().trim();
      })
    );
    const cNorm = new Set(
      cIng.map(function (s) {
        return s.toLowerCase().trim();
      })
    );

    const removed = pIng.filter(function (s) {
      return !cNorm.has(s.toLowerCase().trim());
    });
    const added = cIng.filter(function (s) {
      return !pNorm.has(s.toLowerCase().trim());
    });

    const pServe = asList(parent.presentation_standards && parent.presentation_standards.crockery)
      .concat(asList(parent.presentation_standards && parent.presentation_standards.mep))
      .concat(asList(parent.presentation_standards && parent.presentation_standards.packaging));
    const cServe = asList(d.presentation_standards && d.presentation_standards.crockery)
      .concat(asList(d.presentation_standards && d.presentation_standards.mep))
      .concat(asList(d.presentation_standards && d.presentation_standards.packaging));

    return (
      '<details class="variant-diff">' +
      '<summary>Compare differences from ' +
      esc(parent.name) +
      ' (' +
      esc(parent.id) +
      ')</summary>' +
      '<div class="variant-diff-grid">' +
      '<div>' +
      '<p class="diff-col-title">In ' +
      esc(parent.id) +
      ' only</p>' +
      (removed.length
        ? '<ul class="diff-list">' +
          removed
            .map(function (line) {
              return '<li class="diff-removed">− ' + esc(line) + '</li>';
            })
            .join('') +
          '</ul>'
        : '<p class="meta-line" style="margin:0;">None</p>') +
      (pServe.join(', ') !== cServe.join(', ')
        ? '<p class="meta-line" style="margin:var(--sp-2) 0 0;">Serveware: ' +
          (pServe.length ? esc(pServe.join(', ')) : NOT_SPECIFIED) +
          '</p>'
        : '') +
      '</div>' +
      '<div>' +
      '<p class="diff-col-title">In ' +
      esc(d.id) +
      ' (this spec)</p>' +
      (added.length
        ? '<ul class="diff-list">' +
          added
            .map(function (line) {
              return '<li class="diff-added">+ ' + esc(line) + '</li>';
            })
            .join('') +
          '</ul>'
        : '<p class="meta-line" style="margin:0;">Same ingredient lines</p>') +
      (pServe.join(', ') !== cServe.join(', ')
        ? '<p class="meta-line" style="margin:var(--sp-2) 0 0;">Serveware / pack: ' +
          (cServe.length ? esc(cServe.join(', ')) : NOT_SPECIFIED) +
          '</p>'
        : '') +
      '</div>' +
      '</div>' +
      '</details>'
    );
  }

  /** 2. Header */
  function renderDessertHeader(d) {
    const oi = d.official_information || {};
    const parent = d.parent_dessert_id ? state.dessertsById.get(d.parent_dessert_id) : null;
    const children = state.variantsByParent.get(d.id) || [];

    let lineageHtml = '';
    if (parent || children.length > 0) {
      const parts = [];
      if (parent) {
        parts.push(
          'Variant of <a href="#/dessert/' +
            esc(parent.id) +
            '">' +
            esc(parent.name) +
            ' (' +
            esc(parent.id) +
            ')</a>'
        );
      }
      if (children.length > 0) {
        parts.push(
          'Related specs: ' +
            children
              .map(function (c) {
                return '<a href="#/dessert/' + esc(c.id) + '">' + esc(c.name) + ' (' + esc(c.id) + ')</a>';
              })
              .join(', ')
        );
      }
      lineageHtml = '<p class="lineage-line">' + parts.join(' · ') + '</p>';
    }

    return (
      '<header id="sec-overview" class="detail-header">' +
      '<h1 class="page-title">' +
      esc(d.name) +
      '</h1>' +
      '<div class="detail-meta">' +
      '<span>' +
      esc(d.id) +
      '</span>' +
      '<span>' +
      esc(formatRecordType(d.record_type)) +
      '</span>' +
      '<span>' +
      esc(d.menu_section) +
      '</span>' +
      '</div>' +
      '<div class="detail-meta">' +
      '<span>Sheet title: ' +
      (oi.sheet_title ? esc(oi.sheet_title) : renderMissing()) +
      '</span>' +
      '<span>Sheet date: ' +
      (oi.sheet_date ? esc(oi.sheet_date) : renderMissing()) +
      '</span>' +
      '</div>' +
      lineageHtml +
      renderVariantDiff(d) +
      '</header>'
    );
  }

  /** 3. Description */
  function renderDescription(d) {
    return (
      '<section class="detail-section prose">' +
      '<h2 class="section-heading">Description</h2>' +
      (d.description
        ? '<p style="margin:0;">' +
          esc(d.description) +
          '</p>' +
          (d.description_source
            ? '<p class="meta-line" style="margin:var(--sp-2) 0 0;">' +
              esc(d.description_source.menu) +
              ' — ' +
              esc(d.description_source.menu_item_name) +
              '</p>'
            : '')
        : '<p style="margin:0;">' + renderMissing() + '</p>') +
      '</section>'
    );
  }

  /** 4. Two-column Ingredients Table (clean left red-ink tick + single table footnote) */
  function renderIngredientsTableRows(recordId, lines, compRefs, redIndices) {
    const compMap = new Map();
    asList(compRefs).forEach(function (c) {
      if (c && c.ingredient_line) compMap.set(c.ingredient_line, c);
    });
    const redSet = new Set(asList(redIndices));

    return lines
      .map(function (line, idx) {
        const comp = compMap.get(line) || null;
        const isRed = redSet.has(idx);
        const unresList = getUnresolvedForLine(recordId, line);
        const noCompFound = Boolean(comp && comp.status === 'no_component_sheet_found');
        const showUnresolved = noCompFound || unresList.length > 0;

        const actionParts = [];

        if (comp && comp.component_id) {
          actionParts.push(
            '<button type="button" class="link-btn" data-open-batch="' +
              esc(comp.component_id) +
              '">' +
              '<span>See batch</span>' +
              '<span class="comp-id">' +
              esc(comp.component_id) +
              '</span>' +
              '</button>'
          );
        } else if (comp && comp.status === 'built_to_another_dessert_spec' && comp.related_dessert_id) {
          const targetDessert = state.dessertsById.get(comp.related_dessert_id);
          actionParts.push(
            '<a href="#/dessert/' +
              esc(comp.related_dessert_id) +
              '" class="text-link">See spec ' +
              esc(targetDessert ? targetDessert.id : comp.related_dessert_id) +
              '</a>'
          );
        }

        if (showUnresolved) {
          const findings = unresList
            .map(function (u) {
              return esc(u.finding);
            })
            .join(' ');
          const fallbackFinding =
            !findings && comp && comp.printed_reference
              ? 'Reference ' + esc(comp.printed_reference) + ' has no matching sheet in the source document.'
              : '';

          actionParts.push(
            '<span class="unresolved-note">' +
              '<span class="unresolved-label">' +
              Icons.svg('triangle-alert') +
              '<span>No batch sheet in the document — ask the head chef</span>' +
              '</span>' +
              (findings || fallbackFinding
                ? '<span class="unresolved-finding">' + (findings || fallbackFinding) + '</span>'
                : '') +
              '</span>'
          );
        }

        return (
          '<tr' +
          (isRed ? ' class="is-red-ink"' : '') +
          '>' +
          '<td>' +
          esc(line) +
          '</td>' +
          '<td class="ing-col-action">' +
          (actionParts.length ? actionParts.join('<div style="height:6px;"></div>') : '') +
          '</td>' +
          '</tr>'
        );
      })
      .join('');
  }

  function renderIngredients(d) {
    const oi = d.official_information || {};
    const lines = asList(d.ingredients);
    const redIndices = asList(oi.red_text_ingredient_indices);
    let variants = asList(d.variants);

    // Filter sundae variants if a specific ticket option with a matching variant name is selected
    const selOpt = getSelectedOptionIndex(d);
    if (selOpt !== 'ALL' && variants.length > 0 && d.allergens) {
      const mi = asList(d.allergens.menu_items)[selOpt];
      if (mi && mi.variant) {
        const filtered = variants.filter(function (v) {
          return v.name === mi.variant;
        });
        if (filtered.length) variants = filtered;
      }
    }

    let body = '';
    if (lines.length > 0) {
      body +=
        '<table class="spec-table">' +
        '<thead><tr><th>Ingredient</th><th class="ing-col-action">Batch / reference</th></tr></thead>' +
        '<tbody>' +
        renderIngredientsTableRows(d.id, lines, d.components, redIndices) +
        '</tbody></table>';
      if (redIndices.length > 0) {
        body +=
          '<p class="table-footnote">Rows marked in red on the left are printed in red ink on the original spec sheet.</p>';
      }
    } else {
      body += '<p style="margin:0;">' + renderMissing() + '</p>';
    }

    if (variants.length > 0) {
      variants.forEach(function (v) {
        body +=
          '<h3 class="sub-heading">' +
          (v.printed_as ? esc(v.printed_as) + ' — ' : '') +
          esc(v.name) +
          '</h3>' +
          (v.name_basis
            ? '<p class="meta-line" style="margin:0 0 var(--sp-2);">Option name note: ' + esc(v.name_basis) + '</p>'
            : '') +
          '<table class="spec-table">' +
          '<thead><tr><th>Ingredient</th><th class="ing-col-action">Batch / reference</th></tr></thead>' +
          '<tbody>' +
          renderIngredientsTableRows(d.id, asList(v.ingredients), d.components, []) +
          '</tbody></table>';
      });
    }

    return (
      '<section id="sec-ingredients" class="detail-section">' +
      '<h2 class="section-heading">Ingredients</h2>' +
      body +
      '</section>'
    );
  }

  /** 5. Method / Steps (large serif margin numerals + 1 Lucide icon + inline timer trigger) */
  function renderStepRow(stepText, numeral, recordId, recordName) {
    const cue = Icons.stepIconForText(stepText);
    const iconTone =
      cue.icon === 'flag'
        ? ' step-icon--alert'
        : cue.icon === 'flame' || cue.icon === 'sparkles'
        ? ' step-icon--accent'
        : '';

    let stepUnresolved = '';
    if (recordId && /\(see\s+(?:batch|how\s+to)\)/i.test(stepText)) {
      const matches = getUnresolvedForLine(recordId, stepText);
      if (matches.length) {
        stepUnresolved = matches
          .map(function (u) {
            return (
              '<span class="unresolved-note" style="margin-top:var(--sp-1);">' +
              '<span class="unresolved-label">' +
              Icons.svg('triangle-alert') +
              '<span>No batch sheet in the document — ask the head chef</span></span>' +
              '<span class="unresolved-finding">' +
              esc(u.finding) +
              '</span></span>'
            );
          })
          .join('');
      }
    }

    const timers = extractStepTimers(stepText);
    let timersHtml = '';
    if (timers.length > 0) {
      timersHtml =
        '<div class="step-timers-row">' +
        timers
          .map(function (tm) {
            const label = (recordName || recordId || 'Step') + ' — ' + tm.phrase;
            return (
              '<button type="button" class="step-timer-btn" data-start-timer="' +
              tm.seconds +
              '" data-timer-label="' +
              esc(label) +
              '">' +
              Icons.svg('timer') +
              '<span>Start ' +
              esc(formatDurationClock(tm.seconds)) +
              (tm.hasRange ? ' (' + esc(tm.phrase) + ')' : ' timer') +
              '</span></button>'
            );
          })
          .join('') +
        '</div>';
    }

    return (
      '<li class="method-step">' +
      '<span class="step-num">' +
      esc(numeral) +
      '</span>' +
      '<span class="step-icon' +
      iconTone +
      '" title="' +
      esc(cue.label) +
      '">' +
      Icons.svg(cue.icon) +
      '</span>' +
      '<div class="step-body-wrap">' +
      '<p class="step-body">' +
      esc(stepText) +
      '</p>' +
      stepUnresolved +
      timersHtml +
      '</div>' +
      '</li>'
    );
  }

  function renderSteps(d) {
    const pl = d.plating_instructions || null;
    const ps = d.presentation_standards || null;
    const oi = d.official_information || {};

    const mustDoLines = asList(ps && ps.must_do).concat(asList(oi.red_instructions));
    const uniqueMustDo = Array.from(new Set(mustDoLines));

    const methods = pl ? asList(pl.method) : [];
    const captions = pl ? asList(pl.step_by_step_captions) : [];

    const existingBlob = methods
      .map(function (m) {
        return m.text;
      })
      .concat(captions)
      .concat(uniqueMustDo)
      .join('\n')
      .toLowerCase();

    const extraServiceLines = asList(d.cooking_instructions)
      .concat(asList(d.special_service_instructions))
      .filter(function (line) {
        return line && !existingBlob.includes(String(line).toLowerCase());
      });
    const uniqueExtraLines = Array.from(new Set(extraServiceLines));

    let body = '';

    if (uniqueMustDo.length > 0) {
      body +=
        '<div class="must-do-block">' +
        '<div class="must-do-title">Must do</div>' +
        '<ul class="must-do-list">' +
        uniqueMustDo
          .map(function (line) {
            return '<li>' + esc(line) + '</li>';
          })
          .join('') +
        '</ul></div>';
    }

    if (methods.length > 0) {
      body +=
        '<ol class="method-steps">' +
        methods
          .map(function (m, i) {
            const num = m.unnumbered_on_sheet ? '—' : String(m.step != null ? m.step : i + 1);
            return renderStepRow(m.text, num, d.id, d.name);
          })
          .join('') +
        '</ol>';
    } else if (uniqueExtraLines.length > 0) {
      body +=
        '<ol class="method-steps">' +
        uniqueExtraLines
          .map(function (line, i) {
            return renderStepRow(line, String(i + 1), d.id, d.name);
          })
          .join('') +
        '</ol>';
    } else if (captions.length === 0) {
      body += '<p style="margin:0;">' + renderMissing() + '</p>';
    }

    if (methods.length > 0 && uniqueExtraLines.length > 0) {
      body +=
        '<h3 class="sub-heading">Service notes on sheet</h3>' +
        '<ol class="method-steps">' +
        uniqueExtraLines
          .map(function (line) {
            return renderStepRow(line, '—', d.id, d.name);
          })
          .join('') +
        '</ol>';
    }

    if (captions.length > 0) {
      body +=
        '<h3 class="sub-heading">Step-by-step photo captions</h3>' +
        '<ol class="method-steps">' +
        captions
          .map(function (cap, i) {
            return renderStepRow(cap, String(i + 1), d.id, d.name);
          })
          .join('') +
        '</ol>';
    }

    return (
      '<section id="sec-method" class="detail-section"><h2 class="section-heading">Method</h2>' +
      body +
      '</section>'
    );
  }

  /** 6. The look (definition list) */
  function renderDlRow(term, ddHtml) {
    return '<div class="spec-dl-row"><dt>' + esc(term) + '</dt><dd>' + ddHtml + '</dd></div>';
  }

  function renderStringListOrMissing(items) {
    const arr = asList(items);
    if (!arr.length) return renderMissing();
    if (arr.length === 1) return esc(arr[0]);
    return (
      '<ul class="plain-list">' +
      arr
        .map(function (x) {
          return '<li>' + esc(x) + '</li>';
        })
        .join('') +
      '</ul>'
    );
  }

  function renderLook(d) {
    const ps = d.presentation_standards || {};
    const di = d.dietary_information || {};
    const selOpt = getSelectedOptionIndex(d);

    let garnishHtml = renderMissing();
    if (d.garnishes) {
      const blocks = [];
      if (d.garnishes.official_garnish_guide) {
        const gg = d.garnishes.official_garnish_guide;
        blocks.push(
          '<div>Garnish Guide (' +
            esc(gg.entry || 'entry') +
            '): ' +
            esc(asList(gg.garnishes).join(', ')) +
            (gg.note ? '<div class="meta-line" style="margin-top:2px;">' + esc(gg.note) + '</div>' : '') +
            '</div>'
        );
      }
      const specSentences = asList(d.garnishes.garnish_sentences_from_spec);
      if (specSentences.length) {
        blocks.push(renderStringListOrMissing(specSentences));
      }
      if (blocks.length) garnishHtml = blocks.join('<div style="height:6px;"></div>');
    }

    let photoObsHtml = renderMissing();
    const obs = asList(ps.photo_observations);
    if (obs.length) {
      photoObsHtml =
        renderStringListOrMissing(obs) +
        (ps.photo_observation_note
          ? '<div class="meta-line" style="margin-top:4px;">' + esc(ps.photo_observation_note) + '</div>'
          : '');
    }

    let energyHtml = renderMissing();
    if (selOpt !== 'ALL' && d.allergens && asList(d.allergens.menu_items)[selOpt]) {
      const mi = d.allergens.menu_items[selOpt];
      energyHtml =
        mi.energy_kcal != null
          ? '<span class="tabular">' + esc(mi.energy_kcal) + ' kcal</span> (' + esc(mi.menu_item_name) + ')'
          : renderMissing();
    } else if (di.energy_kcal_per_portion != null) {
      energyHtml = '<span class="tabular">' + esc(di.energy_kcal_per_portion) + ' kcal</span>';
    } else if (di.energy_varies_by_menu_item) {
      energyHtml = 'Varies by option (select a ticket option above)';
    }

    let priceHtml = renderMissing();
    const offers = asList(state.db.menu_level_pricing_found).filter(function (o) {
      return asList(o.applies_to).includes(d.id);
    });
    if (offers.length) {
      priceHtml +=
        '<div class="meta-line" style="margin-top:2px;">Menu offer: ' +
        offers
          .map(function (o) {
            return esc(o.offer + ' (' + asList(o.prices_found).join(', ') + ')');
          })
          .join(' · ') +
        '</div>';
    }

    let rows = '';
    rows += renderDlRow('Crockery', renderStringListOrMissing(ps.crockery));
    rows += renderDlRow('MEP / cutlery', renderStringListOrMissing(ps.mep));
    if (asList(ps.packaging).length) {
      rows += renderDlRow('Packaging', renderStringListOrMissing(ps.packaging));
    }
    rows += renderDlRow('Garnishes', garnishHtml);
    rows += renderDlRow('Photo observations', photoObsHtml);
    rows += renderDlRow('Portion size', d.portion_size && d.portion_size.text ? esc(d.portion_size.text) : renderMissing());
    rows += renderDlRow('Energy', energyHtml);
    rows += renderDlRow('Serving temperature', d.serving_temperature ? esc(d.serving_temperature) : renderMissing());
    rows += renderDlRow('Storage (served dish)', d.storage_requirements ? esc(d.storage_requirements) : renderMissing());
    rows += renderDlRow('Price', priceHtml);

    return (
      '<section id="sec-look" class="detail-section">' +
      '<h2 class="section-heading">The look</h2>' +
      '<dl class="spec-dl">' +
      rows +
      '</dl>' +
      '</section>'
    );
  }

  /** 7. Final check */
  function renderFinalCheck(d) {
    const items = asList(d.quality_checklist);
    const specItems = items.filter(function (i) {
      return i.basis === 'spec';
    });
    const aiItems = items.filter(function (i) {
      return i.basis !== 'spec';
    });

    function renderCheckList(list) {
      return (
        '<ul class="checklist">' +
        list
          .map(function (item) {
            const key = d.id + ':' + item.n;
            const checked = state.checkedItems.has(key);
            return (
              '<li class="checklist-item">' +
              '<label class="checklist-label">' +
              '<input type="checkbox" data-check-key="' +
              esc(key) +
              '"' +
              (checked ? ' checked' : '') +
              '>' +
              '<span>' +
              esc(item.check) +
              '</span>' +
              '</label></li>'
            );
          })
          .join('') +
        '</ul>'
      );
    }

    let body = '';
    if (specItems.length) {
      body += renderCheckList(specItems);
    } else if (!aiItems.length) {
      body += '<p style="margin:0;">' + renderMissing() + '</p>';
    }

    if (aiItems.length) {
      body +=
        '<div class="checklist-ai-group">' +
        '<h3 class="ai-notes-heading">Suggested by AI, not on the spec</h3>' +
        renderCheckList(aiItems) +
        '</div>';
    }

    return (
      '<section id="sec-check" class="detail-section"><h2 class="section-heading">Final check</h2>' +
      body +
      '</section>'
    );
  }

  /** 8. Warnings */
  function renderWarnings(record, sectionId) {
    const hcItems = state.headChefByRecord.get(record.id) || [];
    const flags = asList(record.conflicts_and_flags);
    const missing = asList(record.missing_fields);
    const src = record.source || {};
    const alsoListed = asList(src.also_listed_on);

    let body = '';

    if (hcItems.length > 0) {
      hcItems.forEach(function (hc) {
        body +=
          '<div class="question-item">' +
          '<p class="question-title">' +
          esc(hc.id) +
          ' · ' +
          esc(hc.topic) +
          ' — ' +
          esc(hc.question) +
          '</p>' +
          '<p class="question-evidence">' +
          esc(hc.evidence) +
          '</p>' +
          '</div>';
      });
    }

    if (flags.length > 0) {
      body +=
        '<ul class="plain-list prose" style="margin-top:' +
        (hcItems.length ? 'var(--sp-4)' : '0') +
        ';">' +
        flags
          .map(function (f) {
            return '<li>' + esc(f) + '</li>';
          })
          .join('') +
        '</ul>';
    }

    if (!hcItems.length && !flags.length) {
      body += '<p class="meta-line" style="margin:0;">No conflicts or flags recorded.</p>';
    }

    if (missing.length > 0) {
      body +=
        '<p class="meta-line prose" style="margin:var(--sp-4) 0 0;">Fields not specified in source: ' +
        esc(
          missing
            .map(function (m) {
              return m.replace(/_/g, ' ');
            })
            .join(', ')
        ) +
        '.</p>';
    }

    if (src.page_reference) {
      body += '<p class="meta-line prose" style="margin:var(--sp-2) 0 0;">Source: ' + esc(src.page_reference) + '</p>';
    }

    if (alsoListed.length > 0) {
      const formattedAlso = alsoListed
        .map(function (entry) {
          if (typeof entry === 'string') return entry;
          const parts = [];
          if (entry.page != null) parts.push('Page ' + entry.page);
          if (entry.section) parts.push(entry.section);
          if (entry.menu_label) parts.push('"' + entry.menu_label + '"');
          return parts.join(' · ') + (entry.note ? ' (' + entry.note + ')' : '');
        })
        .join('; ');
      body += '<p class="meta-line prose" style="margin:var(--sp-1) 0 0;">Also listed on: ' + esc(formattedAlso) + '</p>';
    }

    return (
      '<section' +
      (sectionId ? ' id="' + esc(sectionId) + '"' : '') +
      ' class="detail-section"><h2 class="section-heading">Warnings</h2>' +
      body +
      '</section>'
    );
  }

  /** 9. Training notes (AI) */
  function renderTrainingNotes(tn, extraSummary) {
    if (!tn && !extraSummary) return '';

    const disclaimer =
      (tn && tn.disclaimer) ||
      "AI-generated training advice — NOT official Bill's instruction. Confirm every point with your head chef.";
    const summary = (tn && tn.summary) || extraSummary || '';
    const prep = tn ? asList(tn.component_preparation) : [];
    const mistakes = tn ? asList(tn.common_mistakes) : [];
    const tips = tn ? asList(tn.tips) : [];

    return (
      '<section class="detail-section">' +
      '<div class="ai-notes">' +
      '<h2 class="ai-notes-heading">Training notes, written by AI. Not part of the official spec.</h2>' +
      '<p class="ai-notes-disclaimer">' +
      esc(disclaimer) +
      '</p>' +
      '<div class="ai-notes-body">' +
      (summary ? '<p>' + esc(summary) + '</p>' : '') +
      (prep.length
        ? '<p><strong>Component prep:</strong></p><ul>' +
          prep
            .map(function (x) {
              return '<li>' + esc(x) + '</li>';
            })
            .join('') +
          '</ul>'
        : '') +
      (mistakes.length
        ? '<p><strong>Common mistakes:</strong></p><ul>' +
          mistakes
            .map(function (x) {
              return '<li>' + esc(x) + '</li>';
            })
            .join('') +
          '</ul>'
        : '') +
      (tips.length
        ? '<p><strong>Tips:</strong></p><ul>' +
          tips
            .map(function (x) {
              return '<li>' + esc(x) + '</li>';
            })
            .join('') +
          '</ul>'
        : '') +
      '</div>' +
      '</div>' +
      '</section>'
    );
  }

  /** 10. Spec sheet photos */
  function renderSpecPhotos(record, groupKey, sectionId) {
    const photos = getSpecPhotos(record);
    state.photoGroups.set(groupKey, photos);

    let body = '';
    if (photos.length === 0) {
      body = '<p class="not-specified" style="margin:0;">No spec sheet photo in source</p>';
    } else {
      body =
        '<div class="photo-stack">' +
        photos
          .map(function (ph, idx) {
            return (
              '<figure class="photo-figure">' +
              '<button type="button" class="photo-trigger" data-photo-group="' +
              esc(groupKey) +
              '" data-photo-index="' +
              idx +
              '" aria-label="View enlarged spec sheet: ' +
              esc(ph.title) +
              '">' +
              '<img src="' +
              esc(ph.src) +
              '" alt="Spec sheet — ' +
              esc(ph.title) +
              '"' +
              (idx > 0 ? ' loading="lazy"' : '') +
              '>' +
              '</button>' +
              '<figcaption class="photo-caption">' +
              '<span>' +
              esc(ph.title) +
              '</span>' +
              '<span style="display:inline-flex;align-items:center;gap:4px;">' +
              Icons.svg('zoom-in') +
              '<span>Zoom' +
              (photos.length > 1 ? ' (' + (idx + 1) + '/' + photos.length + ')' : '') +
              '</span></span>' +
              '</figcaption>' +
              '</figure>'
            );
          })
          .join('') +
        '</div>';
    }

    return (
      '<section' +
      (sectionId ? ' id="' + esc(sectionId) + '"' : '') +
      ' class="detail-section"><h2 class="section-heading">Spec sheet</h2>' +
      body +
      '</section>'
    );
  }

  // ==========================================================================
  // Page 2: Dessert Page (#/dessert/:id)
  // ==========================================================================

  function renderDessertPage(dessertId, preserveScroll) {
    const d = state.dessertsById.get(dessertId);
    if (!d) {
      renderNotFound('No dessert with ID "' + dessertId + '" exists in the database.');
      return;
    }

    const scrollY = preserveScroll ? window.scrollY : 0;
    document.title = d.name + " — Bill's Desserts";

    const all = state.db.desserts;
    const pos = all.findIndex(function (x) {
      return x.id === d.id;
    });
    const prev = pos > 0 ? all[pos - 1] : null;
    const next = pos >= 0 && pos < all.length - 1 ? all[pos + 1] : null;

    const navBar =
      '<nav class="breadcrumb-bar" aria-label="Dessert navigation">' +
      '<a href="#/" class="text-link">' +
      Icons.svg('chevron-left') +
      '<span>Desserts</span></a>' +
      '<div class="pager-links">' +
      (prev ? '<a href="#/dessert/' + esc(prev.id) + '" class="text-link">Previous</a>' : '') +
      (next ? '<a href="#/dessert/' + esc(next.id) + '" class="text-link">Next</a>' : '') +
      '</div>' +
      '</nav>';

    const jumpBar = renderJumpBar([
      { id: 'sec-overview', label: 'Overview' },
      { id: 'sec-ingredients', label: 'Ingredients' },
      { id: 'sec-method', label: 'Method' },
      { id: 'sec-look', label: 'The look' },
      { id: 'sec-check', label: 'Final check' },
      { id: 'sec-warnings', label: 'Warnings' },
      { id: 'sec-photos', label: 'Spec sheet' }
    ]);

    const html =
      navBar +
      jumpBar +
      renderOptionSwitcher(d) +
      renderAllergenBand(d) +
      '<div class="dessert-grid">' +
      '<div class="area-header">' +
      renderDessertHeader(d) +
      '</div>' +
      '<div class="area-description">' +
      renderDescription(d) +
      '</div>' +
      '<aside class="area-photos" aria-label="Specification sheet photographs">' +
      renderSpecPhotos(d, 'dessert-' + d.id, 'sec-photos') +
      '</aside>' +
      '<div class="area-body">' +
      renderIngredients(d) +
      renderSteps(d) +
      renderLook(d) +
      renderFinalCheck(d) +
      renderWarnings(d, 'sec-warnings') +
      renderTrainingNotes(d.training_notes) +
      '</div>' +
      '</div>';

    $main.innerHTML = html;
    bindContentEvents($main);
    if (preserveScroll) window.scrollTo(0, scrollY);
  }

  // ==========================================================================
  // Shared Batch Renderer — Batch Page (#/batch/:id) and Drawer
  // ==========================================================================

  function renderBatch(c, scopePrefix) {
    const isPage = scopePrefix === 'page';
    const kindLabel = c.kind === 'how_to' ? 'How-to sheet' : 'Batch sheet';
    const mustDo = asList(c.must_do);
    const steps = asList(c.preparation_steps);
    const notes = asList(c.notes);
    const captions = asList(c.step_by_step_captions);
    const usedBy = asList(c.used_by_desserts);
    const usedBySweets = asList(c.used_by_sweet_items_not_desserts);

    let html = '';

    // 1. Name & kind
    html +=
      '<header class="detail-header">' +
      '<h1 class="page-title" style="font-size:var(--text-2xl);">' +
      esc(c.name) +
      '</h1>' +
      '<div class="detail-meta">' +
      '<span>' +
      esc(c.id) +
      '</span>' +
      '<span>' +
      esc(kindLabel) +
      '</span>' +
      '<span>' +
      esc(c.spec_title) +
      '</span>' +
      '<span>Sheet date: ' +
      (c.sheet_date ? esc(c.sheet_date) : renderMissing()) +
      '</span>' +
      '</div>' +
      '</header>';

    // 2. MUST DO
    if (mustDo.length > 0) {
      html +=
        '<div class="must-do-block">' +
        '<div class="must-do-title">Must do</div>' +
        '<ul class="must-do-list">' +
        mustDo
          .map(function (line) {
            return '<li>' + esc(line) + '</li>';
          })
          .join('') +
        '</ul></div>';
    }

    // 3. Ingredients
    let ingBody = '';
    if (c.ingredient_table && Array.isArray(c.ingredient_table.columns)) {
      const cols = c.ingredient_table.columns;
      const selectedCol = state.scaleColumnByComp.has(c.id) ? state.scaleColumnByComp.get(c.id) : 0;

      ingBody +=
        '<div class="scale-toggles" role="group" aria-label="Batch size columns">' +
        cols
          .map(function (col, idx) {
            return (
              '<button type="button" class="scale-btn' +
              (idx === selectedCol ? ' is-active' : '') +
              '" data-scale-comp="' +
              esc(c.id) +
              '" data-scale-col="' +
              idx +
              '">' +
              esc(col) +
              '</button>'
            );
          })
          .join('') +
        '</div>';

      let prevGroup = null;
      const tRows = asList(c.ingredient_table.rows)
        .map(function (row) {
          let rHtml = '';
          if (row.group && row.group !== prevGroup) {
            prevGroup = row.group;
            rHtml +=
              '<tr class="table-group-head"><td colspan="' +
              (cols.length + 1) +
              '">' +
              esc(row.group) +
              '</td></tr>';
          }
          rHtml +=
            '<tr><td>' +
            esc(row.item) +
            '</td>' +
            asList(row.quantities)
              .map(function (q, qi) {
                return '<td class="' + (qi === selectedCol ? 'is-col-selected' : '') + '">' + esc(q) + '</td>';
              })
              .join('') +
            '</tr>';
          return rHtml;
        })
        .join('');

      ingBody +=
        '<div class="table-scroll"><table class="spec-table" data-scale-table="' +
        esc(c.id) +
        '">' +
        '<thead><tr><th>Ingredient</th>' +
        cols
          .map(function (col, ci) {
            return '<th class="' + (ci === selectedCol ? 'is-col-selected' : '') + '">' + esc(col) + '</th>';
          })
          .join('') +
        '</tr></thead><tbody>' +
        tRows +
        '</tbody></table></div>';
    } else if (asList(c.ingredient_groups).length > 0) {
      asList(c.ingredient_groups).forEach(function (grp) {
        if (grp.name) {
          ingBody += '<h3 class="sub-heading">' + esc(grp.name) + '</h3>';
        }
        ingBody +=
          '<table class="spec-table"><thead><tr><th>Ingredient</th><th class="ing-col-action">Batch / reference</th></tr></thead><tbody>' +
          renderIngredientsTableRows(c.id, asList(grp.ingredients), c.components, []) +
          '</tbody></table>';
      });
    } else if (asList(c.ingredients).length > 0) {
      ingBody +=
        '<table class="spec-table"><thead><tr><th>Ingredient</th><th class="ing-col-action">Batch / reference</th></tr></thead><tbody>' +
        renderIngredientsTableRows(c.id, c.ingredients, c.components, []) +
        '</tbody></table>';
    } else {
      ingBody += '<p style="margin:0;">' + renderMissing() + '</p>';
    }

    html +=
      '<section' +
      (isPage ? ' id="bsec-ingredients"' : '') +
      ' class="detail-section"><h2 class="section-heading">Ingredients</h2>' +
      ingBody +
      '</section>';

    // 4. Method
    let methodBody = '';
    if (steps.length > 0) {
      methodBody +=
        '<ol class="method-steps">' +
        steps
          .map(function (s, i) {
            return renderStepRow(s, String(i + 1), c.id, c.name);
          })
          .join('') +
        '</ol>';
    } else {
      methodBody += '<p style="margin:0;">' + renderMissing() + '</p>';
    }

    if (notes.length > 0) {
      methodBody +=
        '<h3 class="sub-heading">Notes printed on sheet</h3>' +
        '<ul class="plain-list prose">' +
        notes
          .map(function (n) {
            return '<li>' + esc(n) + '</li>';
          })
          .join('') +
        '</ul>';
    }

    if (captions.length > 0) {
      methodBody +=
        '<h3 class="sub-heading">Photo captions</h3>' +
        '<ol class="method-steps">' +
        captions
          .map(function (cap, i) {
            return renderStepRow(cap, String(i + 1), c.id, c.name);
          })
          .join('') +
        '</ol>';
    }

    html +=
      '<section' +
      (isPage ? ' id="bsec-method"' : '') +
      ' class="detail-section"><h2 class="section-heading">Method</h2>' +
      methodBody +
      '</section>';

    // 5. Yield, Storage, Allergen note
    let metaDl = '';
    metaDl += renderDlRow('Must do', mustDo.length ? renderStringListOrMissing(mustDo) : renderMissing());
    metaDl += renderDlRow('Yield', c.yield ? esc(c.yield) : renderMissing());
    metaDl += renderDlRow('Storage', renderStringListOrMissing(c.storage_requirements));
    metaDl += renderDlRow('Serving temperature', c.serving_temperature ? esc(c.serving_temperature) : renderMissing());
    metaDl += renderDlRow('Allergens', c.allergen_note ? esc(c.allergen_note) : renderMissing());
    if (asList(c.crockery).length) {
      metaDl += renderDlRow('Crockery / equipment', renderStringListOrMissing(c.crockery));
    }

    html +=
      '<section' +
      (isPage ? ' id="bsec-storage"' : '') +
      ' class="detail-section">' +
      '<h2 class="section-heading">Yield and storage</h2>' +
      '<dl class="spec-dl">' +
      metaDl +
      '</dl>' +
      '</section>';

    // 6. Spec photo
    html += renderSpecPhotos(c, scopePrefix + '-' + c.id, isPage ? 'bsec-photos' : null);

    // 7. Used in
    let usedBody = '';
    if (usedBy.length === 0) {
      usedBody = '<p class="meta-line" style="margin:0;">No dessert spec refers to this sheet.</p>';
    } else {
      usedBody =
        '<ul class="plain-list">' +
        usedBy
          .map(function (did) {
            const target = state.dessertsById.get(did);
            return (
              '<li><a href="#/dessert/' +
              esc(did) +
              '">' +
              esc(target ? target.name : did) +
              '</a> <span class="meta-line">(' +
              esc(did) +
              ')</span></li>'
            );
          })
          .join('') +
        '</ul>';
    }
    if (usedBySweets.length > 0) {
      usedBody +=
        '<p class="meta-line" style="margin:var(--sp-2) 0 0;">Also used in appendix sweet items: ' +
        esc(usedBySweets.join(', ')) +
        '</p>';
    }

    html +=
      '<section' +
      (isPage ? ' id="bsec-used"' : '') +
      ' class="detail-section"><h2 class="section-heading">Used in</h2>' +
      usedBody +
      '</section>';

    // 8. Warnings
    if (
      (state.headChefByRecord.get(c.id) && state.headChefByRecord.get(c.id).length) ||
      asList(c.conflicts_and_flags).length
    ) {
      html += renderWarnings(c);
    }

    // 9. AI summary & training notes
    html += renderTrainingNotes(c.training_notes, c.description);

    return html;
  }

  // ==========================================================================
  // Page 3: Batch Page (#/batch/:id) & Batches Index (#/batches)
  // ==========================================================================

  function renderBatchPage(compId) {
    const c = state.componentsById.get(compId);
    if (!c) {
      renderNotFound('No batch or how-to sheet with ID "' + compId + '" exists in the database.');
      return;
    }

    document.title = c.name + " — Bill's Batch Sheet";

    const list = state.db.components;
    const idx = list.findIndex(function (x) {
      return x.id === c.id;
    });
    const prev = idx > 0 ? list[idx - 1] : null;
    const next = idx >= 0 && idx < list.length - 1 ? list[idx + 1] : null;

    const navBar =
      '<nav class="breadcrumb-bar" aria-label="Batch navigation">' +
      '<a href="#/batches" class="text-link">' +
      Icons.svg('chevron-left') +
      '<span>Batches</span></a>' +
      '<div class="pager-links">' +
      (prev ? '<a href="#/batch/' + esc(prev.id) + '" class="text-link">Previous</a>' : '') +
      (next ? '<a href="#/batch/' + esc(next.id) + '" class="text-link">Next</a>' : '') +
      '</div>' +
      '</nav>';

    const jumpBar = renderJumpBar([
      { id: 'bsec-ingredients', label: 'Ingredients' },
      { id: 'bsec-method', label: 'Method' },
      { id: 'bsec-storage', label: 'Yield & storage' },
      { id: 'bsec-photos', label: 'Spec sheet' },
      { id: 'bsec-used', label: 'Used in' }
    ]);

    $main.innerHTML = navBar + jumpBar + renderBatch(c, 'page');
    bindContentEvents($main);
  }

  function renderBatchesIndexPage() {
    document.title = "Batches & How-To — Bill's Desserts";
    const bf = state.batchFilters;

    const html =
      '<div class="library-header">' +
      '<div class="library-header-row">' +
      '<h1 class="page-title">Batch and how-to sheets</h1>' +
      '<span class="meta-line" id="batches-count"></span>' +
      '</div>' +
      '</div>' +
      '<div class="search-controls" style="max-width:var(--measure);">' +
      '<div class="search-field">' +
      '<span class="search-field-icon">' +
      Icons.svg('search') +
      '</span>' +
      '<input id="batches-search" class="search-input" type="search" placeholder="Search batch name, ID or ingredient" value="' +
      esc(bf.query) +
      '" aria-label="Search batch sheets">' +
      '<span id="batches-kbd-hint" class="search-kbd-hint"' +
      (bf.query ? ' hidden' : '') +
      '>/</span>' +
      '</div>' +
      '<div class="scale-toggles" role="group" aria-label="Filter by sheet kind">' +
      '<button type="button" class="scale-btn' +
      (bf.kind === 'ALL' ? ' is-active' : '') +
      '" data-batch-kind="ALL">All (37)</button>' +
      '<button type="button" class="scale-btn' +
      (bf.kind === 'batch' ? ' is-active' : '') +
      '" data-batch-kind="batch">Batch (28)</button>' +
      '<button type="button" class="scale-btn' +
      (bf.kind === 'how_to' ? ' is-active' : '') +
      '" data-batch-kind="how_to">How-to (9)</button>' +
      '</div>' +
      '</div>' +
      '<div id="batches-list-wrap" aria-live="polite"></div>';

    $main.innerHTML = html;

    const $s = document.getElementById('batches-search');
    if ($s) {
      $s.addEventListener('input', function () {
        state.batchFilters.query = $s.value;
        const $kh = document.getElementById('batches-kbd-hint');
        if ($kh) $kh.hidden = Boolean($s.value);
        refreshBatchesIndex();
      });
      bindSearchListKeyboardNav($s, 'batches-list-wrap');
    }

    $main.querySelectorAll('[data-batch-kind]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.batchFilters.kind = btn.getAttribute('data-batch-kind');
        $main.querySelectorAll('[data-batch-kind]').forEach(function (b) {
          b.classList.toggle('is-active', b === btn);
        });
        refreshBatchesIndex();
      });
    });

    refreshBatchesIndex();
  }

  function refreshBatchesIndex() {
    const bf = state.batchFilters;
    const terms = bf.query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const all = asList(state.db.components);
    state.kbdSelectedIndex = -1;

    const filtered = all.filter(function (c) {
      if (bf.kind !== 'ALL' && c.kind !== bf.kind) return false;
      if (terms.length) {
        const blob = [c.id, c.name, c.spec_title, asList(c.ingredients).join(' ')].join(' ').toLowerCase();
        return terms.every(function (t) {
          return blob.includes(t);
        });
      }
      return true;
    });

    const $count = document.getElementById('batches-count');
    const $wrap = document.getElementById('batches-list-wrap');
    if ($count) $count.textContent = filtered.length + ' of ' + all.length;
    if (!$wrap) return;

    if (filtered.length === 0) {
      $wrap.innerHTML = '<p class="meta-line">No batch sheets match your search.</p>';
      return;
    }

    $wrap.innerHTML =
      '<ul class="record-list">' +
      filtered
        .map(function (c) {
          const usedCount = asList(c.used_by_desserts).length;
          const kindTxt = c.kind === 'how_to' ? 'How-to' : 'Batch';
          const mustTxt = asList(c.must_do).length ? ' · Must do: ' + c.must_do[0] : '';
          return (
            '<li class="record-row">' +
            '<a href="#/batch/' +
            esc(c.id) +
            '" class="record-row-link">' +
            '<div class="row-top">' +
            '<span class="row-title">' +
            esc(c.name) +
            '</span>' +
            '<span class="row-meta">' +
            esc(c.id) +
            '</span>' +
            '</div>' +
            '<div class="row-meta">' +
            esc(kindTxt) +
            ' · ' +
            (usedCount
              ? 'Used in ' + usedCount + (usedCount === 1 ? ' dessert' : ' desserts')
              : 'No dessert spec refers to this sheet') +
            (c.yield ? ' · Yield: ' + esc(c.yield) : '') +
            esc(mustTxt) +
            '</div>' +
            '</a>' +
            '</li>'
          );
        })
        .join('') +
      '</ul>';
  }

  // ==========================================================================
  // Page 4: Questions (#/questions)
  // ==========================================================================

  function renderRecordRefLink(recId) {
    if (state.dessertsById.has(recId)) {
      const d = state.dessertsById.get(recId);
      return '<a href="#/dessert/' + esc(recId) + '">' + esc(d.name) + ' (' + esc(recId) + ')</a>';
    }
    if (state.componentsById.has(recId)) {
      const c = state.componentsById.get(recId);
      return '<a href="#/batch/' + esc(recId) + '">' + esc(c.name) + ' (' + esc(recId) + ')</a>';
    }
    return '<span>' + esc(recId) + '</span>';
  }

  function renderQuestionsPage() {
    document.title = "Head-Chef Questions — Bill's Desserts";
    const hcList = asList(state.db.needs_head_chef_confirmation);
    const unresList = asList(state.db.unresolved_references);

    const hcHtml = hcList
      .map(function (hc) {
        return (
          '<div class="question-item">' +
          '<p class="question-title">' +
          esc(hc.id) +
          ' · ' +
          esc(hc.topic) +
          ' — ' +
          esc(hc.question) +
          '</p>' +
          '<p class="question-evidence">' +
          esc(hc.evidence) +
          '</p>' +
          '<div class="inline-links">' +
          asList(hc.records).map(renderRecordRefLink).join('') +
          '</div>' +
          '</div>'
        );
      })
      .join('');

    const unresHtml = unresList
      .map(function (u) {
        return (
          '<div class="question-item">' +
          '<p class="question-title">' +
          esc(u.reference) +
          '</p>' +
          '<p class="question-evidence">' +
          esc(u.finding) +
          (u.action ? ' Action: ' + esc(u.action) : '') +
          '</p>' +
          '<div class="inline-links">' +
          asList(u.used_on).map(renderRecordRefLink).join('') +
          '</div>' +
          '</div>'
        );
      })
      .join('');

    $main.innerHTML =
      '<div class="library-header">' +
      '<h1 class="page-title">Questions for the head chef</h1>' +
      '<p class="meta-line" style="margin:var(--sp-2) 0 0;">Items left unconfirmed or missing in the source document. Nothing has been guessed.</p>' +
      '</div>' +
      '<section style="margin-bottom:var(--sp-12);">' +
      '<h2 class="section-heading">Open confirmations (' +
      hcList.length +
      ')</h2>' +
      hcHtml +
      '</section>' +
      '<section class="detail-section">' +
      '<h2 class="section-heading">Unresolved batch and spec references (' +
      unresList.length +
      ')</h2>' +
      unresHtml +
      '</section>';
  }

  // ==========================================================================
  // Page 5: Training (#/training) — 20-Question Assessment + 14-Term Sheet Glossary
  // ==========================================================================

  function ensureQuizPaperLoaded() {
    if (state.quizPaper) return Promise.resolve(state.quizPaper);
    return fetch(QUIZ_QUESTIONS_URL, { cache: 'no-cache' })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (paper) {
        state.quizPaper = paper;
        return paper;
      });
  }

  function ensureQuizKeyLoaded() {
    if (state.quizKeyByN) return Promise.resolve(state.quizKeyByN);
    return fetch(QUIZ_ANSWERS_URL, { cache: 'no-cache' })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (keyDoc) {
        const map = new Map();
        asList(keyDoc.answers).forEach(function (a) {
          map.set(a.n, a);
        });
        state.quizKeyByN = map;
        return map;
      });
  }

  function getOrInitQuizResp(n) {
    if (!state.quizResponses.has(n)) {
      state.quizResponses.set(n, {
        mc: null,
        tf: {},
        text: '',
        selfScore: null,
        revealed: false
      });
    }
    return state.quizResponses.get(n);
  }

  function computeQuestionScore(q, resp, ans) {
    if (!ans || !resp) return null;
    if (q.type === 'multiple_choice') {
      if (!resp.mc) return 0;
      return resp.mc === ans.correct_letter ? q.marks : 0;
    }
    if (q.type === 'true_false') {
      const statements = asList(ans.true_false);
      if (!statements.length) return 0;
      let correctCount = 0;
      statements.forEach(function (st) {
        if (resp.tf[st.n] === st.true) correctCount += 1;
      });
      // 4 statements for 2 marks -> 0.5 mark per statement
      return (correctCount / statements.length) * q.marks;
    }
    if (q.type === 'short_answer') {
      return resp.selfScore != null ? resp.selfScore : null;
    }
    return null;
  }

  function renderTrainingPage() {
    document.title = "Training & Glossary — Bill's Desserts";

    if (state.trainingTab === 'glossary') {
      renderTrainingShell(renderGlossaryBodyHtml());
      bindTrainingShellEvents();
      return;
    }

    renderTrainingShell('<p class="loading-line">Loading new starter assessment…</p>');
    bindTrainingShellEvents();

    ensureQuizPaperLoaded()
      .then(function (paper) {
        if (getRoute().page !== 'training' || state.trainingTab !== 'quiz') return;
        renderTrainingShell(renderQuizBodyHtml(paper));
        bindTrainingShellEvents();
        bindQuizEvents();
      })
      .catch(function (err) {
        $main.innerHTML =
          '<div class="prose"><h1 class="page-title">Training</h1><p class="meta-line">Could not load assessment questions (' +
          esc(err.message) +
          ').</p></div>';
      });
  }

  function renderTrainingShell(innerHtml) {
    const tab = state.trainingTab;
    const glossaryCount = asList(state.db.glossary).length;

    $main.innerHTML =
      '<div class="library-header">' +
      '<div class="library-header-row">' +
      '<h1 class="page-title">Training and glossary</h1>' +
      '<div class="scale-toggles" style="margin-bottom:0;" role="tablist">' +
      '<button type="button" class="scale-btn' +
      (tab === 'quiz' ? ' is-active' : '') +
      '" data-training-tab="quiz" role="tab" aria-selected="' +
      (tab === 'quiz' ? 'true' : 'false') +
      '">New starter assessment (20)</button>' +
      '<button type="button" class="scale-btn' +
      (tab === 'glossary' ? ' is-active' : '') +
      '" data-training-tab="glossary" role="tab" aria-selected="' +
      (tab === 'glossary' ? 'true' : 'false') +
      '">Sheet glossary (' +
      glossaryCount +
      ')</button>' +
      '</div>' +
      '</div>' +
      '</div>' +
      innerHtml;
  }

  function renderGlossaryBodyHtml() {
    const items = asList(state.db.glossary);
    return (
      '<section>' +
      '<p class="meta-line prose" style="margin:0 0 var(--sp-6);">Vocabulary and abbreviations used across Bill\'s dessert and batch spec sheets.</p>' +
      '<dl class="spec-dl">' +
      items
        .map(function (g) {
          return renderDlRow(g.term, linkifyRecordIds(g.meaning));
        })
        .join('') +
      '</dl>' +
      '</section>'
    );
  }

  function renderQuizFeedbackHtml(q, resp, ans) {
    if (!ans || (!resp.revealed && !state.quizMarkAllRevealed)) return '';

    const score = computeQuestionScore(q, resp, ans);
    const isFullMarks = score === q.marks;
    let body = '';

    if (q.type === 'multiple_choice') {
      body +=
        '<p style="margin:0 0 var(--sp-1);"><strong>' +
        (resp.mc === ans.correct_letter
          ? 'Correct (' + q.marks + ' / ' + q.marks + ' marks)'
          : 'Correct option: ' + esc(ans.correct_letter) + ' (0 / ' + q.marks + ' marks)') +
        '</strong></p>';
    } else if (q.type === 'true_false') {
      body +=
        '<p style="margin:0 0 var(--sp-2);"><strong>Score: ' +
        (score != null ? score : 0) +
        ' / ' +
        q.marks +
        ' marks</strong></p>' +
        '<ul class="plain-list">' +
        asList(ans.true_false)
          .map(function (st) {
            return (
              '<li>Statement ' +
              esc(st.n) +
              ': <strong>' +
              (st.true ? 'True' : 'False') +
              '</strong> — ' +
              linkifyRecordIds(st.source) +
              '</li>'
            );
          })
          .join('') +
        '</ul>';
    } else if (q.type === 'short_answer') {
      body +=
        '<div style="margin-bottom:var(--sp-2);">' +
        '<span class="meta-line" style="display:block;margin-bottom:var(--sp-1);">Self-mark against model answer:</span>' +
        '<div class="scale-toggles" style="margin-bottom:var(--sp-2);">' +
        [0, 1, 2]
          .map(function (pts) {
            return (
              '<button type="button" class="scale-btn' +
              (resp.selfScore === pts ? ' is-active' : '') +
              '" data-self-score-q="' +
              q.n +
              '" data-self-score-pts="' +
              pts +
              '">' +
              pts +
              (pts === 1 ? ' mark' : ' marks') +
              '</button>'
            );
          })
          .join('') +
        '</div></div>';
    }

    asList(ans.model_answer).forEach(function (p) {
      body += '<p style="margin:0 0 var(--sp-2);">' + formatAssessmentText(p) + '</p>';
    });
    asList(ans.source).forEach(function (s) {
      body += '<p class="meta-line" style="margin:0;">Source: ' + formatAssessmentText(s) + '</p>';
    });

    return (
      '<div class="quiz-feedback' +
      (isFullMarks ? ' quiz-feedback--correct' : '') +
      '">' +
      body +
      '</div>'
    );
  }

  function renderQuizBodyHtml(paper) {
    const sectionsByCode = new Map();
    asList(paper.sections).forEach(function (s) {
      sectionsByCode.set(s.code, s.title);
    });

    let totalScored = 0;
    let ungradedShort = 0;
    if (state.quizKeyByN) {
      asList(paper.questions).forEach(function (q) {
        const resp = getOrInitQuizResp(q.n);
        const ans = state.quizKeyByN.get(q.n);
        if (!resp.revealed && !state.quizMarkAllRevealed) return;
        const sc = computeQuestionScore(q, resp, ans);
        if (sc == null) ungradedShort += 1;
        else totalScored += sc;
      });
    }

    const passInfo = paper.suggested_pass_mark;
    let html =
      '<div class="quiz-score-bar">' +
      '<div>' +
      '<strong>' +
      (state.quizKeyByN
        ? 'Current score: ' + totalScored + ' / ' + paper.total_marks + ' marks'
        : paper.questions.length + ' questions · ' + paper.total_marks + ' marks total') +
      '</strong>' +
      (state.quizKeyByN && ungradedShort > 0
        ? '<div class="meta-line">' +
          ungradedShort +
          ' revealed short-answer ' +
          (ungradedShort === 1 ? 'question needs' : 'questions need') +
          ' self-marking below.</div>'
        : '') +
      (passInfo
        ? '<div class="meta-line">Suggested pass mark: ' +
          esc(passInfo.marks) +
          ' / ' +
          esc(paper.total_marks) +
          ' (' +
          esc(passInfo.basis) +
          ')</div>'
        : '') +
      '</div>' +
      '<div style="display:flex;gap:var(--sp-3);align-items:center;">' +
      '<button type="button" id="quiz-mark-all" class="btn-control btn-control--accent">Check all answers</button>' +
      '<button type="button" id="quiz-reset" class="text-link">Reset</button>' +
      '</div>' +
      '</div>';

    let lastSection = null;
    asList(paper.questions).forEach(function (q) {
      if (q.section !== lastSection) {
        lastSection = q.section;
        html +=
          '<h2 class="section-heading" style="margin-top:var(--sp-8);">Section ' +
          esc(q.section) +
          ' — ' +
          esc(sectionsByCode.get(q.section) || '') +
          '</h2>';
      }

      const resp = getOrInitQuizResp(q.n);
      const ans = state.quizKeyByN ? state.quizKeyByN.get(q.n) : null;

      let controlsHtml = '';
      if (q.type === 'multiple_choice') {
        controlsHtml =
          '<ul class="check-list">' +
          asList(q.options)
            .map(function (opt) {
              const checked = resp.mc === opt.letter;
              return (
                '<li><label class="check-option">' +
                '<input type="radio" name="q-mc-' +
                q.n +
                '" data-mc-q="' +
                q.n +
                '" value="' +
                esc(opt.letter) +
                '"' +
                (checked ? ' checked' : '') +
                '>' +
                '<span><strong>' +
                esc(opt.letter) +
                '.</strong> ' +
                esc(opt.text) +
                '</span></label></li>'
              );
            })
            .join('') +
          '</ul>';
      } else if (q.type === 'true_false') {
        controlsHtml =
          '<div>' +
          asList(q.statements)
            .map(function (st) {
              const cur = resp.tf[st.n];
              return (
                '<div class="tf-row">' +
                '<span>' +
                esc(st.n) +
                '. ' +
                esc(st.statement) +
                '</span>' +
                '<div class="tf-choices">' +
                '<label class="check-option"><input type="radio" name="q-tf-' +
                q.n +
                '-' +
                st.n +
                '" data-tf-q="' +
                q.n +
                '" data-tf-st="' +
                st.n +
                '" value="true"' +
                (cur === true ? ' checked' : '') +
                '><span>True</span></label>' +
                '<label class="check-option"><input type="radio" name="q-tf-' +
                q.n +
                '-' +
                st.n +
                '" data-tf-q="' +
                q.n +
                '" data-tf-st="' +
                st.n +
                '" value="false"' +
                (cur === false ? ' checked' : '') +
                '><span>False</span></label>' +
                '</div></div>'
              );
            })
            .join('') +
          '</div>';
      } else {
        controlsHtml =
          '<textarea class="quiz-textarea" data-sa-q="' +
          q.n +
          '" placeholder="Write your answer before revealing the model answer…">' +
          esc(resp.text) +
          '</textarea>';
      }

      html +=
        '<article class="quiz-block">' +
        '<div class="quiz-q-head">' +
        '<strong>Question ' +
        esc(q.n) +
        '</strong>' +
        '<span class="meta-line">' +
        esc(q.marks) +
        ' marks</span>' +
        '</div>' +
        '<p style="margin:0 0 var(--sp-3);">' +
        esc(q.question) +
        '</p>' +
        controlsHtml +
        '<div style="margin-top:var(--sp-2);">' +
        '<button type="button" class="text-link" style="min-height:36px;" data-reveal-q="' +
        q.n +
        '">' +
        (resp.revealed || state.quizMarkAllRevealed ? 'Hide answer' : 'Check answer') +
        '</button>' +
        '</div>' +
        renderQuizFeedbackHtml(q, resp, ans) +
        '</article>';
    });

    return html;
  }

  function bindTrainingShellEvents() {
    $main.querySelectorAll('[data-training-tab]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.trainingTab = btn.getAttribute('data-training-tab');
        renderTrainingPage();
      });
    });
  }

  function refreshQuizPreserveScroll() {
    if (!state.quizPaper) return;
    const y = window.scrollY;
    renderTrainingShell(renderQuizBodyHtml(state.quizPaper));
    bindTrainingShellEvents();
    bindQuizEvents();
    window.scrollTo(0, y);
  }

  function bindQuizEvents() {
    $main.querySelectorAll('[data-mc-q]').forEach(function (radio) {
      radio.addEventListener('change', function () {
        const qn = parseInt(radio.getAttribute('data-mc-q'), 10);
        getOrInitQuizResp(qn).mc = radio.value;
        if (state.quizKeyByN && (getOrInitQuizResp(qn).revealed || state.quizMarkAllRevealed)) {
          refreshQuizPreserveScroll();
        }
      });
    });

    $main.querySelectorAll('[data-tf-q]').forEach(function (radio) {
      radio.addEventListener('change', function () {
        const qn = parseInt(radio.getAttribute('data-tf-q'), 10);
        const stn = parseInt(radio.getAttribute('data-tf-st'), 10);
        getOrInitQuizResp(qn).tf[stn] = radio.value === 'true';
        if (state.quizKeyByN && (getOrInitQuizResp(qn).revealed || state.quizMarkAllRevealed)) {
          refreshQuizPreserveScroll();
        }
      });
    });

    $main.querySelectorAll('[data-sa-q]').forEach(function (ta) {
      ta.addEventListener('input', function () {
        const qn = parseInt(ta.getAttribute('data-sa-q'), 10);
        getOrInitQuizResp(qn).text = ta.value;
      });
    });

    $main.querySelectorAll('[data-reveal-q]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const qn = parseInt(btn.getAttribute('data-reveal-q'), 10);
        ensureQuizKeyLoaded().then(function () {
          const resp = getOrInitQuizResp(qn);
          if (state.quizMarkAllRevealed) {
            state.quizMarkAllRevealed = false;
            asList(state.quizPaper.questions).forEach(function (q) {
              getOrInitQuizResp(q.n).revealed = q.n !== qn;
            });
          } else {
            resp.revealed = !resp.revealed;
          }
          refreshQuizPreserveScroll();
        });
      });
    });

    $main.querySelectorAll('[data-self-score-q]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const qn = parseInt(btn.getAttribute('data-self-score-q'), 10);
        const pts = parseInt(btn.getAttribute('data-self-score-pts'), 10);
        getOrInitQuizResp(qn).selfScore = pts;
        refreshQuizPreserveScroll();
      });
    });

    const $markAll = document.getElementById('quiz-mark-all');
    if ($markAll) {
      $markAll.addEventListener('click', function () {
        ensureQuizKeyLoaded().then(function () {
          state.quizMarkAllRevealed = true;
          asList(state.quizPaper.questions).forEach(function (q) {
            getOrInitQuizResp(q.n).revealed = true;
          });
          refreshQuizPreserveScroll();
        });
      });
    }

    const $reset = document.getElementById('quiz-reset');
    if ($reset) {
      $reset.addEventListener('click', function () {
        state.quizResponses.clear();
        state.quizMarkAllRevealed = false;
        refreshQuizPreserveScroll();
      });
    }
  }

  // ==========================================================================
  // Batch Drawer Behaviour
  // ==========================================================================

  function openDrawer(compId, triggerEl) {
    const c = state.componentsById.get(compId);
    if (!c) return;

    const openingFresh = $drawer.hidden;
    if (openingFresh) {
      state.drawerTriggerEl = triggerEl || document.activeElement;
      state.drawerStack = [compId];
    } else if (state.drawerStack[state.drawerStack.length - 1] !== compId) {
      state.drawerStack.push(compId);
    }

    renderDrawerView(c);

    if (openingFresh) {
      $scrim.hidden = false;
      $drawer.hidden = false;
      document.body.classList.add('is-locked');
      requestAnimationFrame(function () {
        $drawer.classList.add('is-open');
        $drawerClose.focus({ preventScroll: true });
      });
    }
  }

  function renderDrawerView(c) {
    $drawerHeading.textContent = c.name + ' (' + c.id + ')';
    $drawerPageLink.setAttribute('href', '#/batch/' + encodeURIComponent(c.id));
    $drawerBack.hidden = state.drawerStack.length <= 1;

    $drawerContent.innerHTML = renderBatch(c, 'drawer');
    $drawerContent.scrollTop = 0;
    bindContentEvents($drawerContent);
  }

  function closeDrawer(restoreFocus) {
    if ($drawer.hidden) return;
    $drawer.classList.remove('is-open');
    $scrim.hidden = true;
    $drawer.hidden = true;
    document.body.classList.remove('is-locked');
    state.drawerStack = [];

    if (restoreFocus !== false && state.drawerTriggerEl && typeof state.drawerTriggerEl.focus === 'function') {
      state.drawerTriggerEl.focus({ preventScroll: true });
    }
    state.drawerTriggerEl = null;
  }

  $drawerClose.addEventListener('click', function () {
    closeDrawer(true);
  });

  $scrim.addEventListener('click', function () {
    closeDrawer(true);
  });

  $drawerBack.addEventListener('click', function () {
    if (state.drawerStack.length > 1) {
      state.drawerStack.pop();
      const prevId = state.drawerStack[state.drawerStack.length - 1];
      const prevComp = state.componentsById.get(prevId);
      if (prevComp) renderDrawerView(prevComp);
    }
  });

  // ==========================================================================
  // Full-Screen Spec Photo Viewer
  // ==========================================================================

  function openViewer(groupKey, index, triggerEl) {
    const photos = state.photoGroups.get(groupKey);
    if (!photos || !photos.length) return;

    state.viewerTriggerEl = triggerEl || document.activeElement;
    state.viewerPhotos = photos;
    state.viewerIndex = Math.max(0, Math.min(index || 0, photos.length - 1));
    state.viewerZoomed = false;

    syncViewerDom();
    $viewer.hidden = false;
    document.body.classList.add('is-locked');
    $viewerClose.focus({ preventScroll: true });
  }

  function syncViewerDom() {
    const item = state.viewerPhotos[state.viewerIndex];
    if (!item) return;

    $viewerImg.src = item.src;
    $viewerImg.alt = 'Spec sheet — ' + item.title;
    $viewerTitle.textContent = item.title;
    $viewerCount.textContent =
      state.viewerPhotos.length > 1
        ? state.viewerIndex + 1 + ' of ' + state.viewerPhotos.length
        : '';

    $viewerPrev.hidden = state.viewerPhotos.length <= 1;
    $viewerNext.hidden = state.viewerPhotos.length <= 1;
    $viewerStage.classList.toggle('is-zoomed', state.viewerZoomed);
    $viewerZoom.setAttribute('aria-pressed', state.viewerZoomed ? 'true' : 'false');
    $viewerZoomText.textContent = state.viewerZoomed ? 'Fit' : 'Zoom';
  }

  function closeViewer(restoreFocus) {
    if ($viewer.hidden) return;
    $viewer.hidden = true;
    if ($drawer.hidden && !state.mobileFilterSheetOpen) {
      document.body.classList.remove('is-locked');
    }
    if (restoreFocus !== false && state.viewerTriggerEl && typeof state.viewerTriggerEl.focus === 'function') {
      state.viewerTriggerEl.focus({ preventScroll: true });
    }
    state.viewerTriggerEl = null;
  }

  $viewerClose.addEventListener('click', function () {
    closeViewer(true);
  });
  $viewerZoom.addEventListener('click', function () {
    state.viewerZoomed = !state.viewerZoomed;
    syncViewerDom();
  });
  $viewerImg.addEventListener('click', function () {
    state.viewerZoomed = !state.viewerZoomed;
    syncViewerDom();
  });
  $viewerPrev.addEventListener('click', function () {
    state.viewerIndex =
      (state.viewerIndex - 1 + state.viewerPhotos.length) % state.viewerPhotos.length;
    state.viewerZoomed = false;
    syncViewerDom();
  });
  $viewerNext.addEventListener('click', function () {
    state.viewerIndex = (state.viewerIndex + 1) % state.viewerPhotos.length;
    state.viewerZoomed = false;
    syncViewerDom();
  });
  $viewerStage.addEventListener('click', function (e) {
    if (e.target === $viewerStage) closeViewer(true);
  });

  // Global Keyboard Shortcuts: Escape, Focus Trap, and `/` Quick Search Jump
  function trapTabKey(e, container) {
    if (e.key !== 'Tab') return;
    const focusables = Array.from(
      container.querySelectorAll(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      )
    ).filter(function (el) {
      return !el.hidden && el.offsetParent !== null;
    });
    if (!focusables.length) return;
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  document.addEventListener('keydown', function (e) {
    if (!$viewer.hidden) {
      if (e.key === 'Escape') {
        e.preventDefault();
        closeViewer(true);
      } else if (e.key === 'ArrowLeft' && state.viewerPhotos.length > 1) {
        $viewerPrev.click();
      } else if (e.key === 'ArrowRight' && state.viewerPhotos.length > 1) {
        $viewerNext.click();
      } else {
        trapTabKey(e, $viewer);
      }
      return;
    }

    if (!$drawer.hidden) {
      if (e.key === 'Escape') {
        e.preventDefault();
        closeDrawer(true);
      } else {
        trapTabKey(e, $drawer);
      }
      return;
    }

    if (state.mobileFilterSheetOpen && e.key === 'Escape') {
      e.preventDefault();
      toggleMobileFilterSheet(false);
      return;
    }

    // Quick keyboard jump: pressing `/` outside form fields focuses search immediately
    if (
      e.key === '/' &&
      !e.ctrlKey &&
      !e.metaKey &&
      !e.altKey &&
      !/^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement && document.activeElement.tagName) || '')
    ) {
      e.preventDefault();
      const $existingSearch =
        document.getElementById('library-search') || document.getElementById('batches-search');
      if ($existingSearch) {
        $existingSearch.focus();
        $existingSearch.select();
      } else {
        window.location.hash = '#/';
        requestAnimationFrame(function () {
          const $libSearch = document.getElementById('library-search');
          if ($libSearch) $libSearch.focus();
        });
      }
    }
  });

  // ==========================================================================
  // Event Binding inside Dessert / Batch Content
  // ==========================================================================

  function bindContentEvents(container) {
    // Sticky jump links (scroll without mutating the #/dessert/:id hash!)
    container.querySelectorAll('[data-jump-to]').forEach(function (link) {
      link.addEventListener('click', function (e) {
        e.preventDefault();
        const target = document.getElementById(link.getAttribute('data-jump-to'));
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    });

    // Ticket option switcher
    container.querySelectorAll('[data-select-option]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const did = btn.getAttribute('data-option-dessert');
        const raw = btn.getAttribute('data-select-option');
        const val = raw === 'ALL' ? 'ALL' : parseInt(raw, 10);
        state.selectedOptionByDessert.set(did, val);
        renderDessertPage(did, true);
      });
    });

    // "See batch" drawer links
    container.querySelectorAll('[data-open-batch]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        openDrawer(btn.getAttribute('data-open-batch'), btn);
      });
    });

    // Inline step timer triggers
    container.querySelectorAll('[data-start-timer]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const secs = parseInt(btn.getAttribute('data-start-timer'), 10);
        const label = btn.getAttribute('data-timer-label') || 'Kitchen timer';
        if (secs > 0) startStepTimer(secs, label);
      });
    });

    // Spec photo fullscreen triggers
    container.querySelectorAll('[data-photo-group]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const key = btn.getAttribute('data-photo-group');
        const idx = parseInt(btn.getAttribute('data-photo-index'), 10) || 0;
        openViewer(key, idx, btn);
      });
    });

    // Final check checkboxes
    container.querySelectorAll('[data-check-key]').forEach(function (cb) {
      cb.addEventListener('change', function () {
        const key = cb.getAttribute('data-check-key');
        if (cb.checked) state.checkedItems.add(key);
        else state.checkedItems.delete(key);
      });
    });

    // Batch scale column toggles
    container.querySelectorAll('[data-scale-comp]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const cid = btn.getAttribute('data-scale-comp');
        const col = parseInt(btn.getAttribute('data-scale-col'), 10) || 0;
        state.scaleColumnByComp.set(cid, col);

        container.querySelectorAll('[data-scale-comp="' + cid + '"]').forEach(function (b) {
          b.classList.toggle('is-active', parseInt(b.getAttribute('data-scale-col'), 10) === col);
        });

        const $table = container.querySelector('[data-scale-table="' + cid + '"]');
        if ($table) {
          $table.querySelectorAll('tr').forEach(function (tr) {
            if (tr.classList.contains('table-group-head')) return;
            tr.querySelectorAll('th, td').forEach(function (cell, idx) {
              if (idx === 0) return;
              cell.classList.toggle('is-col-selected', idx - 1 === col);
            });
          });
        }
      });
    });
  }

  // ==========================================================================
  // Bootstrap — Fetch Errors & Rendering Errors Kept Strictly Apart
  // ==========================================================================

  function renderFetchFallback(reason) {
    $main.innerHTML =
      '<div class="prose" style="padding:var(--sp-8) 0;">' +
      '<h1 class="page-title">Could not load specification data</h1>' +
      '<p style="margin:var(--sp-3) 0;">The browser could not fetch <code>' +
      DATA_URL +
      '</code> (' +
      esc(reason) +
      '). If you opened <code>index.html</code> directly from disk (<code>file://</code>), start a static server in the project root:</p>' +
      '<pre style="background:var(--surface);border:1px solid var(--rule);padding:var(--sp-3);overflow-x:auto;">python3 -m http.server 8765</pre>' +
      '<p style="margin:var(--sp-4) 0;">Or choose <code>deliverables/bills_desserts_database.json</code> manually:</p>' +
      '<label class="btn-control" style="cursor:pointer;">' +
      '<span>Choose JSON file</span>' +
      '<input id="manual-json-file" type="file" accept=".json,application/json" hidden>' +
      '</label>' +
      '</div>';

    const $input = document.getElementById('manual-json-file');
    if ($input) {
      $input.addEventListener('change', function () {
        const file = $input.files && $input.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = function () {
          let parsed;
          try {
            parsed = JSON.parse(String(reader.result));
          } catch (parseErr) {
            renderFetchFallback('Invalid JSON: ' + parseErr.message);
            return;
          }
          startWithData(parsed);
        };
        reader.readAsText(file, 'utf-8');
      });
    }
  }

  function startWithData(db) {
    try {
      indexDatabase(db);
      renderRoute();
    } catch (renderErr) {
      console.error(renderErr);
      $main.innerHTML =
        '<div class="prose" style="padding:var(--sp-8) 0;">' +
        '<h1 class="page-title">Rendering error</h1>' +
        '<p class="meta-line" style="margin:var(--sp-3) 0;">Data loaded, but an error occurred while drawing this view: ' +
        esc(renderErr && renderErr.message ? renderErr.message : String(renderErr)) +
        '</p>' +
        '</div>';
    }
  }

  function init() {
    Icons.hydrate(document);
    initThemeAndWakeLock();
    initOfflineSupport();

    window.addEventListener('hashchange', function () {
      try {
        renderRoute();
      } catch (err) {
        console.error(err);
      }
    });

    fetch(DATA_URL, { cache: 'no-cache' })
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(
        function (db) {
          startWithData(db);
        },
        function (fetchErr) {
          renderFetchFallback(fetchErr && fetchErr.message ? fetchErr.message : String(fetchErr));
        }
      );
  }

  init();
})();

/* ==========================================================================
   Bill's Desserts — Inline Lucide Icons (ISC Licence)
   Fixed 14-icon set: 18px, stroke 1.75, currentColor, offline-ready.
   ========================================================================== */

(function (global) {
  'use strict';

  const LUCIDE = {
    search:
      '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',

    'triangle-alert':
      '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',

    leaf:
      '<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/>',

    sprout:
      '<path d="M7 20h10"/><path d="M10 20c5.5-2.5.8-6.4 3-10"/><path d="M9.5 9.4c1.1.8 1.8 2.2 2.3 3.7-2 .4-3.5.4-4.8-.3-1.2-.6-2.3-1.9-3-4.2 2.8-.5 4.4 0 5.5.8z"/><path d="M14.1 6a7 7 0 0 0-1.1 4c1.9-.1 3.3-.6 4.3-1.4 1-1 1.6-2.3 1.7-4.6-2.7.1-4 1-4.9 2z"/>',

    'wheat-off':
      '<path d="m2 2 20 20"/><path d="m16 16-1.17 1.17a4 4 0 0 1-5.66 0L7 15l1.17-1.17a4 4 0 0 1 2.83-1.17"/><path d="M12.66 7A4 4 0 0 1 16 8.17L17.17 9.34a4 4 0 0 1 0 5.66"/><path d="M17.5 2.5 19 4l-1.5 1.5"/><path d="M20 5c1.5 1.5 1.5 4 0 5.5L19 11.5"/><path d="M2 22 10 14"/>',

    flame:
      '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"/>',

    timer:
      '<line x1="10" x2="14" y1="2" y2="2"/><line x1="12" x2="15" y1="14" y2="11"/><circle cx="12" cy="14" r="8"/>',

    sparkles:
      '<path d="M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z"/><path d="M20 3v4"/><path d="M22 5h-4"/>',

    flag:
      '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" x2="4" y1="22" y2="15"/>',

    snowflake:
      '<line x1="2" x2="22" y1="12" y2="12"/><line x1="12" x2="12" y1="2" y2="22"/><path d="m20 16-4-4 4-4"/><path d="m4 8 4 4-4 4"/><path d="m16 4-4 4-4-4"/><path d="m8 20 4-4 4 4"/>',

    hand:
      '<path d="M18 11V6a2 2 0 0 0-2-2a2 2 0 0 0-2 2"/><path d="M14 10V4a2 2 0 0 0-2-2a2 2 0 0 0-2 2v2"/><path d="M10 10.5V6a2 2 0 0 0-2-2a2 2 0 0 0-2 2v8"/><path d="M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.86-5.99-2.34l-3.6-3.6a2 2 0 0 1 2.83-2.82L7 15"/>',

    'chevron-left':
      '<path d="m15 18-6-6 6-6"/>',

    x:
      '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',

    'zoom-in':
      '<circle cx="11" cy="11" r="8"/><line x1="21" x2="16.65" y1="21" y2="16.65"/><line x1="11" x2="11" y1="8" y2="14"/><line x1="8" x2="14" y1="11" y2="11"/>'
  };

  function renderIcon(name, className) {
    const inner = LUCIDE[name] || LUCIDE.hand;
    const cls = className ? 'icon ' + className : 'icon';
    return (
      '<svg class="' +
      cls +
      '" xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      inner +
      '</svg>'
    );
  }

  /**
   * Pick one small icon (and short plain label) for a method/process step
   * strictly from the allowed set: flame, timer, sparkles, flag, snowflake, or hand.
   */
  function stepIconForText(text) {
    const t = String(text || '').toLowerCase();

    if (/\b(allerg(?:y|en)\s*(?:skewer|stick)|skewer)\b/.test(t)) {
      return { icon: 'flag', label: 'Allergy skewer' };
    }
    if (/\bsparklers?\b/.test(t)) {
      return { icon: 'sparkles', label: 'Sparkler' };
    }
    if (
      /\b(microwave|oven|bake|baked|torch|blowtorch|simmer|boil|heat|heated|warm|warmed|hot|flat\s*top|grill|fry|180°|200°|117°|°c|probe)\b/.test(
        t
      )
    ) {
      return { icon: 'flame', label: 'Heat' };
    }
    if (
      /\b(\d+\s*(?:-|to)?\s*\d*\s*(?:s|sec|secs|second|seconds|min|mins|minute|minutes|hr|hrs|hour|hours|day|days)|overnight|defrost|approx\.)\b/.test(
        t
      )
    ) {
      return { icon: 'timer', label: 'Timed' };
    }
    if (/\b(fridge|refrigerat|chill|chilled|freeze|freezer|frozen|store|airtight|cling film|gastro|cool)\b/.test(t)) {
      return { icon: 'snowflake', label: 'Chill / store' };
    }
    return { icon: 'hand', label: 'Assemble' };
  }

  function dietaryIcon(label) {
    const s = String(label || '').toLowerCase();
    if (s.includes('coeliac') || s.includes('gluten')) return 'wheat-off';
    if (s.includes('vegan')) return 'sprout';
    return 'leaf';
  }

  global.LucideIcons = {
    svg: renderIcon,
    stepIconForText: stepIconForText,
    dietaryIcon: dietaryIcon,
    hydrate: function (root) {
      (root || document).querySelectorAll('[data-lucide]').forEach(function (el) {
        el.innerHTML = renderIcon(el.getAttribute('data-lucide'));
      });
    }
  };
})(window);

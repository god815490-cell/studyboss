/**
 * StudyBoss Pixel Art Engine & Offline Spritesheet Module
 * Zero external image dependencies — crisp GBA/Pokémon-style procedural pixel art
 * rendered on offscreen canvases with imageSmoothingEnabled = false.
 */
window.StudyBossSprites = (() => {
  function px(c, x, y, w, h, color) {
    c.fillStyle = color;
    c.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
  }

  function makeCanvas(w, h) {
    const cv = document.createElement('canvas');
    cv.width = w;
    cv.height = h;
    const ctx = cv.getContext('2d');
    ctx.imageSmoothingEnabled = false;
    return { cv, ctx };
  }

  // Draw pixel matrix (string array + palette map) onto context at (ox, oy) with pixel scale s
  function drawMatrix(ctx, rows, pal, ox = 0, oy = 0, s = 1) {
    for (let y = 0; y < rows.length; y++) {
      const row = rows[y];
      for (let x = 0; x < row.length; x++) {
        const ch = row[x];
        const col = pal[ch];
        if (col) {
          ctx.fillStyle = col;
          ctx.fillRect(ox + x * s, oy + y * s, s, s);
        }
      }
    }
  }

  // =========================================================
  // 1. BATTLE BOSS PIXEL SPRITES (crisp 32x32 -> scaled up)
  // =========================================================
  const DRAGON_GRID = [
    '............oo....oo............',
    '...........oYYo..oYYo...........',
    '..........oYyyo..oYyyo..........',
    '.........oRRRRooooRRRRo.........',
    '....oo..oRRrrRRRRRRrrRRo..oo....',
    '...oWWooRRrRRRRRRRRRRrRRooWWo...',
    '..oWrrWRRoRRwWWooWWwRRoRRWrrWo..',
    '..oWrrWRRoRRwKKooKKwRRoRRWrrWo..',
    '.oWrrrWWRoRRRRRRRRRRRRoRWrrrWWo.',
    '.oWrrrrWWRoRRrRRRRrRRoRWWrrrrWo.',
    '.oWrrWWWRRRoRRooooRRoRRWWrrWWWo.',
    '..oWW..oRRRRoYyyyyYoRRRRo..WWo..',
    '........oRRRoYyyyyYoRRRo........',
    '.......oRRRRoYyyyyYoRRRRo.......',
    '......oRRrrRoYyyyyYoRrrRRo......',
    '.....oRRrRRRRoYyyYoRRRRrRRo.....',
    '....oRRrRRRRRRoYYoRRRRRRrRRo....',
    '....oRRoRRRRRRRooRRRRRRRoRRo....',
    '.....oo.oRRRRRRRRRRRRRRo.oo.....',
    '........oRRrRRRRRRRRrRRo........',
    '.......oRRrRRo....oRRrRRo.......',
    '......oRRrrRo......oRrrRRo......',
    '......oRRRRo........oRRRRo......',
    '.....oYYoYYo........oYYoYYo.....',
    '.....ooooooo........ooooooo.....'
  ];

  const DRAGON_PAL = {
    o: '#291018',
    R: '#d93848',
    r: '#a31f30',
    W: '#ff7052',
    Y: '#ffd152',
    y: '#e89d2c',
    w: '#ffffff',
    K: '#1a0c12'
  };

  const MAGE_GRID = [
    '.............oooooo.............',
    '...........ooPPPPPPoo...........',
    '..........oPPPPPPPPPpo..........',
    '.........oPPPPYYYYPPPpo.........',
    '........oPPPPPPPPPPPPPpo........',
    '......ooPPPPPPPPPPPPPPPpoo......',
    '....ooPPPPPPPPPPPPPPPPPPPPoo....',
    '...oooooooooooooooooooooooooo...',
    '........oKKKKKKKKKKKKKKo........',
    '........oKKKYYKKKKYYKKKo........',
    '........oKKKKKKKKKKKKKKo........',
    '.........oBBBBBBBBBBBBo.........',
    '.......ooBBBBBBBBBBBBBBoo.......',
    '......oBBbBBBBYYYYBBBBbBBo......',
    '.....oBBbBBBBBBYYBBBBBBbBBo.....',
    '.....oBBoBBBBBBBBBBBBBBoBBo..oo.',
    '......oo.oBBBBBBBBBBBBo.oo..oCCo',
    '.........oBBbBBBBBBbBBo....oCccC',
    '........oBBbBBBBBBBBbBBo....oCCo',
    '........oBBBBBBBBBBBBBBo.....oo.',
    '.......oBBBBbBBBBBBbBBBBo....oYo',
    '.......oBBBBBBBBBBBBBBBBo....oYo',
    '.......oooooooooooooooooo....oYo',
    '.........oKKKo....oKKKo......oYo',
    '.........ooooo....ooooo......ooo'
  ];

  const MAGE_PAL = {
    o: '#161129',
    P: '#5e3fb8',
    p: '#3f2685',
    B: '#354996',
    b: '#23326b',
    Y: '#ffd954',
    K: '#120d1f',
    C: '#6cf0ff',
    c: '#ffffff'
  };

  const HERO_BACK_GRID = [
    '........oooooooo........',
    '......ooRRRRRRRRoo......',
    '.....oRRRRRRRRRRRRo.....',
    '....oRRRRWWWWWWWRRRo....',
    '....oRRRRRRRRRRRRRRo....',
    '....oHHHHHHooHHHHHHo....',
    '.....oHHHHHHHHHHHHo.....',
    '.....oSSoHHHHHHoSSo.....',
    '....oBBBoAAAAAAoBBBo....',
    '...oBBBBooAAAAooBBBBo...',
    '...oBBBooAAAAAAooBBBo...',
    '..oBBBBoAAaaaaAAoBBBBo..',
    '..oBBBBoAAaYYaAAoBBBBo..',
    '..oBBBBoAAaaaaAAoBBBBo..',
    '...oBBBoAAAAAAAAoBBBo...',
    '...oBBBoAAAAAAAAoBBBo...',
    '....oBBooAAAAAAooBBo....',
    '....oBBBBooooooBBBBo....',
    '....oPPPPPPPPPPPPPPo....',
    '....oPPPPooPPooPPPPo....'
  ];

  const HERO_BACK_PAL = {
    o: '#221510',
    R: '#dc5434',
    W: '#fff4dc',
    H: '#4a2c1b',
    S: '#f5c79e',
    B: '#4a6b8a',
    A: '#a66538',
    a: '#c9844e',
    Y: '#f7d154',
    P: '#355070'
  };

  const OUTFIT_PALETTES = {
    av_knight: {
      hat: '#95a5b8', shirt: '#7a8ea3', accent: '#d9e3ed', pants: '#445363',
      backpack: '#8c5a32', style: 'knight', speed: 82
    },
    av_trainer: {
      hat: '#dc4a32', shirt: '#496e94', accent: '#ffffff', pants: '#344f6e',
      backpack: '#b8723d', style: 'trainer', speed: 86
    },
    av_ninja: {
      hat: '#232630', shirt: '#2b2f3d', accent: '#d93838', pants: '#1a1d26',
      backpack: '#3d2828', style: 'ninja', speed: 108
    },
    av_mage: {
      hat: '#5f3db8', shirt: '#46328a', accent: '#f5cc45', pants: '#2f2161',
      backpack: '#6c4932', style: 'mage', speed: 86
    },
    av_cyber: {
      hat: '#28364a', shirt: '#344a63', accent: '#3ef0ff', pants: '#1f2b3a',
      backpack: '#2a4259', style: 'cyber', speed: 94
    },
    av_dragon: {
      hat: '#b82534', shirt: '#991e2b', accent: '#f7c948', pants: '#4d1a20',
      backpack: '#7a2c1f', style: 'dragon', speed: 92
    },
    av_royal: {
      hat: '#f2c138', shirt: '#8f243b', accent: '#ffe17d', pants: '#3e2747',
      backpack: '#b8324a', style: 'royal', speed: 92
    },
    av_celestial: {
      hat: '#67e8f9', shirt: '#38bdf8', accent: '#fde047', pants: '#1e3a8a',
      backpack: '#0284c7', style: 'celestial', speed: 100
    }
  };

  const HD_CHARACTER_SPRITES = new Set([
    'av_knight', 'av_trainer', 'av_ninja', 'av_mage',
    'av_cyber', 'av_dragon', 'av_royal', 'av_celestial',
    'npc_quiz', 'npc_schedule', 'npc_shop', 'npc_ai', 'npc_librarian'
  ]);

  function getCharacterSpriteUrl(id, facingUp = false) {
    const key = String(id || 'av_trainer').toLowerCase();
    const isHero = key.startsWith('av_');
    const suffix = (facingUp && isHero) ? '_up' : '';
    if (HD_CHARACTER_SPRITES.has(key)) {
      return `/static/img/characters/${key}${suffix}.png?v=hd2`;
    }
    return `/static/img/characters/av_trainer${facingUp ? '_up' : ''}.png?v=hd2`;
  }

  function getOutfitPalette(avatarId) {
    return OUTFIT_PALETTES[avatarId] || OUTFIT_PALETTES.av_trainer;
  }

  // =========================================================
  // 1B. 15 UNIQUE PIXEL BOSS SPRITES (BATTLE + OVERWORLD FOLLOWER)
  // =========================================================
  const BOSS_SPRITE_CACHE = {};

  function drawBossOnGrid(c, bossId) {
    const id = String(bossId || 'dragon').toLowerCase();
    // Base canvas is 32x26 logical pixels
    if (id === 'dragon') {
      drawMatrix(c, DRAGON_GRID, DRAGON_PAL, 0, 0, 1);
      return;
    }
    if (id === 'slime') {
      // Crowned Emerald Slime
      px(c, 11, 2, 10, 3, '#f7c948'); px(c, 11, 1, 2, 2, '#ffe885'); px(c, 15, 0, 2, 3, '#ffe885'); px(c, 19, 1, 2, 2, '#ffe885');
      px(c, 6, 8, 20, 14, '#249e6b'); px(c, 8, 6, 16, 16, '#34d399'); px(c, 5, 13, 22, 9, '#249e6b');
      px(c, 7, 12, 18, 9, '#34d399'); px(c, 9, 8, 5, 3, '#a7f3d0');
      px(c, 10, 13, 3, 4, '#111827'); px(c, 19, 13, 3, 4, '#111827');
      px(c, 11, 13, 1, 2, '#ffffff'); px(c, 20, 13, 1, 2, '#ffffff');
      px(c, 14, 17, 4, 2, '#065f46');
      return;
    }
    if (id === 'hydra') {
      // 3-Headed Golden-Green Hydra
      const heads = [[5, 3], [13, 1], [21, 3]];
      heads.forEach(([hx, hy]) => {
        px(c, hx + 2, hy + 5, 3, 9, '#2d7a46');
        px(c, hx, hy, 7, 6, '#3fa35b');
        px(c, hx + 1, hy - 1, 5, 2, '#f5c542');
        px(c, hx + 1, hy + 2, 2, 2, '#ffe066');
        px(c, hx + 4, hy + 2, 2, 2, '#ffe066');
      });
      px(c, 8, 13, 16, 10, '#25663a'); px(c, 10, 14, 12, 8, '#3fa35b');
      px(c, 12, 16, 8, 6, '#f5c542');
      px(c, 7, 21, 5, 4, '#1d4d2c'); px(c, 20, 21, 5, 4, '#1d4d2c');
      return;
    }
    if (id === 'golem') {
      // Blue Rune Stone Golem
      px(c, 10, 2, 12, 7, '#64748b'); px(c, 12, 4, 3, 2, '#60a5fa'); px(c, 17, 4, 3, 2, '#60a5fa');
      px(c, 6, 8, 20, 12, '#475569'); px(c, 8, 9, 16, 10, '#64748b');
      px(c, 13, 11, 6, 6, '#38bdf8'); px(c, 14, 12, 4, 4, '#e0f2fe'); // glowing core
      px(c, 2, 9, 5, 11, '#475569'); px(c, 25, 9, 5, 11, '#475569');
      px(c, 8, 19, 6, 6, '#334155'); px(c, 18, 19, 6, 6, '#334155');
      return;
    }
    if (id === 'titan') {
      // Cosmic Purple Lightning Titan
      drawMatrix(c, MAGE_GRID, MAGE_PAL, 0, 0, 1);
      px(c, 13, 0, 6, 3, '#fde047'); px(c, 2, 8, 3, 8, '#c084fc'); px(c, 27, 8, 3, 8, '#c084fc');
      return;
    }
    if (id === 'phoenix') {
      // Fiery Phoenix with spread wings
      px(c, 13, 2, 6, 6, '#f97316'); px(c, 14, 0, 4, 3, '#fde047');
      px(c, 14, 4, 1, 2, '#111'); px(c, 17, 4, 1, 2, '#111'); px(c, 15, 6, 2, 2, '#facc15');
      // Wings
      px(c, 2, 6, 10, 7, '#ea580c'); px(c, 4, 4, 8, 6, '#fb923c'); px(c, 2, 11, 8, 4, '#fde047');
      px(c, 20, 6, 10, 7, '#ea580c'); px(c, 20, 4, 8, 6, '#fb923c'); px(c, 22, 11, 8, 4, '#fde047');
      // Body & flaming tail
      px(c, 11, 8, 10, 10, '#dc2626'); px(c, 13, 10, 6, 6, '#fde047');
      px(c, 10, 18, 12, 6, '#f97316'); px(c, 12, 20, 8, 5, '#fde047');
      return;
    }
    if (id === 'kraken') {
      // Deep-Sea Blue Kraken
      px(c, 8, 2, 16, 13, '#0284c7'); px(c, 10, 1, 12, 12, '#38bdf8');
      px(c, 11, 8, 3, 3, '#fef08a'); px(c, 18, 8, 3, 3, '#fef08a');
      px(c, 12, 9, 1, 2, '#0f172a'); px(c, 19, 9, 1, 2, '#0f172a');
      // Tentacles
      [4, 9, 14, 19, 24].forEach((tx, idx) => {
        px(c, tx, 15, 4, 8 + (idx % 2) * 2, '#0369a1');
        px(c, tx + 1, 16, 2, 6, '#7dd3fc');
      });
      return;
    }
    if (id === 'sphinx') {
      // Golden Pyramid Sphinx
      px(c, 9, 2, 14, 10, '#ca8a04'); px(c, 11, 3, 10, 8, '#fde047');
      px(c, 9, 4, 3, 8, '#1d4ed8'); px(c, 20, 4, 3, 8, '#1d4ed8'); // Nemes stripes
      px(c, 13, 6, 2, 2, '#1e293b'); px(c, 17, 6, 2, 2, '#1e293b');
      px(c, 15, 3, 2, 2, '#ef4444'); // ruby gem
      px(c, 6, 12, 20, 9, '#eab308'); px(c, 8, 13, 16, 7, '#facc15');
      px(c, 4, 19, 9, 5, '#ca8a04'); px(c, 19, 19, 9, 5, '#ca8a04');
      return;
    }
    if (id === 'cyber_owl') {
      // Neon Cyber Owl
      px(c, 8, 3, 16, 16, '#1e293b'); px(c, 10, 4, 12, 14, '#334155');
      px(c, 8, 1, 4, 4, '#06b6d4'); px(c, 20, 1, 4, 4, '#06b6d4'); // ear tufts
      px(c, 10, 7, 5, 5, '#06b6d4'); px(c, 17, 7, 5, 5, '#06b6d4'); // glowing eyes
      px(c, 12, 8, 2, 3, '#ecfeff'); px(c, 19, 8, 2, 3, '#ecfeff');
      px(c, 15, 11, 2, 3, '#facc15'); // beak
      px(c, 5, 10, 4, 9, '#0e7490'); px(c, 23, 10, 4, 9, '#0e7490'); // wings
      px(c, 11, 19, 3, 4, '#facc15'); px(c, 18, 19, 3, 4, '#facc15');
      return;
    }
    if (id === 'frost_wolf') {
      // Ice Frost Wolf
      px(c, 7, 2, 4, 5, '#38bdf8'); px(c, 21, 2, 4, 5, '#38bdf8'); // ears
      px(c, 8, 5, 16, 10, '#bae6fd'); px(c, 10, 6, 12, 8, '#e0f2fe');
      px(c, 11, 9, 2, 2, '#0284c7'); px(c, 19, 9, 2, 2, '#0284c7');
      px(c, 14, 12, 4, 2, '#0f172a');
      px(c, 6, 14, 20, 8, '#38bdf8'); px(c, 9, 15, 14, 6, '#7dd3fc'); // icy mane
      px(c, 8, 21, 4, 4, '#0284c7'); px(c, 20, 21, 4, 4, '#0284c7');
      return;
    }
    if (id === 'thunder_griffin') {
      // Electric Yellow Griffin
      px(c, 2, 5, 10, 8, '#eab308'); px(c, 20, 5, 10, 8, '#eab308');
      px(c, 4, 3, 7, 5, '#fef08a'); px(c, 21, 3, 7, 5, '#fef08a');
      px(c, 11, 3, 10, 9, '#fef08a'); px(c, 13, 6, 2, 2, '#1e293b'); px(c, 17, 6, 2, 2, '#1e293b');
      px(c, 14, 8, 4, 3, '#f97316');
      px(c, 9, 12, 14, 9, '#ca8a04'); px(c, 12, 13, 8, 6, '#38bdf8'); // electric chest
      px(c, 9, 20, 4, 5, '#a16207'); px(c, 19, 20, 4, 5, '#a16207');
      return;
    }
    if (id === 'shadow_knight') {
      // Dark Indigo Shadow Knight + Sword
      px(c, 10, 2, 12, 9, '#1e1b4b'); px(c, 12, 0, 8, 3, '#6366f1');
      px(c, 11, 6, 10, 2, '#a855f7'); // glowing visor
      px(c, 8, 11, 16, 10, '#312e81'); px(c, 12, 12, 8, 7, '#4338ca');
      px(c, 4, 11, 4, 9, '#1e1b4b'); px(c, 24, 11, 4, 9, '#1e1b4b');
      // Glowing purple blade
      px(c, 27, 2, 3, 14, '#c084fc'); px(c, 28, 3, 1, 12, '#ffffff');
      px(c, 10, 20, 5, 5, '#1e1b4b'); px(c, 17, 20, 5, 5, '#1e1b4b');
      return;
    }
    if (id === 'crystal_beetle') {
      // Pink/Cyan Faceted Crystal Beetle
      px(c, 14, 0, 4, 6, '#f472b6'); px(c, 12, 2, 8, 2, '#fbcfe8'); // horn
      px(c, 7, 6, 18, 14, '#db2777'); px(c, 9, 7, 14, 12, '#ec4899');
      px(c, 11, 9, 5, 6, '#38bdf8'); px(c, 17, 10, 4, 5, '#f9a8d4'); // crystal facets
      px(c, 11, 6, 2, 2, '#fef08a'); px(c, 19, 6, 2, 2, '#fef08a');
      px(c, 4, 10, 3, 3, '#831843'); px(c, 25, 10, 3, 3, '#831843');
      px(c, 5, 16, 3, 4, '#831843'); px(c, 24, 16, 3, 4, '#831843');
      return;
    }
    if (id === 'magma_tortoise') {
      // Lava-Shelled Tortoise
      px(c, 6, 6, 20, 12, '#44403c'); px(c, 8, 4, 16, 13, '#57534e');
      px(c, 11, 7, 4, 4, '#ef4444'); px(c, 17, 9, 5, 3, '#f97316'); px(c, 13, 12, 6, 2, '#facc15'); // magma cracks
      px(c, 2, 12, 6, 6, '#b91c1c'); px(c, 3, 13, 2, 2, '#fde047'); // head
      px(c, 7, 18, 5, 5, '#7f1d1d'); px(c, 20, 18, 5, 5, '#7f1d1d');
      return;
    }
    if (id === 'void_serpent') {
      // Cosmic Void Serpent with glowing rings
      px(c, 10, 2, 12, 8, '#581c87'); px(c, 12, 3, 8, 6, '#9333ea');
      px(c, 13, 5, 2, 2, '#38bdf8'); px(c, 17, 5, 2, 2, '#38bdf8');
      px(c, 6, 10, 18, 5, '#7e22ce'); px(c, 8, 15, 18, 5, '#6b21a8'); px(c, 5, 20, 16, 4, '#a855f7');
      px(c, 10, 11, 3, 3, '#fde047'); px(c, 19, 16, 3, 3, '#38bdf8'); px(c, 9, 21, 3, 2, '#f472b6');
      return;
    }
    drawMatrix(c, DRAGON_GRID, DRAGON_PAL, 0, 0, 1);
  }

  function getBossMiniCanvas(bossId) {
    const key = String(bossId || 'dragon').toLowerCase();
    if (!BOSS_SPRITE_CACHE[key]) {
      const { cv, ctx } = makeCanvas(32, 26);
      drawBossOnGrid(ctx, key);
      BOSS_SPRITE_CACHE[key] = cv;
    }
    return BOSS_SPRITE_CACHE[key];
  }

  // =========================================================
  // 1C. SHINY PRISMATIC PIXEL SHADER (Holographic Pearl-Rainbow + Gold Rim)
  // =========================================================
  const PRISMATIC_CACHE = {};

  function getPrismaticBossCanvas(bossId, phase = 0) {
    const key = `${String(bossId || 'dragon').toLowerCase()}_${phase % 4}`;
    if (PRISMATIC_CACHE[key]) return PRISMATIC_CACHE[key];

    const base = getBossMiniCanvas(bossId);
    const { cv, ctx } = makeCanvas(36, 30);
    // Draw base centered with 2px margin for prismatic aura/rim
    ctx.drawImage(base, 2, 2);
    const img = ctx.getImageData(0, 0, 36, 30);
    const data = img.data;
    const origAlpha = new Uint8Array(36 * 30);
    for (let i = 0; i < 36 * 30; i++) origAlpha[i] = data[i * 4 + 3];

    // Prismatic holographic palette stops (opalescent cyan -> lilac -> rose -> gold)
    const prismStops = [
      [110, 245, 255], // diamond cyan
      [195, 145, 255], // prismatic violet
      [255, 140, 220], // opal rose
      [255, 228, 115], // radiant gold
      [130, 255, 200]  // prism mint
    ];

    for (let y = 0; y < 30; y++) {
      for (let x = 0; x < 36; x++) {
        const idx = (y * 36 + x) * 4;
        const a = origAlpha[y * 36 + x];
        if (a > 0) {
          const r = data[idx], g = data[idx + 1], b = data[idx + 2];
          const lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;

          // Keep very dark eyes/outlines crisp for readability, tint mid/bright pixels prismatically
          if (lum > 0.16) {
            const diag = ((x + y + phase * 5) % 25) / 25;
            const sPos = diag * prismStops.length;
            const s0 = prismStops[Math.floor(sPos) % prismStops.length];
            const s1 = prismStops[(Math.floor(sPos) + 1) % prismStops.length];
            const f = sPos - Math.floor(sPos);
            const pr = s0[0] + (s1[0] - s0[0]) * f;
            const pg = s0[1] + (s1[1] - s0[1]) * f;
            const pb = s0[2] + (s1[2] - s0[2]) * f;

            // Blend 62% prismatic + 38% original luminance boost + specular diagonal gleam
            const gleam = ((x - y + phase * 6 + 60) % 14 === 0) ? 70 : 0;
            const boost = 0.65 + lum * 0.55;
            data[idx] = Math.min(255, Math.round((r * 0.32 + pr * 0.68) * boost + gleam));
            data[idx + 1] = Math.min(255, Math.round((g * 0.32 + pg * 0.68) * boost + gleam));
            data[idx + 2] = Math.min(255, Math.round((b * 0.32 + pb * 0.68) * boost + gleam));
          }
        } else {
          // 1px golden-prismatic outer rim around silhouette
          const hasNeighbor =
            (x > 0 && origAlpha[y * 36 + (x - 1)] > 0) ||
            (x < 35 && origAlpha[y * 36 + (x + 1)] > 0) ||
            (y > 0 && origAlpha[(y - 1) * 36 + x] > 0) ||
            (y < 29 && origAlpha[(y + 1) * 36 + x] > 0);
          if (hasNeighbor) {
            const stop = prismStops[(x + y + phase) % prismStops.length];
            data[idx] = Math.min(255, Math.round((stop[0] + 255) * 0.5));
            data[idx + 1] = Math.min(255, Math.round((stop[1] + 235) * 0.5));
            data[idx + 2] = Math.min(255, Math.round((stop[2] + 150) * 0.5));
            data[idx + 3] = 215;
          }
        }
      }
    }
    ctx.putImageData(img, 0, 0);

    // Add 3 crisp pixel star sparkles around the prismatic Boss
    const stars = [
      [3 + (phase % 2), 4],
      [31, 6 + ((phase + 1) % 3)],
      [5, 24 - (phase % 2)]
    ];
    stars.forEach(([sx, sy], i) => {
      const col = i % 2 === 0 ? '#fff7b0' : '#a8f9ff';
      px(ctx, sx, sy - 1, 1, 3, col);
      px(ctx, sx - 1, sy, 3, 1, col);
      px(ctx, sx, sy, 1, 1, '#ffffff');
    });

    PRISMATIC_CACHE[key] = cv;
    return cv;
  }

  // High-craft PNG sprites available in /static/img/monsters/<id>.png & <id>_shiny.png
  const HD_PNG_MONSTERS = new Set([
    'dragon', 'hydra', 'golem', 'titan',
    'starwing', 'dracrystal', 'phoenix', 'slime',
    'voltchu', 'pyrokit', 'aquafin', 'lunacat',
    'rayquaza',
    'kraken', 'sphinx', 'cyber_owl', 'frost_wolf',
    'thunder_griffin', 'shadow_knight', 'crystal_beetle', 'void_serpent', 'magma_tortoise'
  ]);
  const PNG_IMG_CACHE = {};

  function resolveMonsterKey(kind) {
    const raw = String(kind || 'dragon').toLowerCase();
    if (HD_PNG_MONSTERS.has(raw)) return raw;
    for (const id of HD_PNG_MONSTERS) {
      if (raw.startsWith(id + '_')) return id;
    }
    return null;
  }

  function getMonsterPngImage(key, isShiny) {
    const cacheKey = `${key}_${isShiny ? 'shiny' : 'norm'}`;
    if (!PNG_IMG_CACHE[cacheKey]) {
      const img = new Image();
      img.src = `/static/img/monsters/${key}${isShiny ? '_shiny' : ''}.png?v=mega3`;
      PNG_IMG_CACHE[cacheKey] = img;
    }
    return PNG_IMG_CACHE[cacheKey];
  }

  function createFallbackBossDataURL(kind, isShiny = false) {
    if (isShiny) {
      const prism = getPrismaticBossCanvas(kind, 1);
      const { cv, ctx } = makeCanvas(36 * 4, 30 * 4);
      ctx.drawImage(prism, 0, 0, 36 * 4, 30 * 4);
      return cv.toDataURL();
    }
    const mini = getBossMiniCanvas(kind);
    const { cv, ctx } = makeCanvas(32 * 4, 26 * 4);
    ctx.drawImage(mini, 0, 0, 32 * 4, 26 * 4);
    return cv.toDataURL();
  }

  function createBattleSpriteDataURL(kind, avatarId = 'av_trainer', isShiny = false) {
    if (kind === 'hero') {
      return getCharacterSpriteUrl(avatarId || 'av_trainer', true);
    }
    const pngKey = resolveMonsterKey(kind);
    if (pngKey) {
      return `/static/img/monsters/${pngKey}${isShiny ? '_shiny' : ''}.png?v=mega3`;
    }
    return createFallbackBossDataURL(kind, isShiny);
  }

  function drawBossFollower(c, x, y, bossId, t, isShiny = false) {
    const bounce = Math.round(Math.abs(Math.sin(t * 6)) * 2);
    const pngKey = resolveMonsterKey(bossId);
    if (pngKey) {
      const img = getMonsterPngImage(pngKey, isShiny);
      if (img && img.complete && img.naturalWidth > 0) {
        if (isShiny) {
          const phase = Math.floor(t * 5) % 4;
          const auraColors = ['rgba(110,245,255,0.42)', 'rgba(255,140,220,0.42)', 'rgba(255,228,115,0.42)', 'rgba(195,145,255,0.42)'];
          px(c, x - 10, y + 0, 20, 4, auraColors[phase]);
        } else {
          px(c, x - 8, y + 1, 16, 3, 'rgba(0,0,0,0.26)');
        }
        c.drawImage(img, Math.round(x - 13), Math.round(y - 23 - bounce), 26, 26);
        if (isShiny) {
          const sx = x + Math.round(Math.cos(t * 4.5) * 11);
          const sy = y - 12 + Math.round(Math.sin(t * 4.5) * 6);
          px(c, sx, sy - 1, 1, 3, '#fff9c4');
          px(c, sx - 1, sy, 3, 1, '#fff9c4');
        }
        return;
      }
    }
    if (isShiny) {
      const phase = Math.floor(t * 5) % 4;
      const prism = getPrismaticBossCanvas(bossId, phase);
      const auraColors = ['rgba(110,245,255,0.35)', 'rgba(255,140,220,0.35)', 'rgba(255,228,115,0.35)', 'rgba(195,145,255,0.35)'];
      px(c, x - 9, y + 0, 18, 4, auraColors[phase]);
      c.drawImage(prism, Math.round(x - 11), Math.round(y - 18 - bounce), 22, 18);
      const sx = x + Math.round(Math.cos(t * 4.5) * 10);
      const sy = y - 10 + Math.round(Math.sin(t * 4.5) * 5);
      px(c, sx, sy - 1, 1, 3, '#fff9c4');
      px(c, sx - 1, sy, 3, 1, '#fff9c4');
      return;
    }
    const mini = getBossMiniCanvas(bossId);
    px(c, x - 7, y + 1, 14, 3, 'rgba(0,0,0,0.26)');
    c.drawImage(mini, Math.round(x - 10), Math.round(y - 16 - bounce), 20, 16);
  }

  const MOUNT_CONFIGS = {
    mt_broom: {
      name: 'Chổi Bay Phù Thủy', mult: 1.35, pct: 35, isFlying: true,
      w: 'clamp(58px, 8.4vw, 90px)', h: 'clamp(36px, 5.0vw, 54px)',
      mountY: -62, seatY: -102, scale: 0.88, aura: 'aura-purple',
      trail: ['#c084fc', '#e9d5ff', '#facc15'], tierBg: 'linear-gradient(135deg,#f3e8ff,#fef3c7)'
    },
    mt_cloud: {
      name: 'Cân Đẩu Vân', mult: 1.50, pct: 50, isFlying: true,
      w: 'clamp(60px, 8.6vw, 92px)', h: 'clamp(48px, 6.8vw, 72px)',
      mountY: -66, seatY: -112, scale: 0.88, aura: 'aura-gold',
      trail: ['#fef08a', '#fde047', '#fffbeb'], tierBg: 'linear-gradient(135deg,#fef9c3,#ffedd5)'
    },
    mt_sword: {
      name: 'Thanh Vân Phi Kiếm', mult: 1.65, pct: 65, isFlying: true,
      w: 'clamp(62px, 9.0vw, 96px)', h: 'clamp(42px, 6.0vw, 64px)',
      mountY: -62, seatY: -104, scale: 0.88, aura: 'aura-cyan',
      trail: ['#5eead4', '#22d3ee', '#fef08a'], tierBg: 'linear-gradient(135deg,#ccfbf1,#e0f2fe)'
    },
    mt_cyber: {
      name: 'Mô Tô Hover Neon', mult: 1.75, pct: 75, isFlying: true,
      w: 'clamp(60px, 8.6vw, 92px)', h: 'clamp(44px, 6.2vw, 66px)',
      mountY: -68, seatY: -108, scale: 0.86, aura: 'aura-cyan',
      trail: ['#38bdf8', '#22d3ee', '#f43f5e'], tierBg: 'linear-gradient(135deg,#cffafe,#e0e7ff)'
    },
    mt_kirin: {
      name: 'Bạch Kỳ Lân Thánh Thú', mult: 1.85, pct: 85, isFlying: false,
      w: 'clamp(58px, 8.2vw, 88px)', h: 'clamp(58px, 8.2vw, 88px)',
      mountY: -82, seatY: -116, scale: 0.84, aura: 'aura-gold',
      trail: ['#fef3c7', '#fde68a', '#93c5fd'], tierBg: 'linear-gradient(135deg,#dbeafe,#fef3c7)'
    },
    mt_jade_dragon: {
      name: 'Thanh Long Ngự Thiên', mult: 2.00, pct: 100, isFlying: true,
      w: 'clamp(62px, 8.8vw, 96px)', h: 'clamp(62px, 8.8vw, 96px)',
      mountY: -82, seatY: -118, scale: 0.84, aura: 'aura-prism',
      trail: ['#34d399', '#38bdf8', '#fde047', '#f472b6'], tierBg: 'linear-gradient(135deg,#d1fae5,#fef08a)'
    }
  };

  function getMountSpriteUrl(mountId) {
    const key = MOUNT_CONFIGS[mountId] ? mountId : 'mt_sword';
    return `/static/img/mounts/${key}.png?v=3d1`;
  }

  function getMountConfig(mountId) {
    return MOUNT_CONFIGS[mountId] || null;
  }

  function createAvatarPreviewDataURL(avatarId) {
    return getCharacterSpriteUrl(avatarId);
  }

  // =========================================================
  // 2. OVERWORLD TILE & BUILDING RENDERERS (480x272)
  // =========================================================
  function drawGrassTile(c, tx, ty, TILE) {
    const x = tx * TILE, y = ty * TILE;
    px(c, x, y, TILE, TILE, '#74b858');
    const seed = (tx * 37 + ty * 17) % 13;
    px(c, x + (seed % 10) + 2, y + ((seed * 3) % 10) + 2, 2, 1, '#61a147');
    px(c, x + ((seed * 5) % 11) + 1, y + ((seed * 7) % 10) + 3, 1, 2, '#88ca6a');
    if (seed === 2 || seed === 9) {
      px(c, x + 6, y + 7, 2, 2, '#91d472');
      px(c, x + 8, y + 6, 1, 2, '#62a347');
    }
  }

  function drawBrickTile(c, tx, ty, TILE) {
    const x = tx * TILE, y = ty * TILE;
    px(c, x, y, TILE, TILE, '#cf9d74');
    for (let r = 0; r < 4; r++) {
      const yy = y + r * 4;
      px(c, x, yy + 3, TILE, 1, '#a67650');
      const offset = (r % 2) * 4;
      for (let b = 0; b < 2; b++) {
        const bx = x + ((b * 8 + offset) % TILE);
        px(c, bx, yy, 1, 3, '#a67650');
        px(c, bx + 1, yy, 4, 1, '#e3b58d');
      }
    }
  }

  function drawCurb(c, x, y, w, h) {
    px(c, x, y, w, h, '#dad7cd');
    px(c, x, y, w, 1, '#f0eee6');
    px(c, x, y + h - 1, w, 1, '#92958d');
  }

  function drawTree(c, x, y) {
    px(c, x + 3, y + 22, 18, 5, 'rgba(18,38,16,0.3)');
    px(c, x + 9, y + 16, 6, 9, '#744b2f');
    px(c, x + 13, y + 16, 2, 9, '#55341e');
    px(c, x + 2, y + 6, 20, 12, '#347338');
    px(c, x + 4, y + 2, 16, 14, '#489146');
    px(c, x + 6, y + 0, 12, 10, '#5eab53');
    px(c, x + 7, y + 2, 5, 3, '#82cc6a');
    px(c, x + 5, y + 7, 4, 2, '#76bf61');
    px(c, x + 3, y + 15, 18, 3, '#27592d');
  }

  function drawFlower(c, x, y, color, sway = 0) {
    px(c, x + 1, y + 2, 1, 2, '#3d7d38');
    px(c, x + sway, y, 3, 3, color);
    px(c, x + 1 + sway, y + 1, 1, 1, '#fff3a1');
  }

  function drawFenceRow(c, x, y, count) {
    for (let i = 0; i < count; i++) {
      const fx = x + i * 10;
      px(c, fx + 1, y + 11, 8, 2, 'rgba(0,0,0,0.2)');
      px(c, fx + 2, y, 5, 11, '#b57b4a');
      px(c, fx + 3, y - 1, 3, 2, '#d59d68');
      px(c, fx + 6, y + 1, 1, 10, '#7d4f2a');
      if (i < count - 1) {
        px(c, fx + 6, y + 3, 6, 2, '#9e683b');
        px(c, fx + 6, y + 7, 6, 2, '#9e683b');
      }
    }
  }

  function drawLamp(c, x, y) {
    px(c, x + 1, y + 20, 8, 3, 'rgba(0,0,0,0.25)');
    px(c, x + 3, y + 8, 4, 13, '#38404a');
    px(c, x + 4, y + 8, 1, 13, '#5d6875');
    px(c, x + 1, y + 2, 8, 6, '#38404a');
    px(c, x + 2, y + 3, 6, 4, '#fff2a8');
    px(c, x + 3, y + 0, 4, 2, '#272c33');
  }

  function drawSign(c, x, y) {
    px(c, x + 11, y + 15, 4, 7, '#6e4527');
    px(c, x, y, 26, 16, '#5c381f');
    px(c, x + 1, y + 1, 24, 14, '#d9ab73');
    px(c, x + 2, y + 2, 22, 12, '#e7c08a');
    // Decorative wood grain lines instead of blurry 5px canvas text
    px(c, x + 5, y + 5, 16, 1, '#c4965f');
    px(c, x + 7, y + 9, 12, 1, '#c4965f');
  }

  function drawHomeCottage(c, x, y) {
    px(c, x + 6, y + 22, 68, 32, '#e6d3b3');
    px(c, x + 6, y + 50, 68, 4, '#b8a282');
    px(c, x + 6, y + 22, 4, 32, '#8b5732');
    px(c, x + 70, y + 22, 4, 32, '#8b5732');
    px(c, x, y + 6, 80, 18, '#c9623b');
    px(c, x + 4, y, 72, 10, '#db7248');
    for (let rx = 4; rx < 76; rx += 8) {
      px(c, x + rx, y + 8, 6, 14, '#b85430');
      px(c, x + rx + 1, y + 8, 4, 12, '#d46940');
    }
    px(c, x + 31, y + 32, 18, 22, '#6b3e22');
    px(c, x + 33, y + 34, 14, 20, '#8f5834');
    px(c, x + 43, y + 43, 2, 2, '#f2c94c');
    px(c, x + 13, y + 33, 12, 11, '#5a351e');
    px(c, x + 15, y + 35, 8, 7, '#8ad2f2');
    px(c, x + 18, y + 35, 2, 7, '#5a351e');
    px(c, x + 15, y + 38, 8, 1, '#5a351e');
  }

  function drawStudyCenter(c, x, y) {
    px(c, x + 4, y + 18, 76, 36, '#e8edf2');
    px(c, x + 4, y + 48, 76, 6, '#a7b5c4');
    px(c, x, y + 2, 84, 19, '#d6533c');
    px(c, x + 4, y, 76, 5, '#e8684f');
    px(c, x, y + 18, 84, 3, '#9c3624');
    // Pokéball + Book badge
    px(c, x + 33, y + 4, 18, 13, '#ffffff');
    px(c, x + 34, y + 5, 16, 5, '#d6533c');
    px(c, x + 33, y + 10, 18, 2, '#2c2c2c');
    px(c, x + 40, y + 9, 4, 4, '#ffffff');
    px(c, x + 41, y + 10, 2, 2, '#3b82c4');
    px(c, x + 30, y + 32, 24, 22, '#5c728a');
    px(c, x + 32, y + 34, 9, 18, '#7cc6e8');
    px(c, x + 43, y + 34, 9, 18, '#7cc6e8');
    px(c, x + 11, y + 32, 12, 10, '#7cc6e8');
    px(c, x + 61, y + 32, 12, 10, '#7cc6e8');
  }

  function drawScheduleBoard(c, x, y) {
    px(c, x + 6, y + 36, 5, 10, '#6e4527');
    px(c, x + 41, y + 36, 5, 10, '#6e4527');
    px(c, x, y + 8, 52, 30, '#7d4d2c');
    px(c, x + 3, y + 11, 46, 24, '#f5f0e1');
    px(c, x + 19, y, 14, 12, '#7d4d2c');
    px(c, x + 21, y + 2, 10, 8, '#fffdf5');
    px(c, x + 25, y + 4, 1, 3, '#2c1b12');
    px(c, x + 25, y + 6, 3, 1, '#c94a38');
    for (let gx = 0; gx < 5; gx++) {
      for (let gy = 0; gy < 3; gy++) {
        const cellCol = (gx + gy) % 3 === 0 ? '#79b8e8' : ((gx + gy) % 3 === 1 ? '#f2a272' : '#d6d2c4');
        px(c, x + 6 + gx * 8, y + 14 + gy * 6, 6, 4, cellCol);
      }
    }
  }

  function drawQuizDesk(c, x, y) {
    px(c, x - 2, y + 20, 62, 5, 'rgba(0,0,0,0.22)');
    px(c, x, y, 58, 22, '#694025');
    px(c, x + 2, y + 2, 54, 10, '#9c663d');
    px(c, x + 3, y + 12, 52, 9, '#7a4b2b');
    px(c, x + 21, y + 10, 16, 12, '#3d5878');
    px(c, x + 22, y + 11, 14, 10, '#4f7199');
    c.fillStyle = '#f7d154';
    c.font = 'bold 9px monospace';
    c.textAlign = 'center';
    c.fillText('?', x + 29, y + 19);
    px(c, x + 4, y - 3, 10, 4, '#3d8f53');
    px(c, x + 5, y - 6, 9, 3, '#c74c3c');
    px(c, x + 24, y + 3, 10, 6, '#fbf3dc');
    px(c, x + 42, y + 1, 11, 4, '#e8cfa0');
    px(c, x + 44, y - 2, 10, 3, '#dfc088');
  }

  function drawShopStall(c, x, y) {
    px(c, x + 4, y + 18, 62, 24, '#7a4c2b');
    px(c, x + 6, y + 20, 58, 8, '#a66e42');
    for (let i = 0; i < 7; i++) {
      const col = i % 2 === 0 ? '#4d82b8' : '#e08b43';
      px(c, x + i * 10, y, 10, 16, col);
      px(c, x + i * 10, y + 14, 10, 3, i % 2 === 0 ? '#38628c' : '#b86c2d');
    }
    px(c, x + 10, y + 20, 10, 6, '#394b63');
    px(c, x + 36, y + 19, 5, 7, '#a855c9');
    px(c, x + 44, y + 19, 5, 7, '#4fc3dc');
    px(c, x + 52, y + 20, 8, 5, '#e8cfa0');
  }

  function drawAiTerminal(c, x, y) {
    px(c, x + 2, y + 25, 22, 4, 'rgba(0,0,0,0.22)');
    px(c, x, y, 26, 26, '#8b99a8');
    px(c, x + 2, y + 2, 22, 22, '#bcc7d4');
    px(c, x + 4, y + 4, 18, 12, '#1d3647');
    px(c, x + 5, y + 5, 16, 10, '#44b8c9');
    c.fillStyle = '#e6ffff';
    c.font = 'bold 8px monospace';
    c.textAlign = 'center';
    c.fillText('AI', x + 13, y + 13);
    px(c, x + 5, y + 18, 10, 4, '#5a6673');
    px(c, x + 18, y + 19, 3, 2, '#4ae06d');
  }

  function drawCharacter(c, x, y, dir, frame, pal, isPlayer = false) {
    const rx = Math.round(x - 8);
    const ry = Math.round(y - 18);
    px(c, rx + 3, ry + 18, 10, 4, 'rgba(0,0,0,0.28)');

    const legSwing = frame === 1 ? 1 : (frame === 3 ? -1 : 0);
    // Outline + Legs
    px(c, rx + 4, ry + 15 + Math.max(0, legSwing), 3, 5, pal.pants || '#385980');
    px(c, rx + 9, ry + 15 + Math.max(0, -legSwing), 3, 5, pal.pants || '#385980');
    px(c, rx + 4, ry + 19, 3, 2, '#3d2518');
    px(c, rx + 9, ry + 19, 3, 2, '#3d2518');

    // Torso
    px(c, rx + 3, ry + 9, 10, 7, pal.shirt || '#527394');
    if (pal.accent) px(c, rx + 6, ry + 10, 4, 5, pal.accent);

    // Arms with subtle walk swing
    px(c, rx + 2, ry + 10 - Math.max(0, legSwing), 1, 5, '#f5c79e');
    px(c, rx + 13, ry + 10 - Math.max(0, -legSwing), 1, 5, '#f5c79e');

    if (isPlayer && dir === 'up') {
      const bp = pal.backpack || '#a86a3d';
      px(c, rx + 4, ry + 9, 8, 7, bp);
      px(c, rx + 5, ry + 10, 6, 3, pal.accent || '#c78550');
      px(c, rx + 7, ry + 12, 2, 1, '#f2d06b');
    }

    // Head
    px(c, rx + 3, ry + 1, 10, 8, '#f5c79e');

    if (pal.isGrad) {
      px(c, rx + 1, ry - 1, 14, 3, '#232833');
      px(c, rx + 4, ry + 1, 8, 2, '#232833');
      px(c, rx + 13, ry + 1, 1, 4, '#f2c94c');
    } else if (pal.style === 'mage') {
      // Pointed Wizard Hat
      px(c, rx + 1, ry + 1, 14, 2, '#462c91');
      px(c, rx + 3, ry - 2, 10, 3, '#5f3db8');
      px(c, rx + 5, ry - 5, 6, 3, '#724cd4');
      px(c, rx + 7, ry - 6, 3, 2, '#f5cc45');
      px(c, rx + 3, ry + 0, 10, 1, '#f5cc45');
    } else if (pal.style === 'royal') {
      // Golden Crown
      px(c, rx + 3, ry + 1, 10, 3, '#5c3322');
      px(c, rx + 3, ry - 2, 10, 3, '#f2c138');
      px(c, rx + 3, ry - 4, 2, 2, '#ffe17d');
      px(c, rx + 7, ry - 5, 2, 3, '#ffe17d');
      px(c, rx + 11, ry - 4, 2, 2, '#ffe17d');
      px(c, rx + 7, ry - 2, 2, 1, '#e03c4d');
    } else if (pal.style === 'dragon') {
      // Dragon Helm + Golden Horns
      px(c, rx + 2, ry - 1, 12, 4, '#b82534');
      px(c, rx + 1, ry - 4, 2, 4, '#f7c948');
      px(c, rx + 13, ry - 4, 2, 4, '#f7c948');
      px(c, rx + 6, ry - 2, 4, 2, '#ff684d');
    } else if (pal.style === 'ninja') {
      // Ninja hood + red scarf
      px(c, rx + 2, ry - 1, 12, 5, '#232630');
      px(c, rx + 3, ry + 6, 10, 3, '#232630');
      px(c, rx + 3, ry + 8, 10, 2, '#d93838');
    } else if (pal.style === 'knight') {
      // Silver Knight Helmet + red plume
      px(c, rx + 2, ry - 1, 12, 5, '#95a5b8');
      px(c, rx + 4, ry + 0, 8, 2, '#d9e3ed');
      px(c, rx + 6, ry - 4, 4, 3, '#dc4a32');
    } else if (pal.style === 'cyber') {
      // Cyber Helmet
      px(c, rx + 2, ry - 1, 12, 4, '#28364a');
      px(c, rx + 5, ry - 2, 6, 2, '#3ef0ff');
    } else if (pal.hat) {
      px(c, rx + 2, ry, 12, 4, pal.hat);
      px(c, rx + 3, ry - 1, 10, 2, pal.hat);
      if (isPlayer) px(c, rx + 4, ry + 1, 8, 1, '#fff3e0');
    } else {
      px(c, rx + 3, ry, 10, 4, pal.hair || '#4a2f1d');
    }

    if (dir !== 'up') {
      const eyeOff = dir === 'left' ? -1 : (dir === 'right' ? 1 : 0);
      if (pal.style === 'cyber') {
        px(c, rx + 4 + eyeOff, ry + 4, 8, 3, '#172330');
        px(c, rx + 5 + eyeOff, ry + 5, 6, 1, '#3ef0ff');
      } else {
        px(c, rx + 5 + eyeOff, ry + 5, 1, 2, '#241811');
        px(c, rx + 10 + eyeOff, ry + 5, 1, 2, '#241811');
        if (pal.glasses || pal.isGrad) {
          px(c, rx + 4 + eyeOff, ry + 5, 3, 2, 'rgba(60,110,160,0.45)');
          px(c, rx + 9 + eyeOff, ry + 5, 3, 2, 'rgba(60,110,160,0.45)');
        }
      }
    }
    if (pal.watch) px(c, rx + 13, ry + 12, 3, 3, '#f2c94c');
  }

  function buildTownBackground(W = 480, H = 272, TILE = 16) {
    const { cv, ctx: bg } = makeCanvas(W, H);
    for (let ty = 0; ty < 17; ty++) {
      for (let tx = 0; tx < 30; tx++) drawGrassTile(bg, tx, ty, TILE);
    }
    for (let ty = 0; ty < 17; ty++) {
      for (let tx = 13; tx <= 16; tx++) drawBrickTile(bg, tx, ty, TILE);
    }
    for (let ty = 9; ty <= 10; ty++) {
      for (let tx = 0; tx < 30; tx++) drawBrickTile(bg, tx, ty, TILE);
    }
    for (let ty = 4; ty <= 8; ty++) {
      for (let tx = 11; tx <= 18; tx++) {
        if (tx === 11 || tx === 18 || ty === 8) drawBrickTile(bg, tx, ty, TILE);
      }
    }
    drawCurb(bg, 0, 142, 208, 3);
    drawCurb(bg, 272, 142, 208, 3);
    drawCurb(bg, 0, 176, 208, 3);
    drawCurb(bg, 272, 176, 208, 3);

    drawHomeCottage(bg, 114, -4);
    drawStudyCenter(bg, 294, -4);
    drawHomeCottage(bg, 44, 208);

    // Quiz Arena
    px(bg, 182, 72, 116, 48, '#87c9a0');
    px(bg, 184, 74, 112, 44, '#95d6ad');
    drawQuizDesk(bg, 211, 80);
    px(bg, 276, 84, 14, 18, '#7d4d2c');
    px(bg, 278, 86, 10, 12, '#a86e42');
    drawSign(bg, 178, 86, 'ĐẤU', 'QUIZ');

    // Schedule Board
    drawScheduleBoard(bg, 30, 62);
    drawSign(bg, 22, 112, 'LỊCH', 'HỌC');

    // Shop Stall
    drawShopStall(bg, 372, 66);
    drawSign(bg, 422, 92, 'CỬA', 'HÀNG');

    // AI Professor Lab
    drawAiTerminal(bg, 342, 188);
    drawSign(bg, 282, 198, 'GIÁO', 'SƯ AI');

    // Fences & Lamps
    drawFenceRow(bg, 16, 184, 7);
    drawFenceRow(bg, 120, 184, 7);
    drawLamp(bg, 194, 34);
    drawLamp(bg, 190, 152);

    // Trees
    const treeSpots = [
      [-4, -4], [24, -4], [52, -4], [80, -4],
      [456, -4], [430, -4],
      [-8, 30], [-8, 70], [-8, 110], [-8, 178], [-8, 216],
      [458, 34], [458, 74], [458, 112], [458, 176], [432, 222], [458, 222]
    ];
    treeSpots.forEach(([tx, ty]) => drawTree(bg, tx, ty));

    return cv;
  }

  function drawAnimatedDetails(c, t) {
    // Pond
    px(c, 384, 218, 96, 54, '#5fa3c9');
    px(c, 388, 222, 92, 50, '#4f93ba');
    px(c, 384, 216, 96, 3, '#639e4c');
    px(c, 382, 218, 3, 54, '#639e4c');
    const shift = Math.floor(t * 2) % 2;
    px(c, 400 + shift * 2, 232, 10, 1, '#9de0f5');
    px(c, 428 - shift * 2, 246, 12, 1, '#9de0f5');
    px(c, 396 + shift, 256, 8, 1, '#9de0f5');
    px(c, 412, 238, 7, 5, '#4c994a');
    px(c, 415, 239, 2, 2, '#f59ab4');

    // Swaying flowers
    const sway = Math.sin(t * 2.5) > 0.4 ? 1 : 0;
    const flowers = [
      [68, 116, '#f27999'], [80, 122, '#ffd859'], [94, 118, '#79b8ff'],
      [152, 198, '#d279f2'], [166, 202, '#ffd859'], [178, 196, '#f27999'],
      [34, 198, '#f27999'], [48, 200, '#79b8ff'], [316, 128, '#ffd859']
    ];
    flowers.forEach(([fx, fy, col], i) => drawFlower(c, fx, fy, col, i % 2 === 0 ? sway : 0));

    // Warm lamp glow halos
    const glow = 0.14 + Math.sin(t * 3) * 0.04;
    c.fillStyle = `rgba(255, 235, 140, ${glow.toFixed(2)})`;
    c.fillRect(190, 32, 16, 16);
    c.fillRect(186, 150, 16, 16);

    // Cute white pixel dog near Shop
    const bob = Math.sin(t * 4) > 0 ? 0 : 1;
    const dx = 372, dy = 114 + bob;
    px(c, dx, dy + 7, 10, 2, 'rgba(0,0,0,0.2)');
    px(c, dx + 1, dy + 2, 8, 5, '#eef2f5');
    px(c, dx + 6, dy - 1, 5, 5, '#eef2f5');
    px(c, dx + 9, dy + 1, 1, 1, '#222');
    px(c, dx + 5, dy + 3, 2, 1, '#d94a38');

    // Fluttering bluebird
    const bx = 354 + Math.sin(t * 2.2) * 4;
    const by = 82 + Math.cos(t * 5) * 2;
    px(c, bx, by, 6, 4, '#58a9e0');
    px(c, bx + 5, by + 1, 2, 1, '#f2b830');
    px(c, bx + 1, by - (Math.sin(t * 14) > 0 ? 2 : 0), 3, 2, '#82ccf7');

    // Blinking AI terminal cursor
    if (Math.floor(t * 2.5) % 2 === 0) {
      px(c, 360, 207, 3, 2, '#9bffb0');
    }
  }

  return {
    px,
    buildTownBackground,
    drawAnimatedDetails,
    drawCharacter,
    drawBossFollower,
    getOutfitPalette,
    getCharacterSpriteUrl,
    getMountSpriteUrl,
    getMountConfig,
    createAvatarPreviewDataURL,
    createBattleSpriteDataURL,
    createFallbackBossDataURL
  };
})();

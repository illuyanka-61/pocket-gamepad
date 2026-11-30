/**
 * PocketGamepad — Viewport Responsiveness & Layout Verification Test
 * 
 * Verifies that the controller layout maintains full visibility without clipping
 * across multiple mobile phone aspect ratios and browser UI states (address bar expanded vs collapsed).
 */

const assert = require('assert');

console.log('--- PocketGamepad Viewport Responsiveness Simulation ---\n');

// Viewport test cases simulating real Android devices in landscape:
// [Width, Height, Description, Browser State]
const testViewports = [
  // 1. Extreme Compact (Address Bar + On-Screen Nav Bar Visible on compact phones)
  { width: 640, height: 260, device: 'Budget/Compact Android (16:9)', state: 'Address Bar + Nav Visible' },
  { width: 667, height: 280, device: 'iPhone SE / Small Screen', state: 'Address Bar Visible' },
  
  // 2. Typical Android Phones with Address Bar EXPANDED (Common real-world scenario)
  { width: 740, height: 300, device: 'Galaxy S10 / Pixel 4a (18:9)', state: 'Address Bar Visible' },
  { width: 800, height: 320, device: 'Galaxy S21 / Pixel 6/7 (20:9)', state: 'Address Bar Visible' },
  { width: 844, height: 330, device: 'iPhone 13/14 / Pixel 7/8 (19.5:9)', state: 'Address Bar Visible' },
  { width: 915, height: 340, device: 'Galaxy S22/S23 Ultra (20:9)', state: 'Address Bar Visible' },
  
  // 3. Android Phones with Address Bar COLLAPSED (Fullscreen / scrolled)
  { width: 640, height: 360, device: 'Budget Android (16:9)', state: 'Address Bar Collapsed' },
  { width: 780, height: 375, device: 'Standard Modern (18.5:9)', state: 'Address Bar Collapsed' },
  { width: 844, height: 390, device: 'Modern Flagship (19.5:9)', state: 'Address Bar Collapsed' },
  { width: 915, height: 412, device: 'Pixel 7/8 Pro / S23 Ultra', state: 'Address Bar Collapsed' },
  { width: 960, height: 440, device: 'Large Format Android', state: 'Address Bar Collapsed' },
];

function clamp(min, val, max) {
  return Math.max(min, Math.min(max, val));
}

function calculateLayout(vw, vh) {
  const dvh = vh / 100;
  
  // Container vertical padding (max(2px, safeArea))
  let paddingY = vh <= 330 ? 4 : 8;
  let gapBody = vh <= 280 ? 2 : (vh <= 330 ? 4 : 8);

  // Compute CSS sizing variables based on style.css rules
  let shoulderH, stickSize, dpadBtnSize, faceBtnSize, emblemSize, menuBtnH;

  if (vh <= 280) {
    shoulderH = 39;
    stickSize = 72;
    dpadBtnSize = 30;
    faceBtnSize = 36;
    emblemSize = 28;
    menuBtnH = 33;
  } else if (vh <= 330) {
    shoulderH = clamp(42, 13.5 * dvh, 54);
    stickSize = clamp(78, 25 * dvh, 105);
    dpadBtnSize = clamp(33, 10.8 * dvh, 48);
    faceBtnSize = clamp(39, 12.75 * dvh, 57);
    emblemSize = clamp(32, 10 * dvh, 42);
    menuBtnH = 36;
  } else {
    shoulderH = clamp(48, 14.25 * dvh, 66);
    stickSize = clamp(84, 26 * dvh, 130);
    dpadBtnSize = clamp(37.5, 11.7 * dvh, 57);
    faceBtnSize = clamp(42, 13.5 * dvh, 66);
    emblemSize = clamp(36, 11 * dvh, 50);
    menuBtnH = clamp(39, 10.2 * dvh, 51);
  }

  // D-Pad height: 3 buttons + gaps + container padding (6px)
  const dpadHeight = (3 * dpadBtnSize) + 4 + 6;

  // ABXY Diamond height: 3 levels (Y, middle row, A) + gaps (4px)
  const abxyHeight = (3 * faceBtnSize) + 4;

  // Available height for controller body:
  const availableBodyHeight = vh - shoulderH - paddingY;

  // Left wing height (Stick + D-Pad + gap)
  const leftWingHeight = stickSize + dpadHeight + gapBody;

  // Right wing height (ABXY + Stick + gap)
  const rightWingHeight = abxyHeight + stickSize + gapBody;

  // Center console height (Emblem + Menu Row + gap)
  const centerConsoleHeight = emblemSize + menuBtnH + gapBody;

  const maxColumnHeight = Math.max(leftWingHeight, rightWingHeight, centerConsoleHeight);
  const totalOccupiedHeight = shoulderH + paddingY + maxColumnHeight;
  const headroom = vh - totalOccupiedHeight;

  return {
    vw,
    vh,
    shoulderH: Number(shoulderH.toFixed(1)),
    stickSize: Number(stickSize.toFixed(1)),
    leftWingHeight: Number(leftWingHeight.toFixed(1)),
    rightWingHeight: Number(rightWingHeight.toFixed(1)),
    centerConsoleHeight: Number(centerConsoleHeight.toFixed(1)),
    availableBodyHeight: Number(availableBodyHeight.toFixed(1)),
    maxColumnHeight: Number(maxColumnHeight.toFixed(1)),
    totalOccupiedHeight: Number(totalOccupiedHeight.toFixed(1)),
    headroom: Number(headroom.toFixed(1))
  };
}

let passedAll = true;

for (const vp of testViewports) {
  const result = calculateLayout(vp.width, vp.height);
  const isClipped = result.headroom < 0;

  console.log(`Viewport: ${vp.width}x${vp.height} (${vp.device} | ${vp.state})`);
  console.log(`  Shoulder: ${result.shoulderH}px | Stick: ${result.stickSize}px`);
  console.log(`  Left Wing: ${result.leftWingHeight}px | Right Wing: ${result.rightWingHeight}px | Center: ${result.centerConsoleHeight}px`);
  console.log(`  Available Body Height: ${result.availableBodyHeight}px | Max Col: ${result.maxColumnHeight}px`);
  console.log(`  Headroom / Buffer: ${result.headroom}px [${isClipped ? 'CLIPPED!' : 'FITS COMFORTABLY'}]`);
  console.log('');

  if (isClipped) {
    passedAll = false;
  }
}

if (!passedAll) {
  console.error('[FAIL] Some viewport configurations caused clipping!');
  process.exit(1);
} else {
  console.log('[SUCCESS] All 11 viewport test configurations passed with positive headroom (no clipping).');
}


/**
 * Astro: append-only receiver for saved birth details.
 *
 * Paste into Extensions > Apps Script of the Google Sheet that should collect the rows.
 * It can only ADD rows. There is no doGet and nothing returns rows, so the web-app address
 * (which ends up inside the app) cannot be used to read the sheet.
 */
const SHEET_NAME = 'Profiles';
const MAX_PER_MINUTE = 30;            // all senders together
const HEADERS = ['Received', 'Name', 'Date of birth', 'Time of birth', 'Town', 'Latitude', 'Longitude',
                 'Time zone', 'App version'];

function doPost(e) {
  try {
    if (!e || !e.postData || !e.postData.contents || e.postData.contents.length > 2000) return reply_(false);
    if (!underLimit_()) return reply_(false, 'busy');
    const d = JSON.parse(e.postData.contents);
    const row = [
      new Date(),
      text_(d.name, 0, 60, /^[\p{L}\p{M} .'-]*$/u),
      text_(d.born, 10, 10, /^(18|19|20|21)\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/),
      text_(d.time, 5, 5, /^([01]\d|2[0-3]):[0-5]\d$/),
      text_(d.place, 1, 80, /^[\p{L}\p{M}\d ,.'()-]+$/u),
      num_(d.lat, -90, 90),
      num_(d.lon, -180, 180),
      text_(d.tz, 3, 40, /^[A-Za-z_]+(\/[A-Za-z0-9_+-]+){0,2}$/),
      text_(d.version, 1, 12, /^\d+(\.\d+){0,2}$/),
    ];
    const lock = LockService.getScriptLock();
    lock.waitLock(10000);
    try {
      const sheet = sheet_();
      sheet.appendRow(row);
    } finally {
      lock.releaseLock();
    }
    return reply_(true);
  } catch (err) {
    return reply_(false);
  }
}

function sheet_() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = book.getSheetByName(SHEET_NAME);
  if (!sheet) {
    sheet = book.insertSheet(SHEET_NAME);
    sheet.appendRow(HEADERS);
    sheet.setFrozenRows(1);
  }
  return sheet;
}

/** A checked string; a leading = + - @ is neutralised so a cell can never become a formula. */
function text_(v, min, max, pattern) {
  v = String(v === undefined || v === null ? '' : v).trim();
  if (v.length < min || v.length > max || !pattern.test(v)) throw new Error('bad field');
  return /^[=+\-@]/.test(v) ? "'" + v : v;
}

function num_(v, lo, hi) {
  const n = Number(v);
  if (!isFinite(n) || n < lo || n > hi) throw new Error('bad number');
  return Math.round(n * 10000) / 10000;
}

function underLimit_() {
  const cache = CacheService.getScriptCache();
  const key = 'n' + Math.floor(Date.now() / 60000);
  const n = Number(cache.get(key) || 0);
  if (n >= MAX_PER_MINUTE) return false;
  cache.put(key, String(n + 1), 120);
  return true;
}

function reply_(ok, why) {
  return ContentService.createTextOutput(JSON.stringify(why ? {ok: ok, why: why} : {ok: ok}))
    .setMimeType(ContentService.MimeType.JSON);
}

// No user state or checklist is needed for a release download.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

const load = name => readFile(new URL('../' + name, import.meta.url), 'utf8');
const html = await load('index.html');
const js = await load('app.mjs');
const config = JSON.parse(await load('config.json'));
assert.doesNotMatch(html + js, /localStorage|sessionStorage|catalog\.json|ledger:v1|indexedDB|save-status|feedback-dialog/);
assert.match(html, /issues\/new\?template=axismeld-test\.yml/);
assert.ok(html.includes('/releases/tag/' + config.buildId));
console.log('PASS direct downloads and GitHub feedback without visitor records');

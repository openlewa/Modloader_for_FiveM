import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import {
  applyManifestPatches,
  extractManualFallbackContext,
  findSectionRange,
  isActiveCfgLine,
  ModLoaderCore,
  normalizeCfgLine,
  parseCfg,
  parseJson5Like,
  validateManifestV2,
  writeCfg,
} from './mod_loader_core.mjs';

test('parseJson5Like supports comments, unquoted keys, and trailing commas', () => {
  const value = parseJson5Like(`
    {
      // line comment
      version: 2,
      pack: {
        id: "qbox",
      },
    }
  `);

  assert.deepEqual(value, {
    version: 2,
    pack: { id: 'qbox' },
  });
});

test('isActiveCfgLine ignores blanks and hash comments', () => {
  assert.equal(isActiveCfgLine(''), false);
  assert.equal(isActiveCfgLine('   '), false);
  assert.equal(isActiveCfgLine('# comment'), false);
  assert.equal(isActiveCfgLine('  # comment'), false);
  assert.equal(isActiveCfgLine('ensure qbx_core'), true);
});

test('normalizeCfgLine trims and collapses whitespace outside quoted values', () => {
  assert.equal(normalizeCfgLine('  ensure   qbx_core  '), 'ensure qbx_core');
  assert.equal(normalizeCfgLine('setr locale "de DE"'), 'setr locale "de DE"');
});

test('parseCfg recognizes commands, comments, blanks, and hash sections', () => {
  const ast = parseCfg(`##############
### OX LIB ###
##############

# Set ox_lib colors
setr ox:primaryColor blue
setr inventory:framework "qbx"
ensure [ox]
start mapmanager
add_ace group.admin command allow # allow all commands
add_principal identifier.steam:1100001abc group.admin
`);

  assert.equal(ast.sections[0].title, 'OX LIB');
  assert.equal(ast.nodes.some((n) => n.type === 'blank'), true);
  assert.deepEqual(
    ast.nodes.filter((n) => n.type === 'command').map((n) => n.command),
    ['setr', 'setr', 'ensure', 'start', 'add_ace', 'add_principal'],
  );

  const framework = ast.nodes.find((n) => n.type === 'command' && n.key === 'inventory:framework');
  assert.equal(framework.value, 'qbx');
  assert.equal(framework.quote, 'double');

  const principal = ast.nodes.find((n) => n.type === 'command' && n.command === 'add_principal');
  assert.equal(principal.child, 'identifier.steam:1100001abc');
  assert.equal(principal.parent, 'group.admin');
});

test('writeCfg round-trips unaffected lines', () => {
  const source = '# Comment\n\nsetr locale "de"\nunknown_line $$\n';
  const ast = parseCfg(source);
  assert.equal(writeCfg(ast), source);
});

test('findSectionRange returns section body range', () => {
  const ast = parseCfg(`##############\n### OX LIB ###\n##############\nsetr ox:locale "en"\n\n####################\n### OX INVENTORY ###\n####################\nsetr inventory:framework "qbx"\n`);
  assert.deepEqual(findSectionRange(ast, 'OX INVENTORY'), { start: 4, end: 4 });
});

test('validateManifestV2 accepts version 2 with patches', () => {
  const result = validateManifestV2({
    format: 'modsldr.JSON5',
    version: 2,
    patches: [{ id: 'p1', target: 'server.cfg', op: 'ensure', value: 'qbx_core' }],
  });
  assert.deepEqual(result, { ok: true, errors: [] });
});

test('applyManifestPatches overwrites setr by default', () => {
  const plan = applyManifestPatches(
    {
      version: 2,
      patches: [{ id: 'framework', target: 'ox.cfg', op: 'setr', key: 'inventory:framework', value: 'qbx' }],
    },
    { 'ox.cfg': 'setr inventory:framework "esx"\n' },
  );

  assert.equal(plan.errors.length, 0);
  assert.equal(plan.files['ox.cfg'], 'setr inventory:framework "qbx"\n');
});

test('applyManifestPatches keeps server value with keepServerValue', () => {
  const plan = applyManifestPatches(
    {
      version: 2,
      patches: [{ id: 'locale', target: 'server.cfg', op: 'setr', key: 'qb_locale', value: 'en', keepServerValue: true }],
    },
    { 'server.cfg': 'setr qb_locale "de"\n' },
  );

  assert.equal(plan.errors.length, 0);
  assert.equal(plan.files['server.cfg'], 'setr qb_locale "de"\n');
});

test('applyManifestPatches inserts ensure after anchor and avoids duplicates', () => {
  const manifest = {
    version: 2,
    patches: [{
      id: 'pack',
      target: 'server.cfg',
      op: 'ensure',
      value: '[Qbox-Fast-Paced-PvP-Gameplay]',
      position: { after: 'ensure npwd' },
    }],
  };

  const first = applyManifestPatches(manifest, { 'server.cfg': 'ensure npwd\n## Permissions ##\n' });
  const second = applyManifestPatches(manifest, { 'server.cfg': first.files['server.cfg'] });

  assert.equal(first.errors.length, 0);
  assert.equal(first.files['server.cfg'], 'ensure npwd\nensure [Qbox-Fast-Paced-PvP-Gameplay]\n## Permissions ##\n');
  assert.equal(second.files['server.cfg'], first.files['server.cfg']);
});

test('applyManifestPatches reports missing anchor with manual context', () => {
  const plan = applyManifestPatches(
    {
      version: 2,
      patches: [{
        id: 'pack',
        target: 'server.cfg',
        op: 'ensure',
        value: '[Qbox-Fast-Paced-PvP-Gameplay]',
        position: { after: 'ensure npwd' },
        manualFallback: {
          showBetween: ['# These resources will start by default.', '## Permissions ##'],
          suggestion: 'ensure [Qbox-Fast-Paced-PvP-Gameplay]',
        },
      }],
    },
    { 'server.cfg': '# These resources will start by default.\nensure qbx_core\n## Permissions ##\n' },
  );

  assert.equal(plan.errors.length, 1);
  assert.equal(plan.errors[0].patchId, 'pack');
  assert.equal(plan.errors[0].suggestion, 'ensure [Qbox-Fast-Paced-PvP-Gameplay]');
  assert.equal(plan.errors[0].context, 'ensure qbx_core');
});

test('remove refuses identifier principal without exact child and parent', () => {
  const plan = applyManifestPatches(
    {
      version: 2,
      patches: [{ id: 'bad-remove', target: 'permissions.cfg', op: 'remove', match: { command: 'add_principal', child: 'identifier.steam:1' } }],
    },
    { 'permissions.cfg': 'add_principal identifier.steam:1 group.admin\n' },
  );

  assert.equal(plan.errors.length, 1);
  assert.match(plan.errors[0].message, /exact child and parent/);
});

test('extractManualFallbackContext returns text between markers', () => {
  const context = extractManualFallbackContext(
    'alpha\n# These resources will start by default.\nensure qbx_core\nensure npwd\n## Permissions ##\nomega\n',
    ['# These resources will start by default.', '## Permissions ##'],
  );
  assert.equal(context, 'ensure qbx_core\nensure npwd');
});

test('repository modsldr.JSON5 is a valid v2 manifest', () => {
  const text = readFileSync('txData/Qbox.base/resources/[Qbox-Fast-Paced-PvP-Gameplay]/modsldr.JSON5', 'utf8');
  const manifest = parseJson5Like(text);
  const result = validateManifestV2(manifest);
  assert.equal(result.ok, true, result.errors.join('\n'));
});

test('ModLoaderCore exposes browser-facing helper API', () => {
  assert.equal(ModLoaderCore.parseJson5Like, parseJson5Like);
  assert.equal(ModLoaderCore.parseCfg, parseCfg);
  assert.equal(ModLoaderCore.applyManifestPatches, applyManifestPatches);
  assert.equal(ModLoaderCore.validateManifestV2, validateManifestV2);
});

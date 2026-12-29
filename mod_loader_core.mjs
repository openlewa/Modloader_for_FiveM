export function parseJson5Like(text) {
  let s = String(text);
  s = s.replace(/\/\*[\s\S]*?\*\//g, '');
  s = s.replace(/(^|[^:])\/\/.*$/gm, '$1');
  s = s.replace(/,\s*([}\]])/g, '$1');
  s = s.replace(/([{\[,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:/g, '$1"$2":');
  return JSON.parse(s);
}

export function isActiveCfgLine(line) {
  const trimmed = String(line).trim();
  return trimmed.length > 0 && !trimmed.startsWith('#');
}

export function normalizeCfgLine(line) {
  const input = String(line).trim();
  let quote = null;
  let out = '';
  let pendingSpace = false;

  for (const char of input) {
    if ((char === '"' || char === "'") && quote === null) {
      quote = char;
      if (pendingSpace && out) out += ' ';
      pendingSpace = false;
      out += char;
      continue;
    }

    if (char === quote) {
      quote = null;
      out += char;
      continue;
    }

    if (quote === null && /\s/.test(char)) {
      pendingSpace = true;
      continue;
    }

    if (pendingSpace && out) out += ' ';
    pendingSpace = false;
    out += char;
  }

  return out;
}

function tokenizeCfgArgs(line) {
  const out = [];
  let cur = '';
  let quote = null;
  let quoteForCurrent = 'none';

  for (let i = 0; i < line.length; i += 1) {
    const char = line[i];

    if ((char === '"' || char === "'") && quote === null) {
      quote = char;
      quoteForCurrent = char === '"' ? 'double' : 'single';
      continue;
    }

    if (char === quote) {
      quote = null;
      continue;
    }

    if (quote === null && /\s/.test(char)) {
      if (cur.length) {
        out.push({ value: cur, quote: quoteForCurrent });
        cur = '';
        quoteForCurrent = 'none';
      }
      continue;
    }

    cur += char;
  }

  if (cur.length) out.push({ value: cur, quote: quoteForCurrent });
  return out;
}

function parseCommandLine(raw, lineNumber) {
  const trimmed = raw.trim();
  const tokens = tokenizeCfgArgs(trimmed);
  if (!tokens.length) return null;

  const command = tokens[0].value;
  const args = tokens.slice(1).map((t) => t.value);
  const node = { type: 'command', raw, line: lineNumber, command, args };

  if (['set', 'setr', 'sets'].includes(command) && args.length >= 2) {
    node.key = args[0];
    node.value = args.slice(1).join(' ');
    node.quote = tokens[2]?.quote || 'none';
    return node;
  }

  if (['ensure', 'start', 'stop', 'exec'].includes(command) && args.length >= 1) {
    node.value = args[0];
    return node;
  }

  if (command === 'add_principal' && args.length >= 2) {
    node.child = args[0];
    node.parent = args[1];
    return node;
  }

  if (command === 'add_ace' && args.length >= 3) {
    node.principal = args[0];
    node.object = args[1];
    node.permission = args[2];
    return node;
  }

  return node;
}

function cleanSectionTitle(line) {
  return line.replace(/^#+/, '').replace(/#+$/, '').trim();
}

export function parseCfg(text) {
  const source = String(text);
  const lines = source.split(/\n/);
  const hadTrailingNewline = source.endsWith('\n');
  if (hadTrailingNewline) lines.pop();

  const nodes = [];
  const sections = [];

  for (let i = 0; i < lines.length; i += 1) {
    const raw = lines[i].replace(/\r$/, '');
    const line = i + 1;
    const trimmed = raw.trim();

    if (!trimmed) {
      nodes.push({ type: 'blank', raw, line });
      continue;
    }

    const triple =
      i + 2 < lines.length &&
      /^#{6,}\s*$/.test(lines[i].trim()) &&
      /^#/.test(lines[i + 1].trim()) &&
      /^#{6,}\s*$/.test(lines[i + 2].trim());

    if (triple) {
      const title = cleanSectionTitle(lines[i + 1].trim());
      const section = {
        type: 'section',
        raw: [lines[i].replace(/\r$/, ''), lines[i + 1].replace(/\r$/, ''), lines[i + 2].replace(/\r$/, '')],
        title,
        startLine: line,
        endLine: line + 2,
      };
      nodes.push(section);
      sections.push({ title, nodeIndex: nodes.length - 1, startLine: line, endLine: line + 2 });
      i += 2;
      continue;
    }

    if (trimmed.startsWith('#')) {
      const node = { type: 'comment', raw, text: trimmed, line };
      nodes.push(node);
      const title = cleanSectionTitle(trimmed);
      if (title && !title.startsWith('http')) {
        sections.push({ title, nodeIndex: nodes.length - 1, startLine: line, endLine: line });
      }
      continue;
    }

    const command = parseCommandLine(raw, line);
    nodes.push(command || { type: 'raw', raw, line });
  }

  return { nodes, sections, trailingNewline: hadTrailingNewline };
}

export function writeCfg(ast) {
  const lines = ast.nodes.flatMap((node) => {
    if (node.type === 'section') return node.raw;
    return [node.raw ?? ''];
  });
  return lines.join('\n') + (ast.trailingNewline ? '\n' : '');
}

export function findSectionRange(ast, title) {
  const wanted = String(title).toLowerCase();
  const sectionIndex = ast.nodes.findIndex((node) => node.type === 'section' && node.title.toLowerCase() === wanted);
  if (sectionIndex < 0) return null;

  let end = ast.nodes.length - 1;
  for (let i = sectionIndex + 1; i < ast.nodes.length; i += 1) {
    if (ast.nodes[i].type === 'section') {
      end = i - 1;
      break;
    }
  }

  return { start: sectionIndex + 1, end };
}

function quoteValue(value) {
  if (typeof value === 'boolean') return value ? 'true' : 'false';
  if (typeof value === 'number') return String(value);
  const s = String(value);
  if (/^(\[|\{)/.test(s) || /^(true|false)$/i.test(s)) return s;
  return `"${s.replace(/"/g, '\\"')}"`;
}

function buildPatchLine(patch) {
  if (['set', 'setr', 'sets'].includes(patch.op)) return `${patch.op} ${patch.key} ${quoteValue(patch.value)}`;
  if (['start', 'ensure', 'stop', 'exec'].includes(patch.op)) return `${patch.op} ${patch.value}`;
  if (patch.op === 'add_principal') return `add_principal ${patch.child} ${patch.parent}`;
  if (patch.op === 'add_ace') return `add_ace ${patch.principal} ${patch.object} ${patch.permission}`;
  if (patch.op === 'comment') return `# ${patch.value}`;
  if (patch.op === 'section') return `################################################################################\n# ${patch.value}\n################################################################################`;
  throw new Error(`unsupported patch op: ${patch.op}`);
}

function commandKey(node) {
  if (node.type !== 'command') return '';
  if (['set', 'setr', 'sets'].includes(node.command)) return `${node.command}:${node.key}`;
  if (['start', 'ensure', 'stop', 'exec'].includes(node.command)) return `${node.command}:${node.value}`;
  if (node.command === 'add_principal') return `${node.command}:${node.child}:${node.parent}`;
  if (node.command === 'add_ace') return `${node.command}:${node.principal}:${node.object}:${node.permission}`;
  return normalizeCfgLine(node.raw);
}

function patchKey(patch) {
  if (['set', 'setr', 'sets'].includes(patch.op)) return `${patch.op}:${patch.key}`;
  if (['start', 'ensure', 'stop', 'exec'].includes(patch.op)) return `${patch.op}:${patch.value}`;
  if (patch.op === 'add_principal') return `add_principal:${patch.child}:${patch.parent}`;
  if (patch.op === 'add_ace') return `add_ace:${patch.principal}:${patch.object}:${patch.permission}`;
  return '';
}

function findInsertIndex(ast, patch) {
  const position = patch.position || {};
  const normalizedAfter = position.after ? normalizeCfgLine(position.after) : '';
  if (normalizedAfter) {
    const idx = ast.nodes.findIndex((node) => normalizeCfgLine(node.raw || '') === normalizedAfter);
    if (idx >= 0) return idx + 1;
    return -1;
  }

  if (position.inSection) {
    const range = findSectionRange(ast, position.inSection);
    if (!range) return -1;
    return range.end + 1;
  }

  if (position.near) {
    const normalizedNear = normalizeCfgLine(position.near);
    const idx = ast.nodes.findIndex((node) => normalizeCfgLine(node.raw || '') === normalizedNear);
    if (idx >= 0) return idx + 1;
    return -1;
  }

  return ast.nodes.length;
}

function rawToNodes(raw, line) {
  return String(raw).split('\n').map((part, offset) => {
    const nodeLine = line + offset;
    const trimmed = part.trim();
    if (!trimmed) return { type: 'blank', raw: part, line: nodeLine };
    if (trimmed.startsWith('#')) return { type: 'comment', raw: part, text: trimmed, line: nodeLine };
    return parseCommandLine(part, nodeLine) || { type: 'raw', raw: part, line: nodeLine };
  });
}

export function validateManifestV2(manifest) {
  const errors = [];
  if (!manifest || typeof manifest !== 'object') errors.push('manifest must be an object');
  if (manifest?.version !== 2) errors.push('manifest version must be 2');
  if (!Array.isArray(manifest?.patches)) errors.push('manifest patches must be an array');

  for (const patch of manifest?.patches || []) {
    if (!patch.id) errors.push('patch id is required');
    if (!patch.target) errors.push(`patch ${patch.id || '<missing>'}: target is required`);
    if (!patch.op) errors.push(`patch ${patch.id || '<missing>'}: op is required`);
  }

  return { ok: errors.length === 0, errors };
}

export function extractManualFallbackContext(text, showBetween) {
  if (!Array.isArray(showBetween) || showBetween.length !== 2) return '';
  const lines = String(text).split(/\r?\n/);
  const start = lines.findIndex((line) => line.trim() === showBetween[0].trim());
  const end = lines.findIndex((line, idx) => idx > start && line.trim() === showBetween[1].trim());
  if (start < 0 || end < 0 || end <= start) return '';
  return lines.slice(start + 1, end).join('\n').trim();
}

function applyOnePatch(ast, originalText, patch, errors, applied) {
  if (patch.op === 'remove') {
    if (patch.match?.command === 'add_principal' && patch.match.child?.startsWith('identifier.') && !patch.match.parent) {
      errors.push({
        patchId: patch.id,
        target: patch.target,
        message: 'identifier.* remove patches require exact child and parent',
      });
      return;
    }

    const before = ast.nodes.length;
    ast.nodes = ast.nodes.filter((node) => {
      if (node.type !== 'command') return true;
      if (patch.match?.command && node.command !== patch.match.command) return true;
      if (patch.match?.child && node.child !== patch.match.child) return true;
      if (patch.match?.parent && node.parent !== patch.match.parent) return true;
      return false;
    });
    if (ast.nodes.length !== before) applied.push({ patchId: patch.id, target: patch.target });
    return;
  }

  const key = patchKey(patch);
  const existingIndex = key ? ast.nodes.findIndex((node) => commandKey(node) === key) : -1;
  const line = buildPatchLine(patch);

  if (existingIndex >= 0) {
    if (patch.keepServerValue) {
      applied.push({ patchId: patch.id, target: patch.target, keptServerValue: true });
      return;
    }
    ast.nodes[existingIndex] = parseCommandLine(line, ast.nodes[existingIndex].line) || { type: 'raw', raw: line, line: ast.nodes[existingIndex].line };
    applied.push({ patchId: patch.id, target: patch.target });
    return;
  }

  const insertIndex = findInsertIndex(ast, patch);
  if (insertIndex < 0) {
    errors.push({
      patchId: patch.id,
      target: patch.target,
      message: `anchor not found for patch ${patch.id}`,
      suggestion: patch.manualFallback?.suggestion || line,
      context: extractManualFallbackContext(originalText, patch.manualFallback?.showBetween),
    });
    return;
  }

  const newNodes = [];
  if (patch.commentBefore) newNodes.push({ type: 'comment', raw: `# ${patch.commentBefore}`, text: `# ${patch.commentBefore}`, line: 0 });
  newNodes.push(...rawToNodes(line, 0));
  ast.nodes.splice(insertIndex, 0, ...newNodes);
  applied.push({ patchId: patch.id, target: patch.target });
}

export function applyManifestPatches(manifest, filesByTarget) {
  const validation = validateManifestV2(manifest);
  const errors = validation.errors.map((message) => ({ patchId: '<manifest>', target: '<manifest>', message }));
  const applied = [];
  const astByTarget = {};

  for (const patch of manifest.patches || []) {
    const originalText = filesByTarget[patch.target] ?? '';
    astByTarget[patch.target] ||= parseCfg(originalText);
    applyOnePatch(astByTarget[patch.target], originalText, patch, errors, applied);
  }

  const files = {};
  for (const [target, ast] of Object.entries(astByTarget)) {
    const targetHasErrors = errors.some((error) => error.target === target);
    files[target] = targetHasErrors ? filesByTarget[target] ?? '' : writeCfg(ast);
  }

  return { files, errors, applied };
}

export const ModLoaderCore = {
  applyManifestPatches,
  extractManualFallbackContext,
  findSectionRange,
  isActiveCfgLine,
  normalizeCfgLine,
  parseCfg,
  parseJson5Like,
  validateManifestV2,
  writeCfg,
};

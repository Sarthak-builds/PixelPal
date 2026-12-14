// Enforces the folder rules of ADR 0023 with Node built-ins only (no new dependency).
// Run: node scripts/check-boundaries.mjs   (exit 1 when a rule is broken)
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, posix, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

const IMPORT = /(?:from\s+|import\s*\(\s*|import\s+)["']([^"']+)["']/g;
const SQL_LITERAL = /(["'`])\s*(select\b|insert\s+into\b|delete\s+from\b|update\s+\w+\s+set\b|create\s+table\b|pragma\b)/i;
const NATIVE = /^(react|react-native|expo)(\/|$|-)/;

export function layerOf(path) {
  const parts = path.split("/");
  if (parts[0] !== "src") return { layer: "other" };
  if (parts[1] === "features") return { layer: "feature", feature: parts[2], sub: parts[3] };
  return { layer: parts[1] };
}

function resolveRelative(from, spec) {
  return posix.normalize(posix.join(posix.dirname(from), spec));
}

/** Rule check for one file. `path` is posix and relative to mobile/, e.g. src/features/a/ui/B.tsx */
export function checkFile(path, source) {
  const problems = [];
  const me = layerOf(path);
  if (me.layer === "other") return problems;
  for (const match of source.matchAll(IMPORT)) {
    const spec = match[1];
    if (!spec.startsWith(".")) {
      if (me.layer === "feature" && me.sub === "domain" && NATIVE.test(spec)) {
        problems.push(`${path}: domain code must stay pure, it imports ${spec}`);
      }
      continue;
    }
    const target = resolveRelative(path, spec);
    const to = layerOf(target);
    if (me.layer === "shared" && to.layer !== "shared") {
      problems.push(`${path}: shared must not import ${to.layer} (${spec})`);
    }
    if (me.layer === "core" && (to.layer === "feature" || to.layer === "app")) {
      problems.push(`${path}: core must not import ${to.layer} (${spec})`);
    }
    if (me.layer === "feature") {
      if (to.layer === "core" || to.layer === "app") {
        problems.push(`${path}: a feature must use ports, not ${to.layer} (${spec})`);
      }
      if (to.layer === "feature" && to.feature !== me.feature) {
        const isPublic = posix.basename(target).replace(/\.(ts|tsx)$/, "") === "index" && !to.sub;
        const direct = target === `src/features/${to.feature}` || target.endsWith(`/${to.feature}/index`);
        if (!direct && !isPublic) {
          problems.push(`${path}: use the public index of feature ${to.feature}, not its inside (${spec})`);
        }
      }
      if (me.sub === "domain" && to.layer === "feature" && to.feature === me.feature && to.sub !== "domain" && to.sub !== undefined) {
        problems.push(`${path}: domain must not import ${to.sub} of its own feature (${spec})`);
      }
    }
  }
  if (SQL_LITERAL.test(source)) problems.push(`${path}: SQL text belongs in assets/sql, not in TypeScript`);
  return problems;
}

function walk(dir, out) {
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) walk(full, out);
    else if (/\.(ts|tsx)$/.test(name) && !/\.test\.tsx?$/.test(name)) out.push(full);
  }
  return out;
}

export function checkTree(root) {
  const problems = [];
  for (const file of walk(join(root, "src"), [])) {
    const path = relative(root, file).split(sep).join("/");
    problems.push(...checkFile(path, readFileSync(file, "utf8")));
  }
  return problems;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = fileURLToPath(new URL("..", import.meta.url));
  const problems = checkTree(root);
  for (const p of problems) console.error(p);
  console.log(problems.length ? `${problems.length} boundary problem(s)` : "boundaries ok");
  process.exit(problems.length ? 1 : 0);
}

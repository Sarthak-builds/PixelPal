import test from "node:test";
import assert from "node:assert/strict";
import { checkFile } from "./check-boundaries.mjs";

const bad = (path, source) => checkFile(path, source).length > 0;

test("lint fails when a feature imports another feature's inside", () => {
  assert.ok(bad("src/features/search/ui/A.tsx", `import { x } from "../../parity/domain/compare";`));
});
test("a feature may use another feature's public index", () => {
  assert.ok(!bad("src/features/search/ui/A.tsx", `import { x } from "../../parity";`));
  assert.ok(!bad("src/features/search/ui/A.tsx", `import { x } from "../../parity/index";`));
});
test("a feature must not import core adapters", () => {
  assert.ok(bad("src/features/search/hooks/h.ts", `import { db } from "../../../core/database/expo";`));
});
test("shared must not import features or core", () => {
  assert.ok(bad("src/shared/ports/p.ts", `import { x } from "../../core/database/expo";`));
  assert.ok(!bad("src/shared/ports/p.ts", `import { y } from "./database";`));
});
test("core must not import features", () => {
  assert.ok(bad("src/core/database/a.ts", `import { x } from "../../features/search";`));
});
test("domain code must stay pure", () => {
  assert.ok(bad("src/features/search/domain/d.ts", `import { View } from "react-native";`));
  assert.ok(bad("src/features/search/domain/d.ts", `import { useX } from "../hooks/useX";`));
  assert.ok(!bad("src/features/search/domain/d.ts", `import { Database } from "../../../shared/ports/database";`));
});
test("SQL text in TypeScript is refused", () => {
  assert.ok(bad("src/features/search/hooks/h.ts", "const q = `select * from photos`;"));
  assert.ok(!bad("src/features/search/hooks/h.ts", "// select a photo"));
});
test("app may import anything", () => {
  assert.ok(!bad("src/app/composition.ts", `import { db } from "../core/database/expo";`));
});

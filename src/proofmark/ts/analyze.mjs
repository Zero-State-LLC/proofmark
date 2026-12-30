import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const STATUS_NAMES = new Set([
  "status",
  "state",
  "kind",
  "mode",
  "role",
  "level",
  "phase",
  "stage",
  "severity",
  "priority",
]);

const VALIDATORS = new Set([
  "parse",
  "safeParse",
  "parseAsync",
  "validate",
  "validateSync",
  "assert",
  "decode",
  "fromJSON",
]);

function loadTypescript() {
  const candidates = [];
  if (process.env.PROOFMARK_TYPESCRIPT) {
    candidates.push(process.env.PROOFMARK_TYPESCRIPT);
  }
  candidates.push(path.join(process.cwd(), "node_modules", "typescript"));
  const here = path.dirname(new URL(import.meta.url).pathname);
  candidates.push(path.join(here, "..", "..", "..", "node_modules", "typescript"));
  candidates.push("typescript");
  const require = createRequire(pathToFileURL(path.join(process.cwd(), "package.json")));
  for (const candidate of candidates) {
    try {
      return require(candidate);
    } catch {
      continue;
    }
  }
  throw new Error(
    "TypeScript analysis needs the typescript package. Install it with npm install typescript.",
  );
}

function scriptKind(ts, filePath) {
  if (filePath.endsWith(".tsx") || filePath.endsWith(".jsx")) {
    return ts.ScriptKind.TSX;
  }
  if (filePath.endsWith(".js") || filePath.endsWith(".mjs") || filePath.endsWith(".cjs")) {
    return ts.ScriptKind.JS;
  }
  return ts.ScriptKind.TS;
}

function languageOf(filePath) {
  if (
    filePath.endsWith(".js") ||
    filePath.endsWith(".jsx") ||
    filePath.endsWith(".mjs") ||
    filePath.endsWith(".cjs")
  ) {
    return "javascript";
  }
  return "typescript";
}

function lineIgnore(source, line, ruleId) {
  const lines = source.split(/\r?\n/);
  const texts = [];
  if (line >= 1 && line <= lines.length) {
    texts.push(lines[line - 1]);
  }
  if (line >= 2) {
    texts.push(lines[line - 2]);
  }
  for (const text of texts) {
    const match = text.match(/proofmark:\s*ignore(?:\s+([A-Z0-9, ]+))?/);
    if (!match) {
      continue;
    }
    if (!match[1]) {
      return true;
    }
    const ids = match[1].split(",").map((part) => part.trim());
    if (ids.includes(ruleId)) {
      return true;
    }
  }
  return false;
}

function fileIgnored(source) {
  return source
    .split(/\r?\n/)
    .slice(0, 20)
    .some((line) => /proofmark:\s*ignore-file\b/.test(line));
}

function addFinding(findings, source, filePath, language, ruleId, rank, node, message, hint, ts, sourceFile) {
  const pos = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  const line = pos.line + 1;
  const column = pos.character + 1;
  if (lineIgnore(source, line, ruleId)) {
    return;
  }
  findings.push({
    rule_id: ruleId,
    severity: rank,
    path: filePath,
    line,
    column,
    message,
    hint,
    language,
  });
}

function typeText(ts, node, sourceFile) {
  if (!node) {
    return "";
  }
  return node.getText(sourceFile).replace(/\s+/g, " ").trim();
}

function isAnyType(text) {
  return text === "any" || text === "Any";
}

function isLooseRecordType(text) {
  if (!text) {
    return true;
  }
  const compact = text.replace(/\s+/g, "");
  if (compact === "any" || compact === "object" || compact === "Object") {
    return true;
  }
  if (compact === "Record<string,any>" || compact === "Record<string,unknown>") {
    return true;
  }
  if (compact.includes("[key:string]:any") || compact.includes("[key:string]:unknown")) {
    return true;
  }
  if (compact === "{}" ) {
    return true;
  }
  return false;
}

function isStringType(text) {
  return text === "string" || text === "String";
}

function hasExport(ts, node) {
  const flags = ts.getCombinedModifierFlags(node);
  if (flags & ts.ModifierFlags.Export) {
    return true;
  }
  if (node.parent && ts.isVariableDeclaration(node) === false) {
    // keep going
  }
  if (ts.isVariableDeclaration(node) && node.parent && node.parent.parent) {
    const statement = node.parent.parent;
    if (ts.isVariableStatement(statement)) {
      return Boolean(
        statement.modifiers &&
          statement.modifiers.some((mod) => mod.kind === ts.SyntaxKind.ExportKeyword),
      );
    }
  }
  return false;
}

function functionName(ts, node) {
  if (node.name && node.name.getText) {
    return node.name.getText();
  }
  if (ts.isVariableDeclaration(node.parent) && node.parent.name) {
    return node.parent.name.getText();
  }
  return "<anonymous>";
}

function isPublicFunction(ts, node, language) {
  if (ts.isConstructorDeclaration(node)) {
    return true;
  }
  const name = functionName(ts, node);
  if (name.startsWith("_")) {
    return false;
  }
  if (ts.isMethodDeclaration(node) || ts.isMethodSignature(node)) {
    if (node.modifiers && node.modifiers.some((mod) => mod.kind === ts.SyntaxKind.PrivateKeyword)) {
      return false;
    }
    return true;
  }
  if (language === "javascript") {
    return hasExport(ts, node) || hasExport(ts, node.parent) || ts.isSourceFile(node.parent);
  }
  if (ts.isFunctionDeclaration(node)) {
    return hasExport(ts, node) || !node.parent || ts.isSourceFile(node.parent);
  }
  if (ts.isFunctionExpression(node) || ts.isArrowFunction(node)) {
    return hasExport(ts, node.parent) || hasExport(ts, node.parent?.parent);
  }
  return false;
}

function collectDeclaredTypes(ts, sourceFile) {
  const types = new Map();
  function remember(name, typeNode) {
    if (name) {
      types.set(name, typeText(ts, typeNode, sourceFile));
    }
  }
  function visit(node) {
    if (ts.isParameter(node) && ts.isIdentifier(node.name)) {
      remember(node.name.text, node.type);
    }
    if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name)) {
      remember(node.name.text, node.type);
      if (!node.type && node.initializer && ts.isCallExpression(node.initializer)) {
        const callee = node.initializer.expression;
        if (
          ts.isPropertyAccessExpression(callee) &&
          ts.isIdentifier(callee.expression) &&
          callee.expression.text === "JSON" &&
          callee.name.text === "parse"
        ) {
          types.set(node.name.text, "json");
        }
      }
    }
    if (ts.isPropertyDeclaration(node) && node.name && ts.isIdentifier(node.name)) {
      remember(node.name.text, node.type);
    }
    ts.forEachChild(node, visit);
  }
  visit(sourceFile);
  return types;
}

function jsonParseValidated(ts, node) {
  const parent = node.parent;
  if (!parent) {
    return false;
  }
  if (ts.isCallExpression(parent)) {
    const callee = parent.expression;
    if (ts.isPropertyAccessExpression(callee) && VALIDATORS.has(callee.name.text)) {
      return true;
    }
    if (ts.isIdentifier(callee) && VALIDATORS.has(callee.text)) {
      return true;
    }
  }
  return false;
}

function analyzeFile(ts, filePath, source) {
  const language = languageOf(filePath);
  if (fileIgnored(source)) {
    return [];
  }
  const sourceFile = ts.createSourceFile(
    filePath,
    source,
    ts.ScriptTarget.Latest,
    true,
    scriptKind(ts, filePath),
  );
  const findings = [];
  const declared = collectDeclaredTypes(ts, sourceFile);
  const requireAnnotations = language === "typescript";

  function checkSignature(node) {
    if (!isPublicFunction(ts, node, language)) {
      return;
    }
    const missing = [];
    for (const param of node.parameters ?? []) {
      const name = ts.isIdentifier(param.name) ? param.name.text : param.name.getText(sourceFile);
      const text = typeText(ts, param.type, sourceFile);
      if (!param.type) {
        if (requireAnnotations) {
          missing.push(name);
        }
      } else if (isAnyType(text)) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM003",
          "error",
          param,
          `parameter "${name}" uses any`,
          "replace any with the actual type or a validated model",
          ts,
          sourceFile,
        );
      } else if (isLooseRecordType(text) && text) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          text.includes("Record") || text.includes("[key:") ? "PM010" : "PM002",
          "error",
          param,
          `parameter "${name}" uses an untyped record (${text})`,
          "replace it with an interface or type that names each field",
          ts,
          sourceFile,
        );
      }
      if (STATUS_NAMES.has(name.toLowerCase()) && (!text || isStringType(text))) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM005",
          "warning",
          param,
          `parameter "${name}" is a stringly status field`,
          "use a string union or enum of the allowed values",
          ts,
          sourceFile,
        );
      }
      if (param.dotDotDotToken && (!param.type || isAnyType(text) || text.endsWith("any[]"))) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM009",
          "warning",
          param,
          `public function has untyped rest parameter "${name}"`,
          "replace the rest parameter with explicit typed parameters",
          ts,
          sourceFile,
        );
      }
    }
    if (requireAnnotations && !node.type && !ts.isConstructorDeclaration(node)) {
      missing.push("return");
    }
    if (node.type) {
      const text = typeText(ts, node.type, sourceFile);
      if (isAnyType(text)) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM003",
          "error",
          node.type,
          "return type uses any",
          "replace any with the actual type or a validated model",
          ts,
          sourceFile,
        );
      } else if (isLooseRecordType(text) && text && text !== "object") {
        addFinding(
          findings,
          source,
          filePath,
          language,
          text.includes("Record") || text.includes("[key:") ? "PM010" : "PM002",
          "error",
          node.type,
          `return type uses an untyped record (${text})`,
          "return an interface or type that names each field",
          ts,
          sourceFile,
        );
      }
    }
    if (missing.length > 0) {
      addFinding(
        findings,
        source,
        filePath,
        language,
        "PM004",
        "error",
        node,
        `public function "${functionName(ts, node)}" is missing annotations: ${missing.join(", ")}`,
        "annotate every public parameter and the return type",
        ts,
        sourceFile,
      );
    }
  }

  function visit(node) {
    if (
      ts.isFunctionDeclaration(node) ||
      ts.isMethodDeclaration(node) ||
      ts.isArrowFunction(node) ||
      ts.isFunctionExpression(node) ||
      ts.isConstructorDeclaration(node)
    ) {
      checkSignature(node);
    }

    if (ts.isTypeAliasDeclaration(node) || ts.isInterfaceDeclaration(node)) {
      const text = node.getText(sourceFile);
      if (
        /Record<\s*string\s*,\s*any\s*>/.test(text) ||
        /\[\s*\w+\s*:\s*string\s*\]\s*:\s*any/.test(text)
      ) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM010",
          "error",
          node,
          "open index signature or Record of any used as a record type",
          "write an interface with known keys",
          ts,
          sourceFile,
        );
      }
    }

    if (ts.isAsExpression(node) || ts.isTypeAssertionExpression(node)) {
      const text = typeText(ts, node.type, sourceFile);
      if (isAnyType(text)) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM008",
          "error",
          node,
          "cast to any erases the value type",
          "narrow or convert to the real type",
          ts,
          sourceFile,
        );
      }
    }

    if (ts.isCallExpression(node)) {
      const callee = node.expression;
      if (
        ts.isPropertyAccessExpression(callee) &&
        ts.isIdentifier(callee.expression) &&
        callee.expression.text === "JSON" &&
        callee.name.text === "parse" &&
        !jsonParseValidated(ts, node)
      ) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM006",
          "error",
          node,
          "JSON parsed into an untyped structure without validation",
          "parse with a schema such as zod, valibot, or a typed decoder",
          ts,
          sourceFile,
        );
      }
    }

    if (ts.isElementAccessExpression(node) && ts.isStringLiteral(node.argumentExpression)) {
      const key = node.argumentExpression.text;
      let baseType = "";
      if (ts.isIdentifier(node.expression)) {
        baseType = declared.get(node.expression.text) ?? "";
      }
      if (isLooseRecordType(baseType) || baseType === "json") {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM001",
          "error",
          node,
          `string key "${key}" used on an untyped record`,
          "give the value an interface or class and use property access",
          ts,
          sourceFile,
        );
      }
    }

    if (ts.isVariableDeclaration(node) && node.type) {
      const text = typeText(ts, node.type, sourceFile);
      const name = ts.isIdentifier(node.name) ? node.name.text : "";
      if (isAnyType(text)) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM003",
          "error",
          node,
          `variable "${name}" uses any`,
          "replace any with the actual type or a validated model",
          ts,
          sourceFile,
        );
      }
      if (STATUS_NAMES.has(name.toLowerCase()) && isStringType(text)) {
        addFinding(
          findings,
          source,
          filePath,
          language,
          "PM005",
          "warning",
          node,
          `"${name}" is a stringly status field`,
          "use a string union or enum of the allowed values",
          ts,
          sourceFile,
        );
      }
    }

    if (ts.isReturnStatement(node) && node.expression && ts.isObjectLiteralExpression(node.expression)) {
      const fn = findEnclosingFunction(ts, node);
      if (fn && isPublicFunction(ts, fn, language)) {
        const ret = typeText(ts, fn.type, sourceFile);
        if (!ret || isLooseRecordType(ret) || isAnyType(ret)) {
          addFinding(
            findings,
            source,
            filePath,
            language,
            "PM007",
            "warning",
            node,
            "object literal returned as an untyped record",
            "return a typed object that matches an interface or class",
            ts,
            sourceFile,
          );
        }
      }
    }

    ts.forEachChild(node, visit);
  }

  visit(sourceFile);
  return findings;
}

function findEnclosingFunction(ts, node) {
  let current = node.parent;
  while (current) {
    if (
      ts.isFunctionDeclaration(current) ||
      ts.isMethodDeclaration(current) ||
      ts.isArrowFunction(current) ||
      ts.isFunctionExpression(current)
    ) {
      return current;
    }
    current = current.parent;
  }
  return null;
}

function validate(value) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("Proofmark TypeScript analyzer expected an object payload");
  }
  return value;
}

async function readStdin() {
  const chunks = [];
  for await (const chunk of process.stdin) {
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString("utf8");
}

async function main() {
  const ts = loadTypescript();
  const raw = await readStdin();
  const payload = validate(JSON.parse(raw));
  const files = Array.isArray(payload.files) ? payload.files : [];
  const findings = [];
  const errors = [];
  for (const file of files) {
    try {
      const source = fs.readFileSync(file.abs, "utf8");
      findings.push(...analyzeFile(ts, file.path, source));
    } catch (error) {
      errors.push(`${file.path}: ${error instanceof Error ? error.message : String(error)}`);
    }
  }
  process.stdout.write(JSON.stringify({ findings, errors }));
}

main().catch((error) => {
  process.stderr.write(String(error instanceof Error ? error.message : error));
  process.exit(2);
});

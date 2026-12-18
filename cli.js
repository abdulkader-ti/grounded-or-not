import { readFileSync } from "node:fs";
import { check } from "./check.js";
import { examples } from "./examples.js";

const args = process.argv.slice(2);
const usage = "Run examples: node cli.js\nCheck files:  node cli.js policy.txt answer.txt";

if (args.length === 0) {
  for (const { name, policy, answer } of examples) {
    const { claims, missing } = check(policy, answer);
    console.log("\n" + name);
    for (const { text, verdict, evidence, reason, edit } of claims) {
      console.log("  " + verdict.padEnd(13) + text);
      for (const fact of evidence) console.log("    Line " + fact.line + ": " + fact.text);
      if (verdict !== "supported") console.log("    " + reason);
      if (edit) console.log("    Supported edit: " + edit.text);
    }
    for (const fact of missing) console.log("  missing      " + fact.text);
  }
} else if (args.length === 1 && args[0] === "--help") {
  console.log(usage);
} else if (args.length === 2) {
  try {
    const [policy, answer] = args.map(path => readFileSync(path, "utf8"));
    console.log(JSON.stringify(check(policy, answer), null, 2));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
} else {
  console.error(usage);
  process.exitCode = 1;
}

// Computes the reading of every record it is given. Used by tests/test_verdict.py.
import { read } from "../../web/verdict.js";

let text = "";
for await (const part of process.stdin) text += part;
process.stdout.write(JSON.stringify(JSON.parse(text).map(read)));

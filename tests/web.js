// For test_web.py. Reads one JSON line per job from standard input, writes one per result.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";

const P = await import(pathToFileURL(process.argv[2]));
for await (const line of createInterface({ input: process.stdin })) {
  const j = JSON.parse(line), result = {};
  const input = new Uint8Array(readFileSync(j.input));
  const before = input.slice();
  try {
    if (j.do === "pack") writeFileSync(j.out, P.pack(input));
    else {
      if (j.do === "list" || j.do === "identify") {
        const read = async (name) => readFileSync(join(dirname(j.data), name), "utf8");
        const versions = await P.loadAll(readFileSync(j.data, "utf8"), read);
        if (j.do === "identify") await P.identify(input, versions);
        else result.versions = versions.map((d) => [d.version, d.title, d.about, d.output.sha256]);
      } else {
        const data = P.load(readFileSync(j.data, "utf8"));
        writeFileSync(j.out, await P.patch(input, data));
      }
    }
    result.ok = true;
  } catch (e) {
    result.kind = e.constructor.name;
    result.message = e.message;
  }
  result.untouched = Buffer.compare(before, input) === 0;
  console.log(JSON.stringify(result));
}

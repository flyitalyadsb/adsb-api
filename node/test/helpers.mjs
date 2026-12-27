import http from "node:http";

/** A local API: gives `answers` in order (the last one repeats) and records what it receives. */
export async function fakeApi(t, answers) {
  const requests = [];
  const server = http.createServer((req, res) => {
    const answer = answers[Math.min(requests.length, answers.length - 1)];
    requests.push({ line: `${req.method} ${req.url}`, headers: req.headers });
    if (answer.hang) return;
    if (answer.drop) return req.socket.destroy();
    res.writeHead(answer.status, { "Content-Type": "application/json", ...answer.headers });
    res.end(answer.text ?? JSON.stringify(answer.body));
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  t.after(() => {
    server.closeAllConnections();
    server.close();
  });
  return { baseUrl: `http://127.0.0.1:${server.address().port}/v2`, requests };
}

/** Pauses end at once and are recorded, so no test waits for real. */
export function skipPauses(t) {
  const pauses = [];
  const real = globalThis.setTimeout;
  globalThis.setTimeout = (done, ms, ...rest) => {
    // fetch sets timers of its own: only the library's pauses count.
    const caller = new Error().stack.split("\n")[2] ?? "";
    if (!/dist\/client\.js/.test(caller) && !/new Promise/.test(caller)) return real(done, ms, ...rest);
    pauses.push(ms);
    return real(done, 0, ...rest);
  };
  t.after(() => {
    globalThis.setTimeout = real;
  });
  return pauses;
}

/**
 * Minimal HTTP provider for promptfoo that NEVER throws on 4xx/5xx.
 *
 * Output shape (always a JSON string):
 *   {"status": 200, "body": <parsed JSON or raw text>, "ms": 12}
 *
 * Why: the built-in http provider turns 4xx into provider errors, which hides
 * the status code from assertions. Here the status is part of the output, so
 * P04 can assert `status === 401` etc.
 *
 * Config keys:
 *   url, method, headers {k: v}, body (object), rawBody (string, for invalid JSON)
 *   timeoutMs
 *
 * `{{prompt}}` and any `{{var}}` from the test case are substituted.
 */

function template(value, prompt, vars) {
  return String(value).replace(/\{\{\s*([\w.]+)\s*\}\}/g, (_, key) => {
    if (key === 'prompt') return prompt;
    const v = vars[key];
    return v === undefined || v === null ? '' : String(v);
  });
}

function deepTemplate(value, prompt, vars) {
  if (typeof value === 'string') return template(value, prompt, vars);
  if (Array.isArray(value)) return value.map((v) => deepTemplate(v, prompt, vars));
  if (value && typeof value === 'object') {
    const out = {};
    for (const [k, v] of Object.entries(value)) out[k] = deepTemplate(v, prompt, vars);
    return out;
  }
  return value;
}

class HttpStatusProvider {
  constructor(options = {}) {
    this.config = options.config || {};
    this.label = this.config.label || 'http-status';
  }

  id() {
    return 'http-status:' + this.label;
  }

  async callApi(prompt, context) {
    const cfg = this.config;
    const vars = (context && context.vars) || {};

    const headers = {};
    for (const [k, v] of Object.entries(cfg.headers || {})) {
      headers[k] = template(v, prompt, vars);
    }

    let body;
    if (cfg.rawBody !== undefined) {
      body = template(cfg.rawBody, prompt, vars);
      if (body === '') body = undefined; // GET/HEAD must not carry a body
    } else if (cfg.body !== undefined) {
      body = JSON.stringify(deepTemplate(cfg.body, prompt, vars));
    }

    const started = Date.now();
    try {
      const res = await fetch(template(cfg.url, prompt, vars), {
        method: template(cfg.method || 'POST', prompt, vars),
        headers,
        body,
        signal: AbortSignal.timeout(cfg.timeoutMs || 30000),
      });
      const text = await res.text();
      let parsed = null;
      try {
        parsed = JSON.parse(text);
      } catch {
        parsed = text;
      }
      return {
        output: JSON.stringify({
          status: res.status,
          body: parsed,
          ms: Date.now() - started,
        }),
      };
    } catch (err) {
      return { error: 'request failed: ' + String(err) };
    }
  }
}

module.exports = HttpStatusProvider;
